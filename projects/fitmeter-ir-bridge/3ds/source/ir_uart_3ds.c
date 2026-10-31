#include <3ds.h>
#include <3ds/ipc.h>
#include <string.h>
#include "ir_uart_3ds.h"
static Handle bus;
static FmUart uart;
static int power_owned;
extern Result fm_luma_control_service(u32 operation,void *out,uintptr_t input);
static int32_t result(Result r){return r==0?0:R_FAILED(r)?r:-2101;}
static int32_t send_ipc(Handle h){
 Result r=svcSendSyncRequest(h);return r?result(r):result((Result)getThreadCommandBuffer()[1]);
}
static int32_t power_command(unsigned command,unsigned value){
 u32 *c=getThreadCommandBuffer();c[0]=IPC_MakeHeader(command,1,0);c[1]=value;
 return send_ipc(iruGetServHandle());
}
static int32_t read_reg(void *unused,uint8_t address,uint8_t *value){
 (void)unused;u32 *c=getThreadCommandBuffer();c[0]=IPC_MakeHeader(9,2,0);c[1]=13;c[2]=address;
 int32_t r=send_ipc(bus);if(!r)*value=(uint8_t)c[2];return r;
}
static int32_t write_reg(void *unused,uint8_t address,uint8_t value){
 (void)unused;u32 *c=getThreadCommandBuffer();c[0]=IPC_MakeHeader(5,3,0);c[1]=13;c[2]=address;c[3]=value;return send_ipc(bus);
}
static int32_t fifo_write(void *unused,const uint8_t *bytes,unsigned count){
 (void)unused;u32 *c=getThreadCommandBuffer();c[0]=IPC_MakeHeader(0x11,3,2);c[1]=13;c[2]=0;c[3]=count;c[4]=IPC_Desc_Buffer(count,IPC_BUFFER_R);c[5]=(u32)bytes;return send_ipc(bus);
}
static int32_t fifo_read(void *unused,uint8_t *bytes,unsigned count){
 (void)unused;u32 *c=getThreadCommandBuffer();c[0]=IPC_MakeHeader(0x12,3,2);c[1]=13;c[2]=0;c[3]=count;c[4]=IPC_Desc_Buffer(count,IPC_BUFFER_W);c[5]=(u32)bytes;return send_ipc(bus);
}
static uint64_t now_us(void *unused){(void)unused;return svcGetSystemTick()*1000000ULL/SYSCLOCK_ARM11;}
static void sleep_us(void *unused,unsigned us){(void)unused;svcSleepThread((s64)us*1000);}
FmUart *fm_uart_3ds_state(void){return &uart;}
int32_t fm_uart_3ds_end(void){
 int32_t r=fm_uart_close(&uart),q;
 if(power_owned){
  /* Captured service 10BDE8: value0 calls108C00 (sleep), value1 calls10733C
   * (awake). These values are confirmed by executing its ARM code offline. */
  q=power_command(0x12,0);if(!r)r=q;
  q=power_command(0x11,1);if(!r)r=q;
  power_owned=0;
 }
 if(bus){svcCloseHandle(bus);bus=0;}
 return r;
}
int32_t fm_uart_3ds_begin(void (*receive)(void *,const uint8_t *,unsigned),void *context){
 if(uart.active || power_owned)return FM_UART_INACTIVE;
 /* Per-request nonblocking SRV lookup: the installed libctru exposes no
  * blocking-policy getter. Do not mutate this thread's global policy. */
 u32 *lookup=getThreadCommandBuffer();lookup[0]=IPC_MakeHeader(5,4,0);
 lookup[1]=lookup[2]=0;memcpy(&lookup[1],"i2c::IR",7);lookup[3]=7;lookup[4]=1;
 Result opened=svcSendSyncRequest(*srvGetSessionHandle());if(!opened)opened=(Result)lookup[1];
 if((u32)opened==0xd0401834u){
  /* IR owns the sole session. Luma duplicates a client handle; it neither
   * removes the original handle nor creates another service connection. */
  s64 version=0;Result available=svcGetSystemInfo(&version,0x10000,0);
  if(!available && version){
   opened=fm_luma_control_service(0,&bus,(uintptr_t)"i2c::IR");
   if(!opened){
    char name[12]={0};opened=fm_luma_control_service(1,name,bus);
    if(!opened && strcmp(name,"i2c::IR"))opened=FM_UART_CONFIG;
    if(opened){svcCloseHandle(bus);bus=0;}
   }
  }
 }else if(!opened)bus=lookup[3];
 if(opened)return uart.result=result(opened);
 /* Refuse takeover if IRU still has an outstanding transfer. */
 u32 *c=getThreadCommandBuffer();c[0]=IPC_MakeHeader(0x0f,0,0);
 int32_t r=send_ipc(iruGetServHandle());if(!r && (uint8_t)c[2]!=1)r=FM_UART_INACTIVE;
 if(r){svcCloseHandle(bus);bus=0;return uart.result=r;}
 r=power_command(0x11,0);if(r){svcCloseHandle(bus);bus=0;return uart.result=r;}
 power_owned=1;r=power_command(0x12,1);
 if(!r){FmUartOps io={context,read_reg,write_reg,fifo_read,fifo_write,now_us,sleep_us,receive};r=fm_uart_open(&uart,&io);}
 if(r){int32_t original=r;fm_uart_3ds_end();uart.result=original;return original;}
 return 0;
}
