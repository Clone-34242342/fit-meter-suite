/* Read-only PTM source. Never changes the console's pedometer records. */
#include <3ds.h>
#include <3ds/ipc.h>
#include <stdio.h>
#include <string.h>
#include "system_steps.h"
static Handle ptm;
static FmSystemSteps state;
static uint64_t last_read,last_attempt;
static int attempted;
static int32_t call(void){Result r=svcSendSyncRequest(ptm);if(!r)r=(Result)getThreadCommandBuffer()[1];return r==0?0:R_FAILED(r)?r:-2201;}
int32_t fm_system_steps_init(void){
 memset(&state,0,sizeof state);last_read=last_attempt=0;attempted=0;
 u32 *c=getThreadCommandBuffer();c[0]=IPC_MakeHeader(5,4,0);c[1]=c[2]=0;memcpy(&c[1],"ptm:u",5);c[3]=5;c[4]=1;
 Result r=svcSendSyncRequest(*srvGetSessionHandle());if(!r)r=(Result)c[1];
 if(r)return state.result=r;
 ptm=c[3];state.result=0;return 0;
}
void fm_system_steps_exit(void){if(ptm){svcCloseHandle(ptm);ptm=0;}}
int fm_system_steps_read(uint32_t *day,uint32_t *count,int force){
 if(!ptm)return 0;
 uint64_t now=osGetTime();uint32_t today=(uint32_t)(now/FM_DAY_MS);
 if(!force && state.valid && today==state.day && state.result==0 && now>=last_read && now-last_read<60000){*day=state.day;*count=fm_step_limit(state.total);return 1;}
 if(!force && attempted && now>=last_attempt && now-last_attempt<60000)return 0;
 attempted=1;last_attempt=now;
 uint64_t start=(now/FM_DAY_MS)*FM_DAY_MS;
 if(start<FM_EPOCH_2000_MS){state.result=-2202;return 0;}
 start-=FM_EPOCH_2000_MS;uint16_t hours[24]={0};u32 *c=getThreadCommandBuffer();
 /* PTM history starts at this hour and proceeds forward. The mapped buffer
  * is 24 * sizeof(u16), correcting libctru's undersized hours-byte helper. */
 c[0]=IPC_MakeHeader(0xb,3,2);c[1]=24;c[2]=(u32)start;c[3]=(u32)(start>>32);c[4]=IPC_Desc_Buffer(sizeof hours,IPC_BUFFER_W);c[5]=(u32)hours;
 int32_t r=call();if(r){state.result=r;return 0;}
 uint32_t total=fm_step_sum(hours),lifetime=0;
 c=getThreadCommandBuffer();c[0]=IPC_MakeHeader(0xc,0,0);r=call();if(!r)lifetime=c[2];
 if(!r && total>lifetime){state.result=-2203;return 0;}
 c=getThreadCommandBuffer();c[0]=IPC_MakeHeader(9,0,0);r=call();unsigned enabled=!r?(c[2]&1):0;
 if(state.valid && today==state.day && total<state.total){state.result=-2204;return 0;}
 state.day=today;state.total=total;state.lifetime=lifetime;state.enabled=enabled;state.clamped=total>FM_METER_STEP_MAX;memcpy(state.hours,hours,sizeof hours);state.valid=1;state.result=0;last_read=now;
 *day=today;*count=fm_step_limit(total);return 1;
}
const FmSystemSteps *fm_system_steps_state(void){return &state;}
void fm_system_steps_applied(uint32_t count){state.meter_total=count;}
void fm_system_steps_activity_applied(uint32_t day,unsigned minutes){state.activity_day=day;state.activity_minutes=minutes;}
void fm_system_steps_json(char *out,size_t n){
 int wrote=snprintf(out,n,"{\"available\":%s,\"result\":%ld,\"day\":%lu,\"today_steps\":%lu,\"meter_steps\":%lu,\"lifetime_steps\":%lu,\"pedometer_enabled\":%s,\"clamped\":%s,\"resolution\":\"hour\",\"hourly_steps\":[",state.valid?"true":"false",(long)state.result,(unsigned long)state.day,(unsigned long)state.total,(unsigned long)state.meter_total,(unsigned long)state.lifetime,state.enabled?"true":"false",state.clamped?"true":"false");
 if(wrote<0 || (size_t)wrote>=n)return;
 size_t used=(size_t)wrote;
 for(unsigned i=0;i<24;i++){
  wrote=snprintf(out+used,n-used,"%s%u",i?",":"",state.hours[i]);
  if(wrote<0 || (size_t)wrote>=n-used)return;
  used+=(size_t)wrote;
 }
 snprintf(out+used,n-used,"],\"activity_estimated\":true,\"activity_minutes\":%u,\"activity_day\":%lu,\"activity_method\":\"uniform walking estimate per hour\"}",state.activity_minutes,(unsigned long)state.activity_day);
}
