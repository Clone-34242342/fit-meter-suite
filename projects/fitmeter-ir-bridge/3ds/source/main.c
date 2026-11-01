/* Computer-controlled raw IR bridge. No meter commands run autonomously. */
#include <3ds.h>
#include <3ds/ipc.h>
#include <arpa/inet.h>
#include <sys/socket.h>
#include <sys/select.h>
#include <fcntl.h>
#include <unistd.h>
#include <errno.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <malloc.h>
#include <sys/stat.h>
#include <dirent.h>
#include "protocol.h"
#include "emu_runtime.h"
#include "emu_pacing.h"
#include "cue_audio.h"
#include "ir_receive_policy.h"
#include "ir_wait_result.h"
#include "ir_session_policy.h"
#include "ir_uart_3ds.h"
#include "app_version.h"
#include "system_steps.h"
#include "ir_rx_batch.h"
#include "ir_retry.h"
static FmRxBatch uart_rx_batch;
#include "recorder.h"
#include "app_install.h"
#include "asset_install.h"
#include "operation_plan.h"
#include "sync_dump.h"
/* libctru reapplies this setting after HOME/sleep transitions. */
bool __ctru_speedup=true;
static bool cpu_new_model;
static Result cpu_speedup_result=(Result)-1;
static u8 operation_blob[FM_OPERATION_MAX];
static u32 operation_size,operation_crc,operation_received,operation_running_crc;
static FILE *operation_upload_file;
static int operation_ready,operation_executing;
#define CANONICAL_APP "sdmc:/3ds/fitmeterbridge/fitmeterbridge.3dsx"
static char running_path[256];
#define CAPTURE_DIR "sdmc:/3ds/fitmeterbridge/captures"
#define SYNC_DUMP_DIR "sdmc:/3ds/fitmeterbridge/meter-sync"
#define HOST_DEFAULT "10.0.0.123"
#define HOST_PORT 33333
#define RING_SIZE 16384u
#define QUEUE_SIZE 65536u
#define REQUEST_MAX 8192u
static PrintConsole top_console,bottom_console;
static u32 *shared,*soc_buffer;
static u8 *tx_buffer;
static Handle receive_event,send_event;
static u64 rx_armed_ticks;static u32 rx_generation;
static u8 queue[QUEUE_SIZE],request[REQUEST_MAX],reply[QUEUE_SIZE];
static u32 head,queued,seen,dropped,rx_total,tx_total,rx_count_polls,rx_live_collections;
static int ir_initialized,rx_active,quit,link_up;
static int tx_blocked;
static u32 last_ir_status;
static int net_error;
static const char *net_stage="starting";
static Result ir_result;
static Result audio_result;
static u8 baud=3,last_op;
static u64 last_draw;
static char host[64]=HOST_DEFAULT;
static FILE *checkpoint_file,*update_file;
static u32 update_size,update_expected_crc,update_received,update_crc;
static const char *update_target;
static u64 recording_started;
static u32 recording_dropped,recording_overflow;
static int plan_active,plan_screen_drawn,last_capture_saved;
static u32 rx_wanted_size,rx_transfer_size=RING_SIZE;
static int rx_exact,handshake_complete,plan_ack_only,plan_passive,plan_identity_probe;
static u32 rx_exact_completions,rx_reconfigurations,rx_wait_timeouts,rx_wait_failures,rx_empty_completions,tx_wait_timeouts;
static Result rx_last_wait_result,tx_last_wait_result;
static u64 plan_started_ticks;
static const char *test_phase="IDLE - no retries needed";
static int music_mode,lcd_initialized,screens_off;
static Result screen_result,power_result;
static int power_initialized;
static u64 shutdown_deadline,paused_shutdown_ticks;
static int emulation_mode;
static u16 emulator_bottom_cache[320*240];
static unsigned emulator_draw_generation;
static u64 emulator_status_draw;
static int emulator_send(const u8 *,unsigned);
static int emulator_receive(u8 *,unsigned,unsigned,unsigned *);
static void emulator_session(int);
static FmIRSession emulator_ir_session;
static FILE *firmware_upload;
static u32 firmware_received,firmware_crc,firmware_expected_crc;
static const char *firmware_target;
static unsigned shutdown_seconds(void){
 if(!shutdown_deadline)return 0;
 u64 now=svcGetSystemTick();
 return now>=shutdown_deadline?0:(unsigned)((shutdown_deadline-now+SYSCLOCK_ARM11-1)/SYSCLOCK_ARM11);
}
static int feedback_color; /* 0 yellow idle, 1 green retry, 2 red stop */
static char plan_checkpoints[8192];
static size_t plan_checkpoint_size;
static u8 plan_trace[196608],plan_stream[FM_MAX_FRAME*2];
static FmSyncDump meter_dump;
static int sync_dump_active,last_dump_complete;
static unsigned last_dump_id;
static u32 execute_plan(const u8 *,u32);
static size_t plan_trace_size,plan_stream_size,plan_consumed;
static u32 plan_trace_dropped;
static u64 plan_started,plan_deadline;
static FmSession local_session;
static void checkpoint(const char *stage,Result result){
 if(emulation_mode){emu_runtime_checkpoint(stage,result);return;}
 if(plan_active){
  if(plan_checkpoint_size+128<sizeof plan_checkpoints)plan_checkpoint_size+=(size_t)snprintf(plan_checkpoints+plan_checkpoint_size,sizeof plan_checkpoints-plan_checkpoint_size,"%llu %s result=%08lX elapsed_us=%llu\n",(unsigned long long)osGetTime(),stage,(unsigned long)(u32)result,(unsigned long long)((svcGetSystemTick()-plan_started_ticks)*1000000ULL/SYSCLOCK_ARM11));
  return;
 }
 if(checkpoint_file){fprintf(checkpoint_file,"%llu %s result=%08lX queued=%lu seen=%lu\n",(unsigned long long)osGetTime(),stage,(unsigned long)(u32)result,(unsigned long)queued,(unsigned long)seen);fflush(checkpoint_file);}
}
static u32 crc32_update(u32 crc,const u8 *p,u32 n){while(n--){crc^=*p++;for(int i=0;i<8;i++)crc=(crc>>1)^((crc&1)?0xedb88320u:0);}return crc;}
static int asset_fingerprint(const char *path,u32 *size,u32 *crc){
 FILE *f=fopen(path,"rb");if(!f)return -1;u8 block[4096];size_t n;u32 total=0,value=0xffffffff;
 while((n=fread(block,1,sizeof block,f))){total+=(u32)n;if(total>65536)break;value=crc32_update(value,block,(u32)n);}
 int failed=ferror(f) || total!=65536;fclose(f);if(failed)return -1;*size=total;*crc=value^0xffffffff;return 0;
}
static Result prepare_relaunch(const char *path){
 Handle loader;Result r=svcConnectToPort(&loader,"hb:ldr");if(R_FAILED(r))return r;
 u32 *c=getThreadCommandBuffer();c[0]=IPC_MakeHeader(2,0,2);c[1]=IPC_Desc_StaticBuffer(strlen(path)+1,0);c[2]=(u32)path;
 r=svcSendSyncRequest(loader);if(R_SUCCEEDED(r))r=(Result)c[1];
 if(R_SUCCEEDED(r)){u8 args[256]={0};args[0]=1;snprintf((char *)args+4,sizeof args-4,"sdmc:%s",path);c=getThreadCommandBuffer();c[0]=IPC_MakeHeader(3,0,2);c[1]=IPC_Desc_StaticBuffer(sizeof args,1);c[2]=(u32)args;r=svcSendSyncRequest(loader);if(R_SUCCEEDED(r))r=(Result)c[1];}
 svcCloseHandle(loader);return r;
}
static u32 read32(const u8 *p){return ((u32)p[0]<<24)|((u32)p[1]<<16)|((u32)p[2]<<8)|p[3];}
static void write32(u8 *p,u32 x){p[0]=x>>24;p[1]=x>>16;p[2]=x>>8;p[3]=x;}
static void collect(u32 count){
 if(rx_exact && count>rx_transfer_size){ir_result=(Result)-1;checkpoint("rx-invalid-fixed-count",(Result)count);return;}
 u32 delta=count-seen;
 if(emulation_mode && delta){
  u8 prefix[16];u32 start=delta>rx_transfer_size?count-rx_transfer_size:seen;
  u32 available=count-start,n=available<sizeof prefix?available:sizeof prefix;
  volatile const u8 *raw=(volatile const u8 *)shared;
  for(u32 i=0;i<n;i++)prefix[i]=raw[(start+i)%rx_transfer_size];
  emu_runtime_rx_chunk(rx_generation,seen,count,queued,prefix,n,(svcGetSystemTick()-rx_armed_ticks)*1000000ULL/SYSCLOCK_ARM11);
 }
 if(delta>rx_transfer_size){dropped+=delta-rx_transfer_size;seen=count-rx_transfer_size;}
 volatile const u8 *ring=(volatile const u8 *)shared;
 while(seen!=count){u8 byte=ring[(seen++)%rx_transfer_size];rx_total++;
  if(queued==QUEUE_SIZE){head=(head+1)%QUEUE_SIZE;queued--;dropped++;}
  queue[(head+queued)%QUEUE_SIZE]=byte;queued++;
 }
}
static Result stop_ir(void){if(rx_active){int trace=last_op==2 || last_op==4;if(trace)checkpoint("rx-stop-before",0);u32 count=seen;Result r=IRU_WaitRecvTransfer(&count);if(trace)checkpoint("rx-stop-after",r);if(R_SUCCEEDED(r))collect(count);else ir_result=r;rx_active=0;return r;}return 0;}
static Result start_ir(void){
 if(!ir_initialized)return ir_result;
 if(tx_blocked)return (Result)-1;
 if(rx_active)return 0;
 seen=0;rx_exact=rx_wanted_size!=0;rx_transfer_size=rx_exact?rx_wanted_size:RING_SIZE;
 if(receive_event)svcClearEvent(receive_event);
 Result r=IRU_StartRecvTransfer(rx_transfer_size,rx_exact?0:1);rx_active=R_SUCCEEDED(r);ir_result=r;
 if(rx_active){rx_armed_ticks=svcGetSystemTick();rx_generation++;}
 if(plan_active)checkpoint(rx_exact?(rx_transfer_size==8?"rx-exact-advertisement-armed":rx_transfer_size==7?"rx-exact-ack-armed":"rx-exact-tail-armed"):"rx-variable-armed",r);
 return r;
}
static Result set_receive_size(u32 size){
 if(rx_active && rx_wanted_size==size)return 0;
 if(rx_active)stop_ir();
 rx_wanted_size=size;rx_reconfigurations++;return start_ir();
}
static void poll_ir(void){
 if(rx_active && receive_event){
  Result waited=svcWaitSynchronization(receive_event,0);rx_last_wait_result=waited;
  if(!fm_wait_signaled(waited)){
   if(fm_wait_timed_out(waited))rx_wait_timeouts++;
   else{rx_wait_failures++;checkpoint("rx-wait-unexpected-status",waited);stop_ir();ir_result=waited;}
   return;
  }
  u32 previous_total=rx_total;
  if(rx_exact){rx_exact_completions++;checkpoint("rx-exact-event",0);}
  stop_ir();
  if(previous_total==rx_total){rx_empty_completions++;checkpoint("rx-empty-completion",0);}
  /* Let the local parser reply directly, without starting and cancelling RX. */
  if(!plan_active || !queued)start_ir();
 }
}
static void finish_recording(void){
 if(!recorder_active())return;
 stop_ir();
 if(queued){u8 chunk[1024];while(queued){u32 n=queued<sizeof chunk?queued:sizeof chunk;for(u32 i=0;i<n;i++)chunk[i]=queue[(head+i)%QUEUE_SIZE];head=(head+n)%QUEUE_SIZE;queued-=n;if(recorder_append((svcGetSystemTick()-recording_started)*1000000ULL/SYSCLOCK_ARM11,chunk,n)){recording_overflow+=n+queued;head=queued=0;break;}}}
 int saved=recorder_end((svcGetSystemTick()-recording_started)*1000000ULL/SYSCLOCK_ARM11,dropped-recording_dropped+recording_overflow);
 feedback_color=2;test_phase=saved?"RECORDING SAVE FAILED":*recorder_error()?"SAVED - capture buffer was full":"RECORDING SAVED - Y for another";last_draw=0;
}
static void toggle_recording(void){
 if(recorder_active()){finish_recording();return;}
 if(plan_active || update_file || operation_upload_file || !ir_initialized || tx_blocked){test_phase="Cannot record during another operation";last_draw=0;return;}
 stop_ir();head=queued=0;rx_wanted_size=0;recording_dropped=dropped;recording_overflow=0;recording_started=svcGetSystemTick();
 if(recorder_begin(CAPTURE_DIR,osGetTime(),baud)){test_phase=recorder_error();last_draw=0;return;}
 Result armed=start_ir();
 if(R_FAILED(armed)){finish_recording();test_phase="Recorder IR start failed";return;}
 music_mode=0;feedback_color=1;test_phase="PASSIVE RECORDING - Y to stop/save";last_draw=0;
}
static void recording_collect(void){
 if(!recorder_active() || !queued)return;
 /* Receiver was re-armed by poll_ir before this RAM copy. No SD write here. */
 u8 chunk[1024];while(queued){u32 n=queued<sizeof chunk?queued:sizeof chunk;for(u32 i=0;i<n;i++)chunk[i]=queue[(head+i)%QUEUE_SIZE];head=(head+n)%QUEUE_SIZE;queued-=n;
  if(recorder_append((svcGetSystemTick()-recording_started)*1000000ULL/SYSCLOCK_ARM11,chunk,n)){recording_overflow+=n;finish_recording();return;}
 }
}
static void json_escape_title(const char *source,char *out,size_t capacity){
 size_t n=0;while(*source && n+2<capacity){unsigned char c=(unsigned char)*source++;if(c=='"' || c=='\\')out[n++]='\\';out[n++]=c<32?' ':(char)c;}out[n]=0;
}
static void draw_song_screen(void){
 if(recorder_active() || (!music_mode && !plan_active)){
  consoleSelect(&bottom_console);printf("\x1b[%d;30m",recorder_active()?42:feedback_color==2?41:43);consoleClear();
  printf("\x1b[3;3HFit Meter Passive Recorder");
  printf("\x1b[7;3H%s",recorder_active()?"RECORDING - receives only":"IDLE / RECORDING STOPPED");
  printf("\x1b[10;3HCapture: %06u   Bytes: %lu",recorder_id(),(unsigned long)recorder_bytes());
  printf("\x1b[13;3H%s",test_phase);
  printf("\x1b[17;3HY: %s",recorder_active()?"STOP and SAVE":"START a new recording");
  printf("\x1b[20;3HWorks without the computer.");
  printf("\x1b[22;3HSTART: save and exit");consoleSelect(&top_console);return;
 }

 char song[256];cue_audio_get_title(song,sizeof song);
 consoleSelect(&bottom_console);printf("\x1b[%d;30m",feedback_color==1?42:feedback_color==2?41:43);consoleClear();
 printf("\x1b[3;3H3DS Mario Kart World Music");
 printf("\x1b[8;3H%s",music_mode || feedback_color==1?"NOW PLAYING":"MUSIC READY");
 printf("\x1b[11;3H");unsigned column=0;
 for(const char *p=song;*p;p++){if(column>=35){printf("\n  ");column=0;}putchar((unsigned char)*p);column++;}
 if(shutdown_deadline){unsigned seconds=shutdown_seconds();printf("\x1b[18;3HPower off in %02u:%02u",seconds/60,seconds%60);}
 else if(R_FAILED(power_result))printf("\x1b[18;3HTimer unavailable: %08lX",(unsigned long)(u32)power_result);
 else printf("\x1b[18;3HShutdown timer: off");
 printf("\x1b[20;3HD-pad Right: skip song");
 printf("\x1b[21;3HDown: 30 min timer  Up: cancel");
 printf("\x1b[22;3HSELECT: screens off/on");
 printf("\x1b[24;3H%s",music_mode?"START: stop music and exit":feedback_color==1?"Test active":"IR testing stopped");
 consoleSelect(&top_console);
}
static void toggle_emulator(void){
  if(emulation_mode){
   emu_runtime_stop();emulation_mode=0;stop_ir();head=queued=0;
   if(paused_shutdown_ticks)shutdown_deadline=svcGetSystemTick()+paused_shutdown_ticks;
   paused_shutdown_ticks=0;test_phase="Emulator stopped - EEPROM saved";
  }else{
   finish_recording();stop_ir();head=queued=0;rx_wanted_size=0;
   music_mode=0;feedback_color=0;cue_audio_set_active(false);
   if(screens_off && lcd_initialized && R_SUCCEEDED(GSPLCD_PowerOnBacklight(GSPLCD_SCREEN_BOTH)))screens_off=0;
   int error=emu_runtime_start(emulator_send,emulator_receive,emulator_session);
   if(!error){emulation_mode=1;paused_shutdown_ticks=shutdown_deadline>svcGetSystemTick()?shutdown_deadline-svcGetSystemTick():0;shutdown_deadline=0;}
   else{test_phase="Emulator start failed - check firmware";checkpoint("emulator-start-error",error);}
  }last_draw=0;emulator_status_draw=0;

}
static int pump(void){
 aptSetHomeAllowed(!plan_active && !emu_runtime_ir_active());
 if(!aptMainLoop()){quit=1;return -1;}hidScanInput();u32 keys=hidKeysDown();if((keys&KEY_X) && !plan_active && !update_file && !operation_upload_file && !firmware_upload){
  toggle_emulator();
 }
 if(emulation_mode){
  int import_pressed=(keys&KEY_R)!=0;
  if(keys&KEY_TOUCH){touchPosition touch;hidTouchRead(&touch);if(touch.py>=208)import_pressed=1;}
  if(import_pressed){emu_runtime_request_step_import();emulator_status_draw=0;last_draw=0;}
  if(keys&(KEY_DLEFT|KEY_DRIGHT)){emu_runtime_step_speed(keys&KEY_DLEFT?-1:1);emulator_status_draw=0;last_draw=0;}
  u32 held=hidKeysHeld();emu_runtime_input((held&KEY_Y?1:0)|(held&KEY_B?2:0)|(held&KEY_A?4:0));
  emu_runtime_audio();
  unsigned generation=emu_runtime_generation();
  if(osGetTime()-last_draw>=33 && (generation!=emulator_draw_generation || osGetTime()-last_draw>=500)){
   emulator_draw_generation=generation;
   last_draw=osGetTime();top_console.frameBuffer=(u16 *)gfxGetFramebuffer(GFX_TOP,GFX_LEFT,NULL,NULL);bottom_console.frameBuffer=(u16 *)gfxGetFramebuffer(GFX_BOTTOM,GFX_LEFT,NULL,NULL);
   emu_runtime_render(top_console.frameBuffer);
   if(!emulator_status_draw || osGetTime()-emulator_status_draw>=500){
   emulator_status_draw=osGetTime();consoleSelect(&bottom_console);printf("\x1b[0m");consoleClear();
   printf("Data source: %s\n",emu_runtime_game_profile()?"MARIO GAME (PTM disabled)":"3DS ACTIVITY LOG");
   printf("FIT METER EMULATOR " FM_APP_VERSION " - %s\nD-pad LEFT/RIGHT: change speed\nNew 3DS fast CPU + L2: %s\n\nX: stop emulation / save EEPROM\nY: left   B: center   A: right\nHold B to wake / connect.\n\nNative timer scheduling: 64 Hz.\nIR sessions always use 1x timing.\nIR: direct UART + TEMT.\nSensors are modeled.\nLogs saved on SD; Wi-Fi connected.\n",emu_runtime_speed_label(),R_SUCCEEDED(cpu_speedup_result)?"ON":"unavailable");
   const FmSystemSteps *walk=fm_system_steps_state();if(walk->valid)printf("3DS steps today: %lu / meter: %lu\n",(unsigned long)walk->total,(unsigned long)walk->meter_total);else printf("3DS step reader unavailable: %ld\n",(long)walk->result);
   if(walk->valid){printf("Wii U activity: estimated (%u min)\n",walk->activity_minutes);printf("Hourly steps (console clock):\n");for(unsigned h=0;h<24;h++){printf("%02u:%-5u ",h,walk->hours[h]);if(h%4==3)printf("\n");}}
   char import_status[80];emu_runtime_import_message(import_status,sizeof import_status);
   printf("\x1b[27;1H\x1b[30;47mR / TAP HERE: Import 3DS steps\x1b[0m\n%.39s",import_status);
   memcpy(emulator_bottom_cache,bottom_console.frameBuffer,sizeof emulator_bottom_cache);
   }else memcpy(bottom_console.frameBuffer,emulator_bottom_cache,sizeof emulator_bottom_cache);
   gfxFlushBuffers();gfxSwapBuffers();gspWaitForVBlank();
  }return 0;
 }
 if(keys&KEY_START){quit=1;return -1;}
 if(keys&KEY_Y)toggle_recording();
 if((keys&KEY_L) && !plan_active && !recorder_active() && !music_mode && !update_file && !operation_upload_file){
  u8 plan[8]={0};write32(plan,60000);plan[4]=3;plan[6]=7;execute_plan(plan,8);
 }
 if((keys&KEY_SELECT) && lcd_initialized){
  screen_result=screens_off?GSPLCD_PowerOnBacklight(GSPLCD_SCREEN_BOTH):GSPLCD_PowerOffBacklight(GSPLCD_SCREEN_BOTH);
  if(R_SUCCEEDED(screen_result))screens_off=!screens_off;
  last_draw=0;
 }
 if(keys&KEY_DDOWN){
  if(power_initialized){shutdown_deadline=svcGetSystemTick()+(u64)SYSCLOCK_ARM11*30*60;power_result=0;checkpoint("shutdown-timer-30min",0);}
  last_draw=0;
 }
 if(keys&KEY_DUP){shutdown_deadline=0;last_draw=0;}
 if(shutdown_deadline && svcGetSystemTick()>=shutdown_deadline){
  shutdown_deadline=0;finish_recording();stop_ir();cue_audio_set_active(false);
  power_result=PTMSYSM_ShutdownAsync(5000000000ULL);checkpoint("shutdown-request",power_result);
  if(R_SUCCEEDED(power_result)){quit=1;return -1;}
  if(lcd_initialized && screens_off && R_SUCCEEDED(GSPLCD_PowerOnBacklight(GSPLCD_SCREEN_BOTH)))screens_off=0;
  last_draw=0;
 }
 if((keys&KEY_DRIGHT) && music_mode){cue_audio_skip();last_draw=0;}
 poll_ir();recording_collect();
 cue_audio_set_active(!recorder_active() && (music_mode || feedback_color==1));
 if(!screens_off && (!plan_active || !plan_screen_drawn) && osGetTime()-last_draw>500){last_draw=osGetTime();top_console.frameBuffer=(u16 *)gfxGetFramebuffer(GFX_TOP,GFX_LEFT,NULL,NULL);bottom_console.frameBuffer=(u16 *)gfxGetFramebuffer(GFX_BOTTOM,GFX_LEFT,NULL,NULL);consoleSelect(&top_console);printf("\x1b[0m");consoleClear();
  puts("FIT METER IR BRIDGE " FM_APP_VERSION " MUSIC CUE\n");printf("Computer: %s:%d\nNetwork: %s\n",host,HOST_PORT,link_up?"CONNECTED":"connecting...");
  printf("Network stage: %s  errno: %d\n",net_stage,net_error);
  printf("Test: %s\n",test_phase);
  printf("Music: %s  result: %08lX\n",cue_audio_state()==1?"ready":cue_audio_state()<0?"unavailable":"buffering",(unsigned long)audio_result);
  printf("IR: %s  bitrate value: %u\nResult: %08lX\n",rx_active?"receiving":"stopped",baud,(unsigned long)ir_result);
  printf("RX total: %lu   queued: %lu\nTX total: %lu   dropped: %lu\nLast computer operation: %u\n",(unsigned long)rx_total,(unsigned long)queued,(unsigned long)tx_total,(unsigned long)dropped,last_op);
  if(music_mode)puts("\nRandom music streaming over Wi-Fi.\nIR testing is stopped.\n\nSTART: stop music and exit.");
  else puts("\nX: Fit Meter emulator.\nY: start/stop passive SD recording.\nL: read-only sync + dump real meter.\nNo computer needed for recording.\nPoint at the working GamePad sync.\n\nSTART: save recording and exit.");
  if(last_dump_id)printf("\nMeter sync dump #%u: %s\n",last_dump_id,last_dump_complete?"COMPLETE":"PARTIAL / failed");
  draw_song_screen();
  gfxFlushBuffers();gfxSwapBuffers();gspWaitForVBlank();if(plan_active)plan_screen_drawn=1;
 }
 return 0;
}
static int wait_fd(int fd,int writing){
 while(!quit){if(pump())return -1;fd_set set;FD_ZERO(&set);FD_SET(fd,&set);struct timeval t={0,10000};
  int r=select(fd+1,writing?NULL:&set,writing?&set:NULL,NULL,&t);if(r>0)return 0;if(r<0 && errno!=EINTR){net_error=errno;return -1;}
 }return -1;
}
static int receive_exact(int fd,u8 *p,size_t n){while(n){if(wait_fd(fd,0))return -1;int k=recv(fd,p,n,0);if(k==0){net_error=ECONNRESET;return -1;}if(k<0){if(errno==EWOULDBLOCK || errno==EAGAIN || errno==EINTR)continue;net_error=errno;return -1;}p+=k;n-=k;}return 0;}
static int send_exact(int fd,const u8 *p,size_t n){while(n){if(wait_fd(fd,1))return -1;int k=send(fd,p,n,0);if(k<=0){if(k<0 && (errno==EWOULDBLOCK || errno==EAGAIN || errno==EINTR))continue;net_error=errno;return -1;}p+=k;n-=k;}return 0;}
static int send_message(int fd,u8 op,u8 error,u32 id,const u8 *p,u32 n){u8 h[16]={'F','M','B','1',op,error,0,0};write32(h+8,id);write32(h+12,n);return send_exact(fd,h,16)||send_exact(fd,p,n);}
static u32 pop_bytes(u8 *out,u32 max){u32 n=queued<max?queued:max;for(u32 i=0;i<n;i++)out[i]=queue[(head+i)%QUEUE_SIZE];head=(head+n)%QUEUE_SIZE;queued-=n;return n;}
static Result transmit(const u8 *data,u32 n){
 if(recorder_active())return (Result)-1;
 if(!ir_initialized)return ir_result;
 if(!tx_buffer || !n || n>2048 || tx_blocked)return (Result)-1;
 checkpoint("tx-enter",0);stop_ir();memcpy(tx_buffer,data,n);
 Handle event=send_event;Result r=event?0:(Result)-1;checkpoint("tx-event",r);
 u64 sent_at=svcGetSystemTick();Result done=(Result)-1,restart=0;unsigned busy_retries=0;
 if(R_SUCCEEDED(r)){svcClearEvent(event);r=IRU_StartSendTransfer(tx_buffer,n);}
 if(R_SUCCEEDED(r)){
  done=svcWaitSynchronization(event,1000000000LL);
  /* Do not issue command 4: the installed service's handler dereferences an
   * invalid pointer. Its send event remains our completion notification. */
  tx_last_wait_result=done;r=fm_wait_signaled(done)?0:(Result)-1;
  if(fm_wait_signaled(done)){
   /* The service signals completion just BEFORE setting mode back to ready
    * (IR module 10B780..10B844). Arm RX before queries/logging. A tiny race
    * can return busy; only that result is retried, with a bounded deadline. */
   u64 deadline=svcGetSystemTick()+SYSCLOCK_ARM11/200;
   do{
    restart=start_ir();
    if(!fm_ir_service_busy((u32)restart))break;
    busy_retries++;svcSleepThread(100000LL);
   }while(svcGetSystemTick()<deadline);
   u64 armed_at=svcGetSystemTick();
   checkpoint("tx-event-wait-after",done);
   checkpoint("tx-to-rx-us",(Result)((armed_at-sent_at)*1000000ULL/SYSCLOCK_ARM11));
   checkpoint("rx-busy-retries",(Result)busy_retries);
   checkpoint("rx-restart-after",restart);
   /* Command 16 writes ONE byte of the reply word, not an error bitmask.
    * RX is already running and may update this status: log it, do not
    * misattribute it (or stale upper bytes) as a new TX failure. */
   u32 *c=getThreadCommandBuffer();c[0]=IPC_MakeHeader(0x10,0,0);
   Result query=svcSendSyncRequest(iruGetServHandle());
   if(R_SUCCEEDED(query)){query=(Result)c[1];if(R_SUCCEEDED(query))last_ir_status=fm_ir_status_byte(c[2]);}
   checkpoint("post-tx-status-query",query);
   if(R_SUCCEEDED(query))checkpoint("post-tx-status-byte",(Result)last_ir_status);
  }else{
   if(fm_wait_timed_out(done))tx_wait_timeouts++;
   tx_blocked=1;checkpoint("tx-not-complete-no-cancel",done);
  }
 }else{checkpoint("tx-start-failed",r);restart=start_ir();}
 if(R_SUCCEEDED(r))tx_total+=n;
 return R_FAILED(r)?r:restart;
}
static void uart_collect(void *,const uint8_t *,unsigned);
static void uart_flush_rx_batch(void){
 if(!uart_rx_batch.count)return;
 emu_runtime_rx_chunk(uart_rx_batch.generation,uart_rx_batch.seen,uart_rx_batch.seen+uart_rx_batch.count,uart_rx_batch.queued,uart_rx_batch.prefix,uart_rx_batch.prefix_size,(svcGetSystemTick()-uart_rx_batch.armed_ticks)*1000000ULL/SYSCLOCK_ARM11);
 memset(&uart_rx_batch,0,sizeof uart_rx_batch);
}
static int32_t session_stop(void *context){(void)context;return stop_ir();}
static void session_discard(void *context){
 (void)context;checkpoint("rx-session-discard-bytes",(Result)queued);head=queued=seen=0;
}
static const FmIRSessionOps emulator_session_ops={NULL,session_stop,session_discard};
static void emulator_session(int enabled){
 if(emulator_ir_session.active==!!enabled)return;
 Result r=0;
 if(!enabled){uart_flush_rx_batch();r=fm_uart_3ds_end();if(r)tx_blocked=1;}
 else memset(&uart_rx_batch,0,sizeof uart_rx_batch);
 Result boundary=fm_ir_session_boundary(&emulator_ir_session,&emulator_session_ops,enabled);
 if(!r)r=boundary;
 if(enabled && !r){r=fm_uart_3ds_begin(uart_collect,NULL);rx_generation++;rx_armed_ticks=svcGetSystemTick();}
 emulator_ir_session.result=r;
 checkpoint(enabled?"direct-uart-session-begin":"direct-uart-session-end",r);
}

static void uart_collect(void *unused,const uint8_t *bytes,unsigned n){
 (void)unused;
 fm_rx_batch_add(&uart_rx_batch,bytes,n,rx_total,queued,rx_generation,rx_armed_ticks);
 for(unsigned i=0;i<n;i++){
  if(queued==QUEUE_SIZE){head=(head+1)%QUEUE_SIZE;queued--;dropped++;}
  queue[(head+queued)%QUEUE_SIZE]=bytes[i];queued++;rx_total++;
 }
}
static int emulator_send(const u8 *data,unsigned size){
 if(!emulator_ir_session.active || emulator_ir_session.result)return -1;
 FmUart *uart=fm_uart_3ds_state();int32_t r=fm_uart_send(uart,data,size);
 if(!r){
  tx_total+=size;rx_generation++;rx_armed_ticks=svcGetSystemTick();
  /* The UART drains RX immediately before TX. Only those collected bytes
   * may contain an already-satisfied retry. Data arriving after TX remains
   * in the hardware FIFO until receive() and must still trigger a replay. */
  unsigned post=uart->rx_bytes-uart->tx_rx_watermark;
  unsigned before=post<=queued?queued-post:0,satisfied=0;
  while(before>=7){
   u8 retry[7];for(unsigned i=0;i<7;i++)retry[i]=queue[(head+i)%QUEUE_SIZE];
   if(!fm_retry_pre_tx_satisfied(data,size,retry,sizeof retry))break;
   head=(head+7)%QUEUE_SIZE;queued-=7;before-=7;satisfied++;
  }
  if(satisfied)checkpoint("ir-pre-tx-retry-satisfied",(Result)satisfied);
 }
 uart_flush_rx_batch();
 /* All logging occurs after RX is enabled. */
 checkpoint("uart-send-result",r);
 if(!r){checkpoint("uart-tx-to-empty-us",(Result)(uart->tx_empty_us-uart->tx_start_us));checkpoint("uart-empty-to-rx-us",(Result)(uart->rx_enabled_us-uart->tx_empty_us));}
 checkpoint("uart-line-errors",(Result)uart->line_errors);
 return r?-1:0;
}
static int emulator_receive(u8 *data,unsigned capacity,unsigned timeout,unsigned *waited){
 if(!emulator_ir_session.active || emulator_ir_session.result){*waited=0;return -1;}
 u64 began=osGetTime(),last=began;u32 before=rx_total;
 while(emu_runtime_active()){
  int32_t r=fm_uart_receive(fm_uart_3ds_state());
  if(r){checkpoint("uart-receive-failed",r);*waited=(unsigned)(osGetTime()-began);return -1;}
  u64 now=osGetTime();if(before!=rx_total){before=rx_total;last=now;}
  if(queued>=capacity || (queued && now-last>=2) || now-began>=timeout)break;
  svcSleepThread(250000LL);
 }
 uart_flush_rx_batch();
 *waited=(unsigned)(osGetTime()-began);return (int)pop_bytes(data,capacity);
}
static u32 read_bytes(u32 timeout,u32 limit,u32 idle){
 u64 end=osGetTime()+timeout,last_change=osGetTime();u32 before=rx_total;
 while(!quit){pump();u64 now=osGetTime();if(rx_total!=before){before=rx_total;last_change=now;}
  if(queued>=limit || (queued && now-last_change>=idle) || now>=end)break;
  svcSleepThread(1000000LL);
 }return pop_bytes(reply,limit);
}
static void trace_frame(int sending,const u8 *data,size_t size){
 if(size+8>(sync_dump_active?sizeof plan_trace:49152u)-plan_trace_size){plan_trace_dropped+=(u32)size;return;}
 u8 *out=plan_trace+plan_trace_size;write32(out,(u32)(osGetTime()-plan_started));out[4]=(u8)sending;out[5]=0;out[6]=(u8)(size>>8);out[7]=(u8)size;memcpy(out+8,data,size);plan_trace_size+=size+8;
}
static int plan_direct;
static int local_send(void *unused,const u8 *data,size_t size){
 (void)unused;if(quit || osGetTime()>=plan_deadline)return -1;
 trace_frame(1,data,size);
 rx_wanted_size=(plan_identity_probe || !handshake_complete || plan_ack_only)?fm_ir_bootstrap_size(local_session.cid):0;
 if(plan_direct)return emulator_send(data,(unsigned)size);
 return R_FAILED(transmit(data,(u32)size))?-1:0;
}
static int local_receive(void *unused,FmFrame *frame,unsigned timeout){
 (void)unused;
 if(plan_consumed){memmove(plan_stream,plan_stream+plan_consumed,plan_stream_size-plan_consumed);plan_stream_size-=plan_consumed;plan_consumed=0;}
 int exact=!plan_passive && (plan_identity_probe || !handshake_complete || plan_ack_only);
 u32 wanted=exact?(plan_identity_probe?fm_ir_identity_probe_chunk(local_session.cid,plan_stream,plan_stream_size):fm_ir_bootstrap_chunk(local_session.cid,plan_stream,plan_stream_size)):0;
 if(!plan_direct && R_FAILED(set_receive_size(wanted)))return -2;
 u64 end=osGetTime()+timeout;if(end>plan_deadline)end=plan_deadline;
 while(osGetTime()<end){
  if(plan_direct && fm_uart_receive(fm_uart_3ds_state()))return -2;
  if(quit || pump())return -2;
  u32 room=(u32)(sizeof plan_stream-plan_stream_size);
  u32 added=pop_bytes(plan_stream+plan_stream_size,room);
  if(added)trace_frame(2,plan_stream+plan_stream_size,added); /* Keep bytes before CRC/framing rejection. */
  plan_stream_size+=added;
  while(plan_stream_size){
   if(exact && !(plan_identity_probe?fm_ir_identity_probe_prefix(local_session.cid,plan_stream,plan_stream_size):fm_ir_bootstrap_prefix(plan_stream,plan_stream_size))){memmove(plan_stream,plan_stream+1,--plan_stream_size);continue;}
   int count=fm_decode(plan_stream,plan_stream_size,frame);
   if(count>0){plan_consumed=(size_t)count;trace_frame(0,plan_stream,plan_consumed);return 0;}
   if(!count)break;
   memmove(plan_stream,plan_stream+1,--plan_stream_size);
  }
  if(!plan_direct && !rx_active){rx_wanted_size=exact?(plan_identity_probe?fm_ir_identity_probe_chunk(local_session.cid,plan_stream,plan_stream_size):fm_ir_bootstrap_chunk(local_session.cid,plan_stream,plan_stream_size)):0;if(R_FAILED(start_ir()))return -2;}
  svcSleepThread(1000000LL);
 }
 return quit || osGetTime()>=plan_deadline?-2:-1;
}
static u32 execute_plan(const u8 *p,u32 n){
 /* timeout u32, target u8, read count u8, reserved u16;
  * then command u8, reserved u8, argument u16, byte limit u16. */
 if(n<8 || p[5]>16 || n!=8u+6u*p[5] || (p[4]!=3 && p[4]!=4) || read32(p)<1000 || read32(p)>90000 || p[6]>7 || p[7] || (p[6] && p[5]) || (((p[6]==1 || p[6]==6) && p[4]!=4) || (((p[6]>=3 && p[6]<=5) || p[6]==7) && p[4]!=3)))return 0;
 u32 total=0;for(u32 i=0;i<p[5];i++){const u8 *step=p+8+6*i;u32 cap=((u32)step[4]<<8)|step[5];if(step[0]>0x7f || step[1] || !cap || cap>8192)return 0;total+=cap;}
 if(total>24000 || (p[6]==5 && !operation_executing))return 0;
 sync_dump_active=p[6]==7;if(sync_dump_active)fm_sync_init(&meter_dump);
 checkpoint("local-plan-start",0);checkpoint(p[6]==2?"policy-passive-variable":"policy-exact-bootstrap-8-7",0);test_phase="ARMING RECEIVER - wait";feedback_color=0;last_draw=0;plan_active=1;plan_screen_drawn=0;last_capture_saved=0;plan_checkpoint_size=0;plan_trace_size=0;plan_trace_dropped=0;plan_stream_size=plan_consumed=0;
 stop_ir();head=queued=0;handshake_complete=0;plan_passive=p[6]==2;plan_identity_probe=(p[6]>=3 && p[6]<=5) || p[6]==7;plan_ack_only=p[6]==0 && p[5]==0;rx_wanted_size=p[6]==2?0:8;
 plan_started=osGetTime();plan_started_ticks=svcGetSystemTick();plan_deadline=plan_started+read32(p);
 plan_direct=!plan_passive;
 Result armed=0;if(plan_direct){emulator_session(1);armed=emulator_ir_session.result;checkpoint("plan-backend-direct-uart-temt",armed);}else armed=start_ir();
 checkpoint("plan-receiver-ready",armed);
 if(R_SUCCEEDED(armed)){test_phase="LISTENING - press meter Retry";feedback_color=1;last_draw=0;}
 memset(&local_session,0,sizeof local_session);local_session.tx=local_send;local_session.rx=local_receive;
 u32 length=12;memset(reply,0,12);reply[0]=1; /* stage 1 = connection failed */
 int connected=-1;FmHandshakeProbe probe={0};u8 probe_identity[9]={0};
 if(p[6]==2){
  test_phase="PASSIVE CAPTURE - use GamePad sync";last_draw=0;
  while(!quit && osGetTime()<plan_deadline){FmFrame observed;int got=local_receive(NULL,&observed,500);if(got==-2)break;}
  reply[0]=5; /* Capture ended; no transmit path is invoked. */
 }else if(R_FAILED(armed)){checkpoint("plan-receiver-arm-failed",armed);
 }else if(plan_identity_probe){checkpoint("identity-probe-ack-wait-100ms",0);connected=fm_connect_identity_probe(&local_session,100,probe_identity,&probe);}
 else connected=fm_connect_target(&local_session,p[4]);
 if(!connected){
  handshake_complete=1;checkpoint(plan_identity_probe && !probe.initial_ack_received?"handshake-identity-recovered":"handshake-F3-confirmed",0);
  test_phase="CONNECTED - automatic reads";feedback_color=2;cue_audio_set_active(false);last_draw=0;
  reply[0]=0;
  if(p[6]==7){
   plan_identity_probe=0;plan_ack_only=0;
   test_phase="READING REAL METER - keep aligned";last_draw=0;
   fm_sync_collect(&local_session,&meter_dump,!probe.initial_ack_received?probe_identity:NULL);
  }else if(p[6]==5){
   plan_identity_probe=0;plan_ack_only=1;size_t offset=8;int result=0;
   for(unsigned i=0;i<operation_blob[5];i++){
    unsigned cmd=operation_blob[offset],bank=fm_op_u16(operation_blob+offset+1),size=fm_op_u16(operation_blob+offset+3);offset+=5;
    checkpoint("buffered-operation-write",(Result)((cmd<<16)|bank));
    result=fm_write_raw(&local_session,(u8)cmd,(u16)bank,operation_blob+offset,size);offset+=size;
    if(result){checkpoint("buffered-operation-write-failed",result);break;}
   }
   reply[0]=result?11:10; /* ACKed writes are not proof of final on-device UI state. */
   if(!result){
    u8 verify[9];size_t got=0;unsigned command=operation_blob[4]==3?1:0,cap=command==1?6:9;
    plan_identity_probe=command==0;plan_ack_only=0;
    result=fm_read(&local_session,(u8)command,0,verify,cap,&got);
    const u8 *expected=NULL;offset=8;
    for(unsigned i=0;i<operation_blob[5];i++){unsigned cmd=operation_blob[offset],size=fm_op_u16(operation_blob+offset+3);if(cmd==(command==1?0x81:0x80))expected=operation_blob+offset+5;offset+=5+size;}
    if(result || got!=cap || !expected || memcmp(verify,expected,command==1?6:8))reply[0]=12;
    reply[length]=(u8)command;reply[length+1]=(u8)(reply[0]==12);reply[length+2]=reply[length+3]=0;write32(reply+length+4,(u32)got);memcpy(reply+length+8,verify,got);length+=8+(u32)got;reply[1]++;
   }
   fm_close(&local_session);
  }else if(p[6]==4){
   size_t got=probe.identity_bytes;int result=probe.identity_result;
   if(probe.initial_ack_received)result=fm_read(&local_session,0,0,probe_identity,9,&got);
   reply[length]=0;reply[length+1]=(u8)(result!=0);reply[length+2]=reply[length+3]=0;write32(reply+length+4,(u32)got);memcpy(reply+length+8,probe_identity,got);length+=8+(u32)got;reply[1]++;
   reply[0]=result?(got?9:2):8;fm_close(&local_session);
  }else if(p[6]==3){
   const u8 zero=0;
   checkpoint("factory-reset-request",0);
   int result=0;
   if(probe.initial_ack_received){u8 identity[9];size_t got=0;result=fm_read(&local_session,0,0,identity,9,&got);if(got!=9)result=-1;checkpoint("reset-identity-preflight",result);}
   if(!result)result=fm_write_raw(&local_session,0xf0,0,&zero,1);
   checkpoint("factory-reset-result",(Result)result);
   reply[0]=result?6:7; /* ACK does not prove post-session EEPROM erasure. */
   if(!result)fm_close(&local_session);
  }else if(p[6]==1 || p[6]==6){
   /* Narrow authorized probe: peer role, FF command, one F2 sensor byte.
    * Storage-related factory subcommands and arbitrary payloads are absent. */
   const u8 sensor=p[6]==6?0xf1:0xf2;
   int result=fm_write_raw(&local_session,0xff,0,&sensor,1);
   reply[0]=result?(p[6]==6?13:3):(p[6]==6?14:4); /* 4 means command acknowledged, not observed LCD state. */
  }
  for(u32 i=0;i<p[5];i++){
   const u8 *step=p+8+6*i;u16 arg=(u16)(((u16)step[2]<<8)|step[3]);u32 cap=((u32)step[4]<<8)|step[5];size_t got=0;
   int result=fm_read(&local_session,step[0],arg,reply+length+8,cap,&got);
   reply[length]=step[0];reply[length+1]=(u8)(result!=0);reply[length+2]=step[2];reply[length+3]=step[3];write32(reply+length+4,(u32)got);length+=8+(u32)got;reply[1]++;
   if(result){reply[0]=2;break;}
  }
  if(!p[6])fm_close(&local_session);
 }
 if(p[6]==7){
  reply[0]=meter_dump.complete?15:16;
  for(unsigned i=0;i<FM_SYNC_RECORDS;i++){
   FmSyncRecord *r=meter_dump.records+i;u8 *out=reply+length;
   out[0]=r->command;out[1]=(u8)(r->result!=0);out[2]=r->argument>>8;out[3]=r->argument;write32(out+4,r->size);
   memcpy(out+8,meter_dump.data+r->offset,r->size);length+=8+r->size;reply[1]++;
  }
 }
 if(connected && plan_identity_probe && probe.identity_probe_sent){
  size_t got=probe.identity_bytes;reply[length]=0;reply[length+1]=1;reply[length+2]=reply[length+3]=0;write32(reply+length+4,(u32)got);memcpy(reply+length+8,probe_identity,got);length+=8+(u32)got;reply[1]++;
  if(got)reply[0]=9; /* A CRC-valid identity response is not a finished exchange. */
 }
 if(plan_direct)emulator_session(0);else stop_ir();plan_direct=0;rx_wanted_size=0;
 if(sync_dump_active){unsigned id=0;int saved=fm_sync_archive(SYNC_DUMP_DIR,plan_started,&meter_dump,plan_trace,(u32)plan_trace_size,plan_trace_dropped,&id);
  if(!saved){last_dump_id=id;last_dump_complete=meter_dump.complete;}
  checkpoint("meter-sync-archive",saved);
 }
 /* The full trace is on SD. Embed complete records that fit the Wi-Fi reply. */
 size_t embedded=0;
 while(embedded+8<=plan_trace_size){size_t record=8+((size_t)plan_trace[embedded+6]<<8)+plan_trace[embedded+7];if(record>plan_trace_size-embedded || record>sizeof reply-length-embedded)break;embedded+=record;}
 reply[2]=(u8)(embedded>>8);reply[3]=(u8)embedded;write32(reply+4,(u32)(osGetTime()-plan_started));write32(reply+8,plan_trace_dropped+(u32)(plan_trace_size-embedded));
 memcpy(reply+length,plan_trace,embedded);length+=(u32)embedded;sync_dump_active=0;
 plan_active=0;test_phase="STOPPED - no retries needed";feedback_color=2;cue_audio_set_active(false);last_draw=0;
 if(checkpoint_file && plan_checkpoint_size){fwrite(plan_checkpoints,1,plan_checkpoint_size,checkpoint_file);fflush(checkpoint_file);}
 FILE *capture=fopen("sdmc:/3ds/fitmeterbridge/last-plan.bin","wb");
 if(capture){size_t wrote=fwrite(reply,1,length,capture);int closed=fclose(capture);last_capture_saved=(wrote==length && !closed);}
 checkpoint("capture-saved",last_capture_saved?0:(Result)-1);
 checkpoint("local-plan-end",(Result)reply[0]);return length;
}
static int handle(int fd,u8 op,u32 id,const u8 *p,u32 n){
 Result r=0;u32 length=0;int relaunch=0;last_op=op;
 if(music_mode && (op==2 || op==4 || op==8 || op==15 || op==48)){write32(reply,(u32)-1);return send_message(fd,op,1,id,reply,4);}
 if(recorder_active() && op!=1 && op!=14 && op!=18 && op!=19 && op!=49 && op!=50){write32(reply,(u32)-1);return send_message(fd,op,1,id,reply,4);}
 if(emulation_mode && op!=1 && op!=14 && op!=18 && op!=19 && op!=49 && op!=50 && op!=32 && op!=33 && op!=35 && op!=36 && op!=37 && op!=38 && op!=39 && op!=40 && op!=41 && op!=45){write32(reply,(u32)-1);return send_message(fd,op,1,id,reply,4);}
 switch(op){
 case 48:{if(n!=4){r=-1;break;}u8 plan[8]={0};write32(plan,read32(p));plan[4]=3;plan[6]=7;length=execute_plan(plan,8);if(!length)r=-1;break;}
 case 49:{if(n!=4){r=-1;break;}int size=fm_sync_list(SYNC_DUMP_DIR,read32(p),(char *)reply,sizeof reply);if(size<0)r=-1;else length=size;break;}
 case 50:{if(n!=8){r=-1;break;}int size=fm_sync_read_file(SYNC_DUMP_DIR,read32(p),read32(p+4),reply,4096);if(size<0)r=-1;else length=size;break;}

 case 45:fm_system_steps_json((char *)reply,sizeof reply);length=strlen((char *)reply);break;
 case 42:{
  if(emu_runtime_active() || n!=4 || read32(p)>65536){r=-1;break;}
  FILE *f=fopen(emu_runtime_eeprom_path(),"rb");if(!f){r=-1;break;}
  if(fseek(f,read32(p),SEEK_SET)){fclose(f);r=-1;break;}length=fread(reply,1,4096,f);if(ferror(f))r=-1;fclose(f);break;}
 case 43:{u32 size,crc;if(emu_runtime_active() || asset_fingerprint(emu_runtime_eeprom_path(),&size,&crc)){r=-1;break;}write32(reply,size);write32(reply+4,crc);length=8;break;}
 case 40:{if(n!=4){r=-1;break;}int size=emu_runtime_log_read(read32(p),reply,4096);if(size<0)r=-1;else length=(u32)size;break;}
 case 41:{u32 size;if(emu_runtime_log_size(&size))r=-1;else{write32(reply,size);length=4;}break;}
 case 39:
  if(n!=1 || p[0]>=5){r=-1;break;}emu_runtime_set_speed(p[0]);emulator_status_draw=0;last_draw=0;break;
 case 38:{int size=emu_runtime_lcd(reply,sizeof reply);if(size<0)r=-1;else length=(u32)size;break;}
 case 36:{
  DIR *dir=opendir("sdmc:/luma/dumps/arm11");if(!dir){r=-1;break;}
  struct dirent *entry;length=0;
  while((entry=readdir(dir)) && length+128<8192){size_t size=strlen(entry->d_name);if(size>63 || size<4 || strcmp(entry->d_name+size-4,".dmp"))continue;
   char path[160];snprintf(path,sizeof path,"sdmc:/luma/dumps/arm11/%s",entry->d_name);struct stat st;if(stat(path,&st) || !S_ISREG(st.st_mode))continue;
   length+=(u32)snprintf((char *)reply+length,sizeof reply-length,"%s %lu\n",entry->d_name,(unsigned long)st.st_size);
  }closedir(dir);break;}
 case 37:{
  if(n<9 || n>67 || read32(p)>2097152){r=-1;break;}char name[64],path[160];memcpy(name,p+4,n-4);name[n-4]=0;
  int valid=1;for(u32 i=0;i<n-4;i++)if(!((name[i]>='a' && name[i]<='z') || (name[i]>='A' && name[i]<='Z') || (name[i]>='0' && name[i]<='9') || name[i]=='_' || name[i]=='-' || name[i]=='.'))valid=0;
  if(!valid || strstr(name,"..") || strcmp(name+n-8,".dmp")){r=-1;break;}
  snprintf(path,sizeof path,"sdmc:/luma/dumps/arm11/%s",name);FILE *f=fopen(path,"rb");if(!f){r=-1;break;}
  if(fseek(f,read32(p),SEEK_SET)){fclose(f);r=-1;break;}length=fread(reply,1,4096,f);if(ferror(f))r=-1;fclose(f);break;}
 case 35:
  if(n!=1 || p[0]>1 || plan_active || update_file || operation_upload_file || firmware_upload){r=-1;break;}
  if((int)p[0]!=emulation_mode)toggle_emulator();
  if((int)p[0]!=emulation_mode)r=-1;
  break;
 case 47:
  if((n!=5 && n!=13) || p[0]>1 || emu_runtime_active() || plan_active || firmware_upload){r=-1;break;}
  r=emu_runtime_set_game_profile(p[0],read32(p+1),n==13?read32(p+5):101325,n==13?(s32)read32(p+9):150);checkpoint("data-source-selection",p[0]);break;
 case 46:
  if(n!=8 || read32(p)!=65536 || emu_runtime_active() || plan_active || firmware_upload || update_file || operation_upload_file){r=-1;break;}
  firmware_target=EMU_GAME_EEPROM_PATH;firmware_expected_crc=read32(p+4);firmware_upload=fopen("sdmc:/3ds/fitmeterbridge/asset.part","wb");firmware_received=0;firmware_crc=0xffffffff;if(!firmware_upload)r=-1;break;
 case 29:
  if(n!=8 || read32(p)!=65536 || read32(p+4)!=EMU_ROM_CRC32){r=-1;break;}
  if(firmware_upload)fclose(firmware_upload);
  firmware_target=EMU_ROM_PATH;firmware_expected_crc=EMU_ROM_CRC32;firmware_upload=fopen("sdmc:/3ds/fitmeterbridge/asset.part","wb");firmware_received=0;firmware_crc=0xffffffff;if(!firmware_upload)r=-1;break;
 case 34:{
  if(n!=8 || read32(p)!=65536){r=-1;break;}
  FILE *existing=fopen(EMU_EEPROM_PATH,"rb");if(existing){fclose(existing);r=-1;break;}
  if(firmware_upload)fclose(firmware_upload);
  firmware_target=EMU_EEPROM_PATH;firmware_expected_crc=read32(p+4);firmware_upload=fopen("sdmc:/3ds/fitmeterbridge/asset.part","wb");firmware_received=0;firmware_crc=0xffffffff;if(!firmware_upload)r=-1;break;}
 case 30:
  if(!firmware_upload || !n || n>4096 || n>65536-firmware_received){r=-1;break;}
  if(fwrite(p,1,n,firmware_upload)!=n){r=-1;break;}firmware_received+=n;firmware_crc=crc32_update(firmware_crc,p,n);break;
 case 31:{
  if(!firmware_upload){r=-1;break;}int failed=fclose(firmware_upload);firmware_upload=NULL;
  if(failed || firmware_received!=65536 || (firmware_crc^0xffffffff)!=firmware_expected_crc){r=-1;break;}
  u32 size,crc;if(asset_fingerprint("sdmc:/3ds/fitmeterbridge/asset.part",&size,&crc) || size!=65536 || crc!=firmware_expected_crc){r=-1;break;}
  /* FAT cannot rename over an existing save. Verify, back up, install and
   * roll back on error instead of failing every send after the first. */
  r=(Result)fm_asset_install("sdmc:/3ds/fitmeterbridge/asset.part",firmware_target,firmware_expected_crc);
  checkpoint("asset-commit-result",r);if(r)checkpoint("asset-commit-errno",errno);
  break;}
 case 32:{int size=emu_runtime_log(reply,8192);if(size<0)r=-1;else length=(u32)size;break;}
 case 44:{
  if(n || emulation_mode || rx_active || plan_active || recorder_active()){r=-1;break;}
  emulator_session(1);Result begin=emulator_ir_session.result;
  Result arm=begin,stop=begin;
  if(!begin){arm=fm_uart_receive(fm_uart_3ds_state());stop=0;}
  emulator_session(0);Result end=emulator_ir_session.result;
  length=snprintf((char *)reply,sizeof reply,"{\"transmitted\":false,\"begin\":%lu,\"receive_start\":%lu,\"receive_stop\":%lu,\"restore\":%lu}",(unsigned long)(u32)begin,(unsigned long)(u32)arm,(unsigned long)(u32)stop,(unsigned long)(u32)end);
  r=R_FAILED(begin)?begin:R_FAILED(arm)?arm:R_FAILED(stop)?stop:end;break;
 }
 case 33:emu_runtime_status((char *)reply,sizeof reply);length=strlen((char *)reply);break;
 case 1:{ /* status, no hardware write */
  char song[256],escaped[512];cue_audio_get_title(song,sizeof song);json_escape_title(song,escaped,sizeof escaped);
  length=(u32)snprintf((char *)reply,sizeof reply,"{\"version\":1,\"app_version\":\"" FM_APP_VERSION "\",\"emulator_ir_backend\":\"direct-uart-temt\",\"uart_active\":%s,\"uart_result\":%ld,\"uart_rx_bytes\":%lu,\"uart_tx_bytes\":%lu,\"uart_line_errors\":%lu,\"uart_overruns\":%lu,\"new3ds\":%s,\"cpu_speedup_enabled\":%s,\"cpu_speedup_result\":%lu,\"music_mode\":%s,\"ir_initialized\":%s,\"rx_active\":%s,\"baud\":%u,\"result\":%lu,\"queued\":%lu,\"dropped\":%lu,\"rx_total\":%lu,\"rx_last_wait_result\":%lu,\"rx_wait_timeouts\":%lu,\"rx_wait_failures\":%lu,\"rx_empty_completions\":%lu,\"tx_last_wait_result\":%lu,\"tx_wait_timeouts\":%lu,\"rx_exact_completions\":%lu,\"rx_reconfigurations\":%lu,\"rx_count_polls\":%lu,\"rx_live_collections\":%lu,\"tx_total\":%lu,\"audio_state\":%d,\"audio_result\":%lu,\"song_title\":\"%s\",\"lcd_initialized\":%s,\"screens_off\":%s,\"screen_result\":%lu,\"last_capture_saved\":%s,\"power_initialized\":%s,\"power_result\":%lu,\"shutdown_timer_active\":%s,\"shutdown_seconds\":%u}",fm_uart_3ds_state()->active?"true":"false",(long)fm_uart_3ds_state()->result,(unsigned long)fm_uart_3ds_state()->rx_bytes,(unsigned long)fm_uart_3ds_state()->tx_bytes,(unsigned long)fm_uart_3ds_state()->line_errors,(unsigned long)fm_uart_3ds_state()->overruns,cpu_new_model?"true":"false",(cpu_new_model && R_SUCCEEDED(cpu_speedup_result))?"true":"false",(unsigned long)(u32)cpu_speedup_result,music_mode?"true":"false",ir_initialized?"true":"false",rx_active?"true":"false",baud,(unsigned long)(u32)ir_result,(unsigned long)queued,(unsigned long)dropped,(unsigned long)rx_total,(unsigned long)(u32)rx_last_wait_result,(unsigned long)rx_wait_timeouts,(unsigned long)rx_wait_failures,(unsigned long)rx_empty_completions,(unsigned long)(u32)tx_last_wait_result,(unsigned long)tx_wait_timeouts,(unsigned long)rx_exact_completions,(unsigned long)rx_reconfigurations,(unsigned long)rx_count_polls,(unsigned long)rx_live_collections,(unsigned long)tx_total,cue_audio_state(),(unsigned long)(u32)audio_result,escaped,lcd_initialized?"true":"false",screens_off?"true":"false",(unsigned long)(u32)screen_result,last_capture_saved?"true":"false",power_initialized?"true":"false",(unsigned long)(u32)power_result,shutdown_deadline?"true":"false",shutdown_seconds());break;}
 case 2: /* send verbatim, preserve already captured RX */
  if(!n || n>2048){r=-1;break;}r=transmit(p,n);break;
 case 3: /* receive: timeout_ms, max_bytes, idle_ms */
  if(n!=12 || read32(p)>20000 || !read32(p+4) || read32(p+4)>QUEUE_SIZE || read32(p+8)>1000){r=-1;break;}
  if(!ir_initialized){r=ir_result;break;}r=start_ir();if(R_SUCCEEDED(r))length=read_bytes(read32(p),read32(p+4),read32(p+8));break;
 case 4: /* send+receive: timeout_ms, max_bytes, idle_ms, raw TX */
  if(n<=12 || n>2060 || read32(p)>20000 || !read32(p+4) || read32(p+4)>QUEUE_SIZE || read32(p+8)>1000){r=-1;break;}
  r=transmit(p+12,n-12);if(R_SUCCEEDED(r))length=read_bytes(read32(p),read32(p+4),read32(p+8));break;
 case 5: /* bitrate change */
  if(n!=1 || !ir_initialized){r=-1;break;}stop_ir();r=IRU_SetBitRate(p[0]);if(R_SUCCEEDED(r))baud=p[0];if(R_SUCCEEDED(r))r=start_ir();break;
 case 6: /* clear queue explicitly */
  poll_ir();head=queued=0;break;
 case 7:stop_ir();break;
 case 8:r=start_ir();break;
 case 9:{ /* Read-only raw IR status diagnostics. */
  if(!ir_initialized){r=ir_result;break;}
  u32 count_words[4]={0},error_words[3]={0};u32 *c=getThreadCommandBuffer();
  c[0]=IPC_MakeHeader(7,0,0);r=svcSendSyncRequest(iruGetServHandle());
  if(R_SUCCEEDED(r))memcpy(count_words,c,sizeof count_words);
  c=getThreadCommandBuffer();c[0]=IPC_MakeHeader(0x10,0,0);Result e=svcSendSyncRequest(iruGetServHandle());
  if(R_SUCCEEDED(e))memcpy(error_words,c,sizeof error_words);
  length=(u32)snprintf((char *)reply,sizeof reply,"{\"count_words\":[%lu,%lu,%lu,%lu],\"error_words\":[%lu,%lu,%lu],\"error_ipc_result\":%lu}",(unsigned long)count_words[0],(unsigned long)count_words[1],(unsigned long)count_words[2],(unsigned long)count_words[3],(unsigned long)error_words[0],(unsigned long)error_words[1],(unsigned long)error_words[2],(unsigned long)(u32)e);break;}
 case 11: /* Begin a bounded app update: size, CRC32. */
  music_mode=0;feedback_color=0;test_phase="UPDATING - no retries needed";last_draw=0;
  cue_audio_set_active(false);
  if(n!=8 || read32(p)<32 || read32(p)>2097152){r=-1;break;}
  if(update_file)fclose(update_file);
  update_file=fopen("sdmc:/3ds/fitmeterbridge/update.part","wb");
  if(!update_file){r=-1;break;}update_size=read32(p);update_expected_crc=read32(p+4);update_received=0;update_crc=0xffffffff;checkpoint("update-begin",0);break;
 case 12:
  if(!update_file || n>4096 || n>update_size-update_received){r=-1;break;}
  if(fwrite(p,1,n,update_file)!=n){r=-1;break;}
  update_crc=crc32_update(update_crc,p,n);update_received+=n;break;
 case 13:{
  if(!update_file){r=-1;break;}int closed=fclose(update_file);update_file=NULL;
  if(closed || update_received!=update_size || (update_crc^0xffffffff)!=update_expected_crc){r=-1;break;}
  FILE *f=fopen("sdmc:/3ds/fitmeterbridge/update.part","rb");u8 magic[4]={0};if(f){fread(magic,1,4,f);fclose(f);}
  if(memcmp(magic,"3DSX",4)){r=-1;break;}
  char target_path[128];snprintf(target_path,sizeof target_path,"sdmc:%s",update_target);
  remove(target_path); /* Target is the inactive one of two update slots. */
  if(rename("sdmc:/3ds/fitmeterbridge/update.part",target_path)){r=-1;break;}
  r=(Result)app_install(target_path,CANONICAL_APP,update_size,update_expected_crc);
  checkpoint("canonical-image-installed",r);if(R_FAILED(r))break;
  r=prepare_relaunch(update_target);checkpoint("update-ready",r);if(R_SUCCEEDED(r))relaunch=1;break;}
 case 28:
  if(operation_upload_file){fclose(operation_upload_file);operation_upload_file=NULL;}operation_ready=0;break;
 case 24:{
  if(n!=8 || read32(p)<8 || read32(p)>FM_OPERATION_MAX){r=-1;break;}
  if(operation_upload_file)fclose(operation_upload_file);
  operation_upload_file=fopen("sdmc:/3ds/fitmeterbridge/operation.part","wb");if(!operation_upload_file){r=-1;break;}
  operation_ready=0;operation_size=read32(p);operation_crc=read32(p+4);operation_received=0;operation_running_crc=0xffffffff;break;}
 case 25:
  if(!operation_upload_file || !n || n>4096 || n>operation_size-operation_received){r=-1;break;}
  if(fwrite(p,1,n,operation_upload_file)!=n){r=-1;break;}operation_running_crc=crc32_update(operation_running_crc,p,n);operation_received+=n;break;
 case 26:{
  if(!operation_upload_file){r=-1;break;}int failed=fclose(operation_upload_file);operation_upload_file=NULL;
  if(failed || operation_received!=operation_size || (operation_running_crc^0xffffffff)!=operation_crc){r=-1;break;}
  FILE *f=fopen("sdmc:/3ds/fitmeterbridge/operation.part","rb");if(!f){r=-1;break;}size_t size=fread(operation_blob,1,sizeof operation_blob,f);int extra=fgetc(f);fclose(f);
  if(size!=operation_size || extra!=EOF || (crc32_update(0xffffffff,operation_blob,(u32)size)^0xffffffff)!=operation_crc || !fm_operation_validate(operation_blob,size)){r=-1;break;}operation_ready=1;break;}
 case 27:{
  if(n!=8 || !operation_ready || read32(p)<1000 || read32(p)>90000 || read32(p+4)!=operation_crc){r=-1;break;}
  u8 plan[8]={0,0,0,0,3,0,5,0};write32(plan,read32(p));operation_executing=1;length=execute_plan(plan,8);operation_executing=0;operation_ready=0;if(!length)r=-1;break;}
 case 21:{ /* Install the running, SD-resident image as the launcher image. */
  if(n!=8){r=-1;break;}r=(Result)app_install(running_path,CANONICAL_APP,read32(p),read32(p+4));break;}
 case 22:{
  u32 size,crc;if(app_fingerprint(CANONICAL_APP,&size,&crc)){r=-1;break;}write32(reply,size);write32(reply+4,crc);length=8;break;}
 case 23:{ /* Explicitly clear old bridge diagnostics after capture collection. */
  if(n){r=-1;break;}
  if(checkpoint_file){fclose(checkpoint_file);checkpoint_file=NULL;}
  checkpoint_file=fopen("sdmc:/3ds/fitmeterbridge/bridge.log","w");if(!checkpoint_file){r=-1;break;}
  FILE *old=fopen("sdmc:/3ds/fitmeterbridge/last-plan.bin","rb");if(old){fclose(old);if(remove("sdmc:/3ds/fitmeterbridge/last-plan.bin")){r=-1;break;}}last_capture_saved=0;break;}
 case 20:{ /* Explicit deletion of one previously downloaded passive capture. */
  if(n!=12 || !read32(p) || read32(p)>999999 || read32(p+4)>2*1024*1024){r=-1;break;}
  char path[300];if(recorder_path(CAPTURE_DIR,read32(p),path,sizeof path)){r=-1;break;}
  FILE *f=fopen(path,"rb");if(!f){r=-1;break;}
  u8 block[1024];u32 total=0,crc=0xffffffff;size_t got;
  while((got=fread(block,1,sizeof block,f))){total+=(u32)got;crc=crc32_update(crc,block,(u32)got);if(total>2*1024*1024)break;}
  int failed=ferror(f);fclose(f);
  if(failed || total!=read32(p+4) || (crc^0xffffffff)!=read32(p+8)){r=-1;break;}
  if(remove(path))r=-1;else checkpoint("downloaded-recording-deleted",(Result)read32(p));break;}
 case 18:{
  if(n!=4){r=-1;break;}int size=recorder_list(CAPTURE_DIR,read32(p),(char *)reply,sizeof reply);if(size<0)r=-1;else length=(u32)size;break;}
 case 19:{
  if(n!=8){r=-1;break;}int size=recorder_read(CAPTURE_DIR,read32(p),read32(p+4),reply,4096);if(size<0)r=-1;else length=(u32)size;break;}
 case 17:{ /* Last complete packet capture, retrieved wirelessly. */
  FILE *capture=fopen("sdmc:/3ds/fitmeterbridge/last-plan.bin","rb");
  if(!capture){r=(Result)-1;break;}
  length=(u32)fread(reply,1,sizeof reply,capture);int extra=fgetc(capture);fclose(capture);
  if(length<12 || extra!=EOF){r=(Result)-1;length=0;}break;}
 case 14:{
  if(checkpoint_file)fflush(checkpoint_file);
  FILE *f=fopen("sdmc:/3ds/fitmeterbridge/bridge.log","rb");
  if(!f){r=-1;break;}if(fseek(f,0,SEEK_END)){fclose(f);r=-1;break;}
  long size=ftell(f);if(size<0){fclose(f);r=-1;break;}
  fseek(f,size>8192?size-8192:0,SEEK_SET);length=fread(reply,1,8192,f);fclose(f);break;}
 case 16: /* Continuous music; independent of test windows. */
  if(n!=1 || p[0]>1){r=-1;break;}
  stop_ir();music_mode=p[0];feedback_color=0;
  test_phase=music_mode?"MUSIC ONLY - IR testing stopped":"IDLE - no retries needed";
  cue_audio_set_active(music_mode);last_draw=0;break;
 case 15:
  if(!ir_initialized || tx_blocked){r=-1;break;}
  length=execute_plan(p,n);if(!length)r=-1;break;
 default:r=-1;break;
 }
 if(R_FAILED(r)){write32(reply,(u32)r);length=4;}
 int sent=send_message(fd,op,R_FAILED(r),id,reply,length);
 if(relaunch && !sent){checkpoint("update-relaunch",0);quit=1;}
 return sent;
}
/* SOC's blocking connect is retained on a worker. The UI keeps pumping even
 * when the computer is absent; nonblocking connect has failed on this console. */
static struct {int fd,rc,error;struct sockaddr_in addr;} connector;
static void connect_worker(void *unused){
 (void)unused;connector.rc=connect(connector.fd,(struct sockaddr *)&connector.addr,sizeof connector.addr);connector.error=errno;
}
static int connect_computer(void){
 net_stage="socket";int fd=socket(AF_INET,SOCK_STREAM,IPPROTO_TCP);if(fd<0){net_error=errno;return -1;}
 memset(&connector,0,sizeof connector);connector.fd=fd;connector.addr.sin_family=AF_INET;connector.addr.sin_port=htons(HOST_PORT);connector.addr.sin_addr.s_addr=inet_addr(host);
 net_stage="connect";last_draw=0;
 Thread worker=threadCreate(connect_worker,NULL,16384,0x30,-2,false);
 if(!worker){close(fd);net_error=ENOMEM;return -1;}
 while(threadJoin(worker,0)!=0){
  if(pump()){close(fd);if(threadJoin(worker,250000000LL)==0)threadFree(worker);return -1;}
  svcSleepThread(1000000LL);
 }
 threadFree(worker);
 if(connector.rc<0){net_error=connector.error;close(fd);return -1;}
 int flags=fcntl(fd,F_GETFL,0);
 if(flags<0 || fcntl(fd,F_SETFL,flags|O_NONBLOCK)<0){net_error=errno;close(fd);return -1;}
 net_error=0;net_stage="greeting";return fd;
}
static aptHookCookie lifecycle_cookie;
static int lifecycle_suspended,lifecycle_resume_emulator,lifecycle_audio;
static void lifecycle_hook(APT_HookType hook,void *unused){
 (void)unused;
 if(hook==APTHOOK_ONSUSPEND){
  if(lifecycle_suspended)return;
  lifecycle_suspended=1;lifecycle_resume_emulator=emulation_mode && emu_runtime_active();
  checkpoint("apt-suspend-begin",0);
  /* Finish the native worker and its EEPROM save before releasing services. */
  emu_runtime_stop();finish_recording();emulator_session(0);stop_ir();
  cue_audio_exit();emu_runtime_exit();
  checkpoint("apt-suspend-saved-and-audio-released",0);
  if(checkpoint_file)fflush(checkpoint_file);
 }else if(hook==APTHOOK_ONRESTORE && lifecycle_suspended){
  checkpoint("apt-restore-begin",0);
  if(lifecycle_audio){audio_result=cue_audio_init(host);checkpoint("apt-restore-audio",audio_result);}
  if(lifecycle_resume_emulator){int r=emu_runtime_start(emulator_send,emulator_receive,emulator_session);checkpoint("apt-restore-emulator",r);if(r)emulation_mode=0;}
  lifecycle_resume_emulator=0;lifecycle_suspended=0;
  last_draw=emulator_status_draw=0;emulator_draw_generation=~0u;
  checkpoint("apt-restore-done",0);
 }
}
int main(int argc,char **argv){
 osSetSpeedupEnable(true);
 if(argc>0 && argv && argv[0]){if(!strncmp(argv[0],"sdmc:",5))snprintf(running_path,sizeof running_path,"%s",argv[0]);else if(argv[0][0]=='/')snprintf(running_path,sizeof running_path,"sdmc:%s",argv[0]);}
 gfxInitDefault();consoleInit(GFX_TOP,&top_console);consoleInit(GFX_BOTTOM,&bottom_console);gfxSetDoubleBuffering(GFX_TOP,true);gfxSetDoubleBuffering(GFX_BOTTOM,true);consoleSelect(&top_console);screen_result=gspLcdInit();lcd_initialized=R_SUCCEEDED(screen_result);mkdir("sdmc:/3ds/fitmeterbridge",0777);mkdir(CAPTURE_DIR,0777);mkdir(SYNC_DUMP_DIR,0777);
 checkpoint_file=fopen("sdmc:/3ds/fitmeterbridge/bridge.log","a");checkpoint("boot-v" FM_APP_VERSION "",0);
 fm_system_steps_init();
 power_result=ptmSysmInit();power_initialized=R_SUCCEEDED(power_result);checkpoint("power-service-init",power_result);
 if(power_initialized && R_SUCCEEDED(PTMSYSM_CheckNew3DS(&cpu_new_model)) && cpu_new_model)cpu_speedup_result=PTMSYSM_ConfigureNew3DSCPU(3);
 checkpoint("new3ds-fast-cpu-and-l2",cpu_speedup_result);
 update_target=(argc>0 && argv && argv[0] && strstr(argv[0],"update-a.3dsx"))?"/3ds/fitmeterbridge/update-b.3dsx":"/3ds/fitmeterbridge/update-a.3dsx";
 FILE *f=fopen("sdmc:/3ds/fitmeterbridge/host.txt","r");if(f){char line[64];if(fgets(line,sizeof line,f)){line[strcspn(line,"\r\n ")]=0;struct in_addr ip;if(inet_pton(AF_INET,line,&ip)==1)snprintf(host,sizeof host,"%s",line);}fclose(f);}
 shared=memalign(0x1000,RING_SIZE);soc_buffer=memalign(0x1000,0x100000);tx_buffer=memalign(0x1000,4096);
 ir_result=shared?iruInit(shared,RING_SIZE):(Result)-1;ir_initialized=R_SUCCEEDED(ir_result);
 if(ir_initialized){ir_result=IRU_SetBitRate(baud);if(R_SUCCEEDED(ir_result))ir_result=IRU_GetRecvFinishedEvent(&receive_event);if(R_SUCCEEDED(ir_result))ir_result=IRU_GetSendFinishedEvent(&send_event);}
 Result network=soc_buffer?socInit(soc_buffer,0x100000):(Result)-1;
 if(R_SUCCEEDED(network)){audio_result=cue_audio_init(host);checkpoint("audio-init",audio_result);lifecycle_audio=1;}
 aptHook(&lifecycle_cookie,lifecycle_hook,NULL);
 if(R_FAILED(network)){printf("Wi-Fi socket initialization failed: %08lX\n",(unsigned long)network);while(!quit){pump();svcSleepThread(20000000LL);}}
 while(!quit){if(recorder_active()){pump();svcSleepThread(1000000LL);continue;}int fd=connect_computer();if(fd<0){u64 end=osGetTime()+2000;while(!quit && osGetTime()<end){pump();svcSleepThread(10000000LL);}continue;}
  link_up=1;last_draw=0;const char hello[]="FitMeterIRBridge/1";
  if(!send_message(fd,0,0,0,(const u8 *)hello,sizeof hello-1))while(!quit){net_stage="commands";u8 h[16];if(receive_exact(fd,h,16))break;
   if(memcmp(h,"FMB1",4)||h[5]||h[6]||h[7])break;
   u32 n=read32(h+12);if(n>REQUEST_MAX)break;
   if(receive_exact(fd,request,n)||handle(fd,h[4],read32(h+8),request,n))break;
  }
  close(fd);link_up=0;last_draw=0;
 }
 aptUnhook(&lifecycle_cookie);
 emu_runtime_stop();finish_recording();checkpoint("exit-begin",0);stop_ir();cue_audio_exit();emu_runtime_exit();if(receive_event)svcCloseHandle(receive_event);if(send_event)svcCloseHandle(send_event);if(ir_initialized)iruExit();if(R_SUCCEEDED(network))socExit();
 if(update_file)fclose(update_file);
 if(firmware_upload)fclose(firmware_upload);
 if(operation_upload_file)fclose(operation_upload_file);
 if(checkpoint_file){checkpoint("exit-done",0);fclose(checkpoint_file);}
 /* Process exit reclaims memory whose permissions libctru changed. */
 if(lcd_initialized){if(screens_off)GSPLCD_PowerOnBacklight(GSPLCD_SCREEN_BOTH);gspLcdExit();}
 fm_system_steps_exit();
 if(power_initialized)ptmSysmExit();
 gfxExit();return 0;
}
