#include <3ds.h>
#include <assert.h>
#include <stdio.h>
#include <string.h>
#include "../3ds/source/ir_uart_3ds.h"
static unsigned port_full,luma_available,borrowed,wrong_name;
static bool blocking_policy;
bool srvGetBlockingPolicy(void){return blocking_policy;}
void srvSetBlockingPolicy(bool b){blocking_policy=b;}
static u32 words[16];static uint8_t regs[256];static unsigned owned,asleep,closed,writes,power_calls,open_fail,busy,fail_register,fail_power,unexpected_positive,restore_fail;
u32 *getThreadCommandBuffer(void){return words;}
Handle iruGetServHandle(void){return 1;}
Handle *srvGetSessionHandle(void){static Handle srv=3;return &srv;}
Result srvGetServiceHandle(Handle *h,const char *name){assert(!strcmp(name,"i2c::IR"));assert(blocking_policy);if(open_fail)return -71;*h=2;return 0;}
Result svcCloseHandle(Handle h){assert(h==2);closed++;return 0;}
uint64_t svcGetSystemTick(void){return 1000;}
Result svcSleepThread(s64 t){(void)t;return 0;}
Result svcGetSystemInfo(s64 *out,int32_t type,int32_t param){assert(type==0x10000 && param==0);*out=luma_available?1:0;return luma_available?0:-99;}
Result fm_luma_control_service(u32 op,void *out,uintptr_t input){
 assert(luma_available);
 if(op==0){assert(!strcmp((const char *)input,"i2c::IR"));*(Handle *)out=2;borrowed++;}
 else{assert(op==1 && input==2);strcpy(out,wrong_name?"gpio:IR":"i2c::IR");}
 return 0;
}
Result svcSendSyncRequest(Handle h){
 unsigned op=words[0]>>16;u32 r=0;
 if(h==3){assert(words[0]==0x50100 && words[3]==7 && words[4]==1);assert(!memcmp(&words[1],"i2c::IR",7));words[1]=open_fail?(u32)-71:port_full?0xd0401834u:0;words[3]=open_fail?0:2;return 0;}
 if(h==1){
  if(op==0xf){assert(words[0]==0xf0000);words[2]=busy?2:1;}
  else if(op==0x11){assert(words[0]==0x110040);power_calls++;owned=words[1]==0;if(restore_fail && !owned)r=(u32)-92;}
  else if(op==0x12){assert(words[0]==0x120040);power_calls++;if(fail_power && words[1]==1)r=(u32)-91;
   else{asleep=words[1]==0;regs[8]=asleep?0x10:0;regs[0x58]=asleep?1:0;}}
  else assert(0);
 }else{
  assert(h==2 && words[1]==13);unsigned address=words[2];
  if(fail_register==address)r=(u32)-81;
  else if(op==9){assert(words[0]==0x90080);words[2]=regs[address];}
  else if(op==5){assert(words[0]==0x500c0);writes++;regs[address]=words[3];}
  else assert(0);
 }
 words[1]=r?r:unexpected_positive?123:0;return 0;
}
static void sink(void *p,const uint8_t *v,unsigned n){(void)p;(void)v;(void)n;}
static void reset(void){port_full=luma_available=borrowed=wrong_name=0;owned=closed=writes=power_calls=open_fail=busy=fail_register=fail_power=unexpected_positive=restore_fail=0;asleep=1;memset(regs,0,sizeof regs);regs[0x18]=3;regs[0x20]=0x40;regs[8]=0x10;regs[0x58]=1;}
int main(void){
 reset();assert(!fm_uart_3ds_begin(sink,NULL));assert(fm_uart_3ds_state()->active);assert(owned && !asleep);assert(regs[0x78]==4);assert(regs[8]==0);
 assert(!fm_uart_3ds_end());assert(!owned && asleep && closed==1);assert(!fm_uart_3ds_state()->active);
 reset();open_fail=1;assert(fm_uart_3ds_begin(sink,NULL)==-71);assert(!blocking_policy);assert(!writes && !power_calls);
 reset();busy=1;assert(fm_uart_3ds_begin(sink,NULL)<0);assert(!writes && !power_calls && closed==1);
 reset();fail_power=1;assert(fm_uart_3ds_begin(sink,NULL)==-91);assert(!owned && asleep && closed==1);
 reset();fail_register=0x18;assert(fm_uart_3ds_begin(sink,NULL)==-81);assert(!owned && asleep && closed==1);
 reset();fail_register=0x10;assert(fm_uart_3ds_begin(sink,NULL)==-81);assert(!fm_uart_3ds_state()->active && !owned && asleep && closed==1);
 reset();regs[0x18]=0x83;assert(fm_uart_3ds_begin(sink,NULL)==FM_UART_CONFIG);assert(!owned && asleep && closed==1);
 reset();unexpected_positive=1;assert(fm_uart_3ds_begin(sink,NULL)<0);assert(!writes && !power_calls);
 reset();assert(!fm_uart_3ds_begin(sink,NULL));restore_fail=1;assert(fm_uart_3ds_end()==-92);assert(!fm_uart_3ds_state()->active && closed==1);
 reset();port_full=luma_available=1;assert(!fm_uart_3ds_begin(sink,NULL));assert(borrowed==1 && !asleep && owned);assert(!fm_uart_3ds_end());assert(closed==1 && asleep && !owned);
 reset();port_full=1;assert((u32)fm_uart_3ds_begin(sink,NULL)==0xd0401834u);assert(!power_calls && !borrowed);
 reset();port_full=luma_available=wrong_name=1;assert(fm_uart_3ds_begin(sink,NULL)==FM_UART_CONFIG);assert(closed==1 && !power_calls);
 puts("3DS adapter: IPC layouts, exclusive ready-state gate, verified wake polarity, takeover/restore and rollback checks passed");
}
