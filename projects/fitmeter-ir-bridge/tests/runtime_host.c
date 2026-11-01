/* Compile the shipping runtime itself; only console services are stubbed. */
#include <assert.h>
#include "../3ds/source/emu_runtime.c"
static uint64_t now_ms;static uint8_t incoming[12][1024];static unsigned sizes[12],used,at,sends,reads;
static int send_failure;static FmSystemSteps walking;
static unsigned timed_mode,timed_count,timed_retry,timed_stale,timed_collisions,timed_replays,timed_final,timed_bad_final,timed_lost_data;
static uint64_t timed_ack_due,timed_deadline;
static unsigned timed_prepare_ms=712;
static const uint8_t recorded_f5[]={0xa5,0x12,3,2,5,0xf5,0xc4};
static void timed_begin(unsigned mode){
 timed_mode=mode;timed_count=timed_retry=timed_collisions=timed_replays=timed_final=timed_bad_final=timed_lost_data=0;
 timed_stale=timed_prepare_ms>=500;timed_ack_due=timed_deadline=0;now_ms=0;fm_retry_clear(&ir_retry);
}
static int timed_send(const uint8_t *p,unsigned n){
 if(!fm_retry_data(p,n))return 0;
 if(!timed_count){
  /* Recorded request-to-response preparation delay: 712 ms; peer's first
   * timeout/retry at 500 ms is already queued before physical TX starts. */
  now_ms=timed_prepare_ms;
  if(timed_mode==2 && timed_stale && fm_retry_pre_tx_satisfied(p,n,recorded_f5,7)){timed_stale=0;puts("satisfied 1");}
 }
 if(timed_retry){
  timed_replays++;
  /* A queued retry can start TX across the peer's short ACK transmission.
   * Both IR receivers are disabled during their own TX. Neither frame is
   * accepted in this collision. This is a modeled schedule, not a measured
   * GamePad optical arrival timestamp. */
  if(timed_ack_due && now_ms>=timed_ack_due-1 && now_ms<timed_ack_due+5){
   timed_collisions++;timed_ack_due=0;now_ms+=45;return 1;
  }
 }
 if(timed_mode==2 && !timed_retry && timed_count==9 && !timed_lost_data){
  /* Independent fresh retry: lose data packet ten, then request it only
   * after TX. A pre-TX filter must not suppress this later retransmission. */
  timed_lost_data=1;now_ms+=45;timed_ack_due=0;timed_deadline=now_ms+500;return 1;
 }
 now_ms+=45;timed_count++;
 unsigned h=(p[2]&64)?4:3;timed_final=p[h+2]==0xf1;
 timed_bad_final=timed_count==20 && !timed_final;
 timed_ack_due=now_ms+2;timed_deadline=now_ms+500;return 1;
}
static void prepolicy(void){
 uint8_t tx[10]={0xa5,0x12,6,0,0,0xf1,1,2,3,0};tx[9]=fm_retry_crc(tx,9);
 uint8_t rx[8];memcpy(rx,recorded_f5,7);
 assert(fm_retry_pre_tx_satisfied(tx,10,rx,7));
 assert(!fm_retry_pre_tx_satisfied(tx,10,rx,6));assert(!fm_retry_pre_tx_satisfied(tx,10,rx,8));
 rx[1]=0x13;rx[6]=fm_retry_crc(rx,6);assert(!fm_retry_pre_tx_satisfied(tx,10,rx,7));
 memcpy(rx,recorded_f5,7);rx[6]^=1;assert(!fm_retry_pre_tx_satisfied(tx,10,rx,7));
 memcpy(rx,recorded_f5,7);rx[5]=0xf2;rx[6]=fm_retry_crc(rx,6);assert(!fm_retry_pre_tx_satisfied(tx,10,rx,7));
 memcpy(rx,recorded_f5,7);tx[5]=0xf3;tx[9]=fm_retry_crc(tx,9);assert(!fm_retry_pre_tx_satisfied(tx,10,rx,7));
 puts("prepolicy passed");
}
static int timed_receive(uint8_t *p,unsigned *waited){
 uint64_t begin=now_ms;
 if(timed_stale){timed_stale=0;now_ms+=2;memcpy(p,recorded_f5,7);timed_retry=1;*waited=2;return 7;}
 if(!timed_ack_due){now_ms=timed_deadline;memcpy(p,recorded_f5,7);timed_retry=1;*waited=(unsigned)(now_ms-begin);return 7;}
 if(now_ms<timed_ack_due)now_ms=timed_ack_due;
 timed_ack_due=0;timed_retry=0;
 unsigned n=7,credit=timed_final?7:timed_count==19?417:517;
 p[0]=0xa5;p[1]=0x12;p[2]=3;p[3]=credit>>8;p[4]=credit;p[5]=timed_final?0xf3:0xf2;
 if(timed_bad_final){p[2]=6;p[3]=2;p[4]=5;p[5]=0xf4;p[6]=3;p[7]=0x27;p[8]=0x60;n=10;}
 p[n-1]=fm_retry_crc(p,n-1);*waited=(unsigned)(now_ms-begin);return n;
}

void LightLock_Init(LightLock *p){*p=0;}void LightLock_Lock(LightLock *p){(void)p;}void LightLock_Unlock(LightLock *p){(void)p;}
uint64_t osGetTime(void){return now_ms;}uint64_t svcGetSystemTick(void){return now_ms*SYSCLOCK_ARM11/1000;}int svcSleepThread(int64_t n){now_ms+=n/1000000;return 0;}
int fm_system_steps_read(uint32_t *d,uint32_t *n,int force){assert(force);reads++;*d=walking.day;*n=walking.total;return walking.valid;}
const FmSystemSteps *fm_system_steps_state(void){return &walking;}
void fm_system_steps_json(char *out,size_t n){snprintf(out,n,"{}");}void fm_system_steps_applied(uint32_t n){walking.meter_total=n;}
static void show(const char *tag,const uint8_t *p,unsigned n){printf("%s ",tag);for(unsigned i=0;i<n;i++)printf("%02x",p[i]);puts("");}
static int transmit(const uint8_t *p,unsigned n){sends++;if(!timed_mode || !timed_send(p,n))now_ms+=3;show("wire",p,n);return send_failure;}
static int receive(uint8_t *p,unsigned cap,unsigned timeout,unsigned *waited){
 if(timed_mode)return timed_receive(p,waited);
 if(at==used){*waited=timeout;now_ms+=timeout;return 0;}
 assert(sizes[at]<=cap);memcpy(p,incoming[at],sizes[at]);*waited=2;now_ms+=2;return (int)sizes[at++];
}
static unsigned hex(uint8_t *p,const char *s){unsigned n=0;assert(strlen(s)%2==0);while(*s){unsigned v;assert(sscanf(s,"%2x",&v)==1);p[n++]=v;s+=2;assert(n<=1024);}return n;}
static void policy(void){
 uint32_t day,count;uint16_t hours[24];unsigned minute;walking.valid=1;walking.day=0;walking.total=65;walking.hours[0]=65;
 /* An existing Mario counter must survive idle/update/start polling. */
 for(unsigned i=0;i<10;i++){assert(!emu_engine_system_steps(&day,&count,1));assert(!emu_engine_step_hours(&day,hours,&minute));}assert(reads==0);
 assert(emu_runtime_request_step_import());assert(emu_engine_system_steps(&day,&count,0));assert(count==65 && reads==1);
 assert(emu_engine_step_hours(&day,hours,&minute));assert(hours[0]==65);assert(!emu_engine_step_hours(&day,hours,&minute));
 assert(!emu_engine_system_steps(&day,&count,1));assert(reads==1);
 assert(emu_runtime_request_step_import());game_profile=1;assert(!emu_engine_system_steps(&day,&count,1));assert(!emu_runtime_request_step_import());assert(!emu_engine_step_hours(&day,hours,&minute));assert(reads==1);
 game_profile=0;assert(!emu_engine_system_steps(&day,&count,1));ir_realtime=1;assert(!emu_runtime_request_step_import());ir_realtime=0;
 walking.valid=0;assert(emu_runtime_request_step_import());assert(!emu_engine_system_steps(&day,&count,1));assert(reads==2);assert(!emu_engine_step_hours(&day,hours,&minute));assert(!emu_engine_system_steps(&day,&count,1));
 puts("policy passed");
}
int main(void){
 active=1;lock_ready=1;send_ir=transmit;receive_ir=receive;
 char command[30000];setvbuf(stdout,NULL,_IOLBF,0);
 while(fgets(command,sizeof command,stdin)){
  command[strcspn(command,"\r\n")]=0;
  char *kind=strtok(command," ");if(!kind)continue;
  if(!strcmp(kind,"tx")){uint8_t p[1024];char *s=strtok(NULL," ");assert(s);unsigned n=hex(p,s);emu_engine_transmit(p,n);puts("done");}
  else if(!strcmp(kind,"rx")){
   used=at=0;char *s;while((s=strtok(NULL," "))){assert(used<12);sizes[used]=hex(incoming[used],s);used++;}
   uint8_t p[1024];unsigned waited;int n=emu_engine_receive(p,sizeof p,timed_mode?3000:100,&waited);if(n>0)show("native",p,n);printf("result %d %u\n",n,waited);puts("done");
  }else if(!strcmp(kind,"clear")){fm_retry_clear(&ir_retry);puts("done");}
  else if(!strcmp(kind,"fail")){send_failure=1;puts("done");}
  else if(!strcmp(kind,"prepolicy")){prepolicy();puts("done");}
  else if(!strcmp(kind,"timing")){char *n=strtok(NULL," ");assert(n);timed_prepare_ms=(unsigned)atoi(n);puts("done");}
  else if(!strcmp(kind,"timed-old")){timed_begin(1);puts("done");}
  else if(!strcmp(kind,"timed-fixed")){timed_begin(2);puts("done");}
  else if(!strcmp(kind,"timed-off")){timed_mode=0;puts("done");}
  else if(!strcmp(kind,"timed-state")){printf("peer %u replays %u collisions %u bad_final %u\n",timed_count,timed_replays,timed_collisions,timed_bad_final);puts("done");}
  else if(!strcmp(kind,"policy")){policy();puts("done");}
 }
 return 0;
}
