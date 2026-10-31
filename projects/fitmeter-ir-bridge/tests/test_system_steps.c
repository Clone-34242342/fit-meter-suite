/* Host mock of read-only PTM IPC; exercises the production step reader. */
#include <3ds.h>
#include <3ds/ipc.h>
#include <assert.h>
#include <stdio.h>
#include <string.h>
#include "system_steps.h"
static u32 command[16];static Handle srv=1;static uint64_t now;static unsigned reads,fail;static uint16_t bins[24];
u32 *getThreadCommandBuffer(void){return command;}
Handle *srvGetSessionHandle(void){return &srv;}
uint64_t osGetTime(void){return now;}
Result svcCloseHandle(Handle h){assert(h==2);return 0;}
Result svcSendSyncRequest(Handle h){
 unsigned op=command[0]>>16;
 if(h==1){assert(op==5);assert(!memcmp(command+1,"ptm:u",5));assert(command[4]==1);command[1]=0;command[3]=2;return 0;}
 assert(h==2);
 if(op==11){
  ++reads;assert(command[0]==IPC_MakeHeader(11,3,2));assert(command[1]==24);
  uint64_t stamp=command[2]|((uint64_t)command[3]<<32);
  assert(stamp==now/FM_DAY_MS*FM_DAY_MS-FM_EPOCH_2000_MS);
  assert(command[4]==IPC_Desc_Buffer(48,IPC_BUFFER_W));
  if(fail){command[1]=(u32)-99;return 0;}
  /* Production pointer IPC is ARM32. Recover the host stack's high bits. */
  uintptr_t high=(uintptr_t)&stamp & ~((uintptr_t)UINT32_MAX);
  memcpy((void *)(high|command[5]),bins,sizeof bins);
 }else if(op==12)command[2]=10000000;
 else if(op==9)command[2]=1;
 else assert(!"Unexpected or mutating PTM command");
 command[1]=0;return 0;
}
int main(void){
 uint32_t day,n;now=FM_EPOCH_2000_MS+FM_DAY_MS*9800+12345000;bins[0]=100;bins[3]=234;
 assert(!fm_system_steps_init());assert(fm_system_steps_read(&day,&n,0));assert(n==334);assert(reads==1);
 assert(fm_system_steps_read(&day,&n,0)&&n==334&&reads==1);
 bins[3]=240;assert(fm_system_steps_read(&day,&n,1)&&n==340&&reads==2);
 bins[3]=200;assert(!fm_system_steps_read(&day,&n,1));assert(fm_system_steps_state()->result==-2204);
 unsigned previous=reads;assert(!fm_system_steps_read(&day,&n,0));assert(reads==previous);
 now+=FM_DAY_MS;bins[0]=1;bins[3]=0;assert(fm_system_steps_read(&day,&n,0)&&n==1);
 fail=1;now+=60001;assert(!fm_system_steps_read(&day,&n,0));previous=reads;
 assert(!fm_system_steps_read(&day,&n,0)&&reads==previous);fail=0;
 memset(bins,0xff,sizeof bins);now+=60001;assert(fm_system_steps_read(&day,&n,0)&&n==65529);
 assert(fm_system_steps_state()->total==1572840);assert(fm_system_steps_state()->clamped);
 fm_system_steps_applied(n);assert(fm_system_steps_state()->meter_total==65529);
 char status[1024];fm_system_steps_json(status,sizeof status);assert(strstr(status,"\"today_steps\":1572840"));
 assert(strstr(status,"\"hourly_steps\":[65535,65535"));assert(status[strlen(status)-1]=='}');
 fm_system_steps_exit();puts("PTM source: read-only IPC, timestamps, byte length, cache, rollover, errors, clamp passed");return 0;
}
