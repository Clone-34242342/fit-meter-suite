/* GPL-3.0-or-later adapter for the existing GNU RL78/original-firmware lab. */
#include <3ds.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <stdarg.h>
#include <time.h>
#include <errno.h>
#include "rl78/vendor/mem.h"
#include "emu_runtime.h"
#include "emu_pacing.h"
#include "system_steps.h"
#include "ir_retry.h"
#include "step_import.h"
static Thread thread;
static volatile int active,finished;
static unsigned game_profile,last_engine_game_profile,source_preference_loaded;static uint32_t game_seed_pa=101325;static int game_seed_temp=150;
static void load_source_preference(void);
const char *emu_runtime_eeprom_path(void){load_source_preference();return game_profile?EMU_GAME_EEPROM_PATH:EMU_EEPROM_PATH;}
int emu_runtime_game_profile(void){load_source_preference();return game_profile!=0;}
static void load_source_preference(void){
 if(source_preference_loaded)return;
 source_preference_loaded=1;FILE *f=fopen("sdmc:/3ds/fitmeterbridge/source.txt","rb");
 if(f){int c=fgetc(f);if(c=='0' || c=='1')game_profile=(unsigned)(c-'0');fclose(f);}
}
int emu_runtime_set_game_profile(unsigned enabled,uint32_t steps,uint32_t pa,int temp){
 if(active || enabled>1 || steps>99999999 || pa<30000 || pa>110000 || temp < -400 || temp>850)return -1;
 FILE *f=fopen("sdmc:/3ds/fitmeterbridge/source.txt","wb");if(!f)return -1;
 int failed=fprintf(f,"%u\n",enabled)<0;if(fclose(f))failed=1;if(failed)return -1;
 game_profile=enabled;source_preference_loaded=1;game_seed_pa=pa;game_seed_temp=temp;return 0;
}
static volatile unsigned buttons,cpu_pc,tx_packets,rx_packets;
static volatile uint64_t virtual_ms,instructions;
static uint64_t last_flush;
static FmEmuPacer pacer;
static volatile unsigned requested_speed=3;
static volatile int ir_realtime;
static uint64_t rate_ticks,rate_ms,speed_log_ticks;static double actual_speed;
#define IR_LOG_CAP (512*1024)
static char ir_log[IR_LOG_CAP];static size_t ir_log_used;static unsigned ir_log_dropped;
static LightLock lock;
static int lock_ready;
static FmIrRetry ir_retry;
static FmStepImport step_import;
static char import_message[80]="Manual import only; no automatic step changes.";
static FILE *log_file;
static char line[8192];static size_t line_size;
static uint8_t lcd[2048];static unsigned page,column,start_line,pending;
static int lcd_enabled,lcd_inverse,lcd_entire;
static EmuTransmit send_ir;static EmuReceive receive_ir;static EmuSession session_ir;
static volatile unsigned tone_period,tone_duty,tone_clock_hz,lcd_bytes_seen,lcd_generation;
static int audio_ready;
static int16_t *pcm;static ndspWaveBuf wave[3];static double phase;
static void flush_ir_log_locked(void){
 if(log_file && ir_log_used)fwrite(ir_log,1,ir_log_used,log_file);
 if(log_file && ir_log_dropped)fprintf(log_file,"{\"event\":\"ir_log_overflow\",\"bytes\":%u}\n",ir_log_dropped);
 ir_log_used=0;ir_log_dropped=0;
}
static void log_line(const char *s){
 if(!log_file)return;
 if(strstr(s,"native_tau06_interrupt") || strstr(s,"native_interval_interrupt") || strstr(s,"native_button_sample") || strstr(s,"modeled_watchdog") || strstr(s,"modeled_timer_wait") || strstr(s,"virtual_eeprom_read") || strstr(s,"native_ir_deadline_interrupt") || strstr(s,"native_task_state") || strstr(s,"debugger_paused") || strstr(s,"board_state") || strstr(s,"lcd_bus") || strstr(s,"native_animation_phase") || ((strstr(s,"firmware_button_event") || strstr(s,"firmware_ui_event")) && strstr(s,"\"value\":0")))return;
 char prefix[64];unsigned n=(unsigned)snprintf(prefix,sizeof prefix,"{\"wall_ms\":%llu,",(unsigned long long)osGetTime());
 size_t len=strlen(s);const char *body=s;if(*s=='{'){body++;len--;}
 LightLock_Lock(&lock);
 if(ir_realtime){
  if(ir_log_used+n+len+1<=IR_LOG_CAP){memcpy(ir_log+ir_log_used,prefix,n);ir_log_used+=n;memcpy(ir_log+ir_log_used,body,len);ir_log_used+=len;ir_log[ir_log_used++]='\n';}
  else ir_log_dropped+=(unsigned)(n+len+1);
 }else{
  flush_ir_log_locked();fwrite(prefix,1,n,log_file);fwrite(body,1,len,log_file);fputc('\n',log_file);
  uint64_t now=osGetTime();if(now-last_flush>1000){fflush(log_file);last_flush=now;}
 }
 LightLock_Unlock(&lock);
}
void emu_runtime_checkpoint(const char *stage,int32_t result){char event[224];snprintf(event,sizeof event,"{\"event\":\"iru_checkpoint\",\"stage\":\"%s\",\"result\":%lu}",stage,(unsigned long)(uint32_t)result);log_line(event);}
void emu_runtime_rx_chunk(unsigned generation,unsigned seen,unsigned count,unsigned queued,const uint8_t *prefix,unsigned n,uint64_t age_us){
 char hex[33],event[384];if(n>16)n=16;
 for(unsigned i=0;i<n;i++){snprintf(hex+2*i,3,"%02x",prefix[i]);}
 hex[2*n]=0;
 snprintf(event,sizeof event,"{\"event\":\"iru_rx_chunk\",\"generation\":%u,\"seen_before\":%u,\"driver_count\":%u,\"queue_before\":%u,\"arm_age_us\":%llu,\"prefix\":\"%s\"}",generation,seen,count,queued,(unsigned long long)age_us,hex);log_line(event);
}
static void log_speed_context(const char *kind){
 unsigned selected=requested_speed,effective=fm_effective_speed(selected,ir_realtime);
 char event[384];snprintf(event,sizeof event,"{\"event\":\"%s\",\"selected_speed\":%.6f,\"selected_speed_index\":%u,\"selected_label\":\"%s\",\"effective_speed\":%.6f,\"ir_realtime\":%s,\"actual_speed\":%.3f,\"virtual_ms\":%llu}",kind,(double)fm_speed_numerator[selected]/fm_speed_denominator[selected],selected,fm_speed_labels[selected],(double)fm_speed_numerator[effective]/fm_speed_denominator[effective],ir_realtime?"true":"false",actual_speed,(unsigned long long)virtual_ms);log_line(event);
}
int emu_runtime_ir_active(void){return ir_realtime;}
void emu_engine_ir_mode(int enabled,uint64_t ms){
 if(ir_realtime==enabled)return;
 fm_retry_clear(&ir_retry);
 if(!enabled && session_ir)session_ir(0);
 ir_realtime=enabled;
 if(enabled && session_ir)session_ir(1);
 fm_pacer_anchor(&pacer,fm_effective_speed(requested_speed,enabled),ms,svcGetSystemTick());rate_ticks=svcGetSystemTick();rate_ms=ms;
 log_speed_context("ir_speed_context");
 char event[180];snprintf(event,sizeof event,"{\"event\":\"ir_clock_mode\",\"realtime\":%s,\"virtual_ms\":%llu}",enabled?"true":"false",(unsigned long long)ms);log_line(event);
}
int emu_engine_printf(const char *format,...){
 char part[8192];va_list args;va_start(args,format);int n=vsnprintf(part,sizeof part,format,args);va_end(args);
 if(n<0)return n;
 for(size_t i=0;part[i];i++){if(part[i]=='\n'){line[line_size]=0;log_line(line);line_size=0;}else if(line_size+1<sizeof line)line[line_size++]=part[i];}
 return n;
}
int emu_engine_puts(const char *s){emu_engine_printf("%s\n",s);return 0;}
int emu_runtime_active(void){return active;}
int emu_engine_cancelled(void){return !active;}
void emu_runtime_input(unsigned state){buttons=state;}
unsigned emu_engine_buttons(void){return buttons;}
unsigned emu_runtime_speed(void){return requested_speed;}
const char *emu_runtime_speed_label(void){return fm_speed_labels[requested_speed];}
void emu_runtime_set_speed(unsigned index){if(index<FM_SPEED_COUNT && index!=requested_speed){requested_speed=index;log_speed_context("selected_speed_changed");}}
void emu_runtime_step_speed(int direction){unsigned index=requested_speed;emu_runtime_set_speed(direction<0?(index?index-1:FM_SPEED_COUNT-1):(index+1)%FM_SPEED_COUNT);}

int emu_engine_yield(uint64_t ms,unsigned pc,uint64_t steps){
 virtual_ms=ms;cpu_pc=pc;instructions=steps;
 while(active){
  unsigned selected=fm_effective_speed(requested_speed,ir_realtime);uint64_t now=svcGetSystemTick();
  if(selected!=pacer.speed){
   fm_pacer_anchor(&pacer,selected,ms,now);
   char event[192];snprintf(event,sizeof event,"{\"event\":\"emulator_speed_changed\",\"speed\":%.6f,\"label\":\"%s\",\"virtual_ms\":%llu}",(double)fm_speed_numerator[selected]/fm_speed_denominator[selected],fm_speed_labels[selected],(unsigned long long)ms);log_line(event);
  }
  if(now>=fm_pacer_due(&pacer,ms,SYSCLOCK_ARM11))break;
  svcSleepThread(1000000LL);
 }
 uint64_t now=svcGetSystemTick();if(now-rate_ticks>=SYSCLOCK_ARM11/2){actual_speed=(double)(ms-rate_ms)*SYSCLOCK_ARM11/((double)(now-rate_ticks)*1000.0);rate_ticks=now;rate_ms=ms;}
 if(now-speed_log_ticks>=2*SYSCLOCK_ARM11){speed_log_ticks=now;log_speed_context("measured_emulator_speed");}
 svcSleepThread(50000LL);
 return active;
}
void emu_engine_lcd(int data,const unsigned char *bytes,unsigned n){
 LightLock_Lock(&lock);
 int changed=0;unsigned old_start=start_line;int old_enabled=lcd_enabled,old_inverse=lcd_inverse,old_entire=lcd_entire;
 if(data)lcd_bytes_seen+=n;
 for(unsigned i=0;i<n;i++){
  unsigned b=bytes[i];
  if(data){if(page<8){if(lcd[page*256+column]!=b)changed=1;lcd[page*256+column]=b;}column=(column+1)&255;}
  else if(pending){if(pending==0x40)start_line=b&63;pending=0;}
  else if(b<16)column=(column&0xe0)|((b&15)<<1);
  else if(b<24)column=(column&0x1e)|((b&7)<<5);
  else if(b>=0xb0 && b<=0xbf)page=b&15;
  else if(b==0xae)lcd_enabled=0;else if(b==0xaf)lcd_enabled=1;
  else if(b==0xa4 || b==0xa5)lcd_entire=b==0xa5;
  else if(b==0xa6 || b==0xa7)lcd_inverse=b==0xa7;
  else if(b==0xe2){memset(lcd,0,sizeof lcd);page=column=start_line=pending=0;lcd_enabled=lcd_inverse=lcd_entire=0;}
  else if(b==0x40 || b==0x44 || b==0x48 || b==0x4c || b==0x60 || b==0x61 || b==0x62 || b==0x63 || b==0x81 || b==0x88 || b==0x89 || b==0x8a || b==0x8b || b==0x8c || b==0x8d || b==0x8e || b==0x8f || b==0xe8 || b==0xe9)pending=b;
 }
 if(changed || old_start!=start_line || old_enabled!=lcd_enabled || old_inverse!=lcd_inverse || old_entire!=lcd_entire)lcd_generation++;
 LightLock_Unlock(&lock);
}
unsigned emu_runtime_generation(void){return lcd_generation;}
void emu_engine_tone(unsigned period,unsigned duty,unsigned clock_hz){tone_clock_hz=clock_hz;tone_duty=duty;tone_period=period;}
void emu_engine_activity_applied(uint32_t day,unsigned minutes){fm_system_steps_activity_applied(day,minutes);}
int emu_engine_step_hours(uint32_t *day,uint16_t *hours,unsigned *minute){
 LightLock_Lock(&lock);int pending=fm_import_take_hours(&step_import,game_profile);LightLock_Unlock(&lock);
 if(!pending)return 0;
 const FmSystemSteps *s=fm_system_steps_state();
 if(!s->valid || s->result || s->day!=(uint32_t)(osGetTime()/FM_DAY_MS))return 0;
 *day=s->day;memcpy(hours,s->hours,48);*minute=(unsigned)((osGetTime()/60000)%1440);return 1;
}
int emu_engine_system_steps(uint32_t *day,uint32_t *count,int force){
 (void)force;
 LightLock_Lock(&lock);int pending=fm_import_take(&step_import,game_profile);LightLock_Unlock(&lock);
 if(!pending)return 0;
 static char previous[1024];char status[1024],event[1100];
 int ready=fm_system_steps_read(day,count,1);
 LightLock_Lock(&lock);step_import.hours=ready!=0;snprintf(import_message,sizeof import_message,ready?"Imported %lu system steps.":"Import failed; step count unchanged.",ready?(unsigned long)*count:0UL);LightLock_Unlock(&lock);
 fm_system_steps_json(status,sizeof status);
 if(strcmp(previous,status)){snprintf(previous,sizeof previous,"%s",status);snprintf(event,sizeof event,"{\"event\":\"system_steps_source\",\"status\":%s}",status);log_line(event);}
 if(ready)fm_system_steps_applied(*count);
 return ready;
}
void emu_engine_steps_applied(uint32_t day,uint32_t before,uint32_t after){
 fm_system_steps_applied(after);char event[256];snprintf(event,sizeof event,"{\"event\":\"system_steps_applied\",\"source\":\"3DS PTM hourly history\",\"day\":%lu,\"before\":%lu,\"steps\":%lu,\"absolute_total\":true}",(unsigned long)day,(unsigned long)before,(unsigned long)after);log_line(event);
}
int emu_runtime_request_step_import(void){
 if(!lock_ready)return 0;
 LightLock_Lock(&lock);int accepted=fm_import_request(&step_import,active,game_profile,ir_realtime);
 snprintf(import_message,sizeof import_message,"%s",accepted?"Import requested...":game_profile?"Mario steps protected; use Activity Log profile.":ir_realtime?"Wait until Wii U sync has finished.":"Start the emulator first.");LightLock_Unlock(&lock);
 log_line(accepted?"{\"event\":\"manual_step_import_requested\"}":"{\"event\":\"manual_step_import_rejected\"}");return accepted;
}
void emu_runtime_import_message(char *out,size_t n){
 if(lock_ready)LightLock_Lock(&lock);
 snprintf(out,n,"%s",import_message);
 if(lock_ready)LightLock_Unlock(&lock);
}
int emu_engine_transmit(const uint8_t *data,unsigned size){
 if(!active)return -1;
 int r=send_ir?send_ir(data,size):-1;tx_packets++;
 if(!r)fm_retry_sent(&ir_retry,data,size);else fm_retry_clear(&ir_retry);return r;
}
int emu_engine_receive(uint8_t *data,unsigned cap,unsigned timeout,unsigned *waited){
 if(!active)return -1;
 uint64_t begin=osGetTime();*waited=0;
 for(;;){
  unsigned elapsed=(unsigned)(osGetTime()-begin);
  if(elapsed>=timeout && timeout){*waited=elapsed;return 0;}
  unsigned part=0;int count=receive_ir?receive_ir(data,cap,timeout?timeout-elapsed:0,&part):-1;
  if(count>0)rx_packets++;
  if(count<=0 || !fm_retry_requested(&ir_retry,data,(unsigned)count)){
   if(count>0)fm_retry_clear(&ir_retry);
   *waited=(unsigned)(osGetTime()-begin);return count;
  }
  /* Consume retry at the transport boundary, before it overwrites the ROM's
   * shared RX/TX buffer or advances its storage iterator. Never repair bytes. */
  if(ir_retry.attempts>=FM_RETRY_LIMIT){
   log_line("{\"event\":\"ir_retry_limit\"}");*waited=(unsigned)(osGetTime()-begin);return 0;
  }
  ir_retry.attempts++;
  int r=send_ir?send_ir(ir_retry.packet,ir_retry.size):-1;tx_packets++;
  char event[2300];int pos=snprintf(event,sizeof event,"{\"event\":\"ir_cached_retransmit\",\"bytes\":%u,\"attempt\":%u,\"result\":%d,\"hex\":\"",ir_retry.size,ir_retry.attempts,r);
  for(unsigned i=0;i<ir_retry.size;i++)pos+=snprintf(event+pos,sizeof event-(size_t)pos,"%02x",ir_retry.packet[i]);
  snprintf(event+pos,sizeof event-(size_t)pos,"\"}");log_line(event);
  if(r || !active){*waited=(unsigned)(osGetTime()-begin);return active?0:-1;}
 }
}
static void worker(void *unused){
 last_engine_game_profile=game_profile;
 fm_import_clear(&step_import);fm_retry_clear(&ir_retry);
 (void)unused;
 char clock[40];time_t now=(time_t)((int64_t)(osGetTime()/1000)-2208988800LL);struct tm date=*gmtime(&now);strftime(clock,sizeof clock,"%Y-%m-%dT%H:%M:%S",&date);
 char *argv[]={"fitmeter-engine","--firmware",EMU_ROM_PATH,"--scenario","normal","--debugger","--board-ui","--eeprom-in",(char*)emu_runtime_eeprom_path(),"--eeprom-out",(char*)emu_runtime_eeprom_path(),"--clock",clock,"--max-steps","1000000000000",NULL};
 log_line("{\"event\":\"3ds_emulator_start\",\"firmware_unmodified\":true,\"sensors_synthetic\":true,\"ir_transport\":\"direct-uart-temt\"}");
 log_speed_context("emulator_start_speed");
 char pa[16],temp[16];snprintf(pa,sizeof pa,"%lu",(unsigned long)game_seed_pa);snprintf(temp,sizeof temp,"%d",game_seed_temp);
 char *game_argv[26];int argc=15;memcpy(game_argv,argv,15*sizeof(char*));
 if(game_profile){game_argv[argc++]="--pressure-pa";game_argv[argc++]=pa;game_argv[argc++]="--temperature-tenths-c";game_argv[argc++]=temp;}
 game_argv[argc]=NULL;
 log_line(game_profile?"{\"event\":\"data_source\",\"source\":\"Mario game save; PTM import disabled\"}":"{\"event\":\"data_source\",\"source\":\"3DS PTM; manual import only\"}");
 emu_engine_main(argc,game_argv);emu_engine_ir_mode(0,virtual_ms);tone_period=0;active=0;finished=1;log_line("{\"event\":\"3ds_emulator_stopped\"}");
}
static uint32_t crc32(uint32_t c,const uint8_t *p,unsigned n){while(n--){c^=*p++;for(int i=0;i<8;i++)c=(c>>1)^((c&1)?0xedb88320u:0);}return c;}
int emu_runtime_start(EmuTransmit tx,EmuReceive rx,EmuSession session){
 if(active)return 0;
 load_source_preference();
 if(thread){if(threadJoin(thread,0)!=0)return -1;threadFree(thread);thread=NULL;}
 FILE *rom=fopen(EMU_ROM_PATH,"rb");if(!rom)return -2;uint8_t block[4096];size_t n;unsigned size=0;uint32_t crc=0xffffffff;
 while((n=fread(block,1,sizeof block,rom))){size+=(unsigned)n;crc=crc32(crc,block,n);}int bad=ferror(rom);fclose(rom);
 if(bad || size!=65536 || (crc^0xffffffff)!=EMU_ROM_CRC32)return -3;
 FILE *f=fopen(emu_runtime_eeprom_path(),"rb");if(f){fseek(f,0,SEEK_END);long size=ftell(f);fclose(f);if(size!=65536)return -4;}
 else{f=fopen(emu_runtime_eeprom_path(),"wb");if(!f)return -4;memset(block,255,sizeof block);for(int i=0;i<16;i++)if(fwrite(block,1,sizeof block,f)!=sizeof block){fclose(f);return -4;}if(fclose(f))return -4;}
 if(!lock_ready){LightLock_Init(&lock);lock_ready=1;}
 if(log_file)fclose(log_file);
 log_file=fopen(EMU_LOG_PATH,"a");if(!log_file)return -5;
 /* The engine starts after board startup, where the physical LCD was enabled. */
 memset(lcd,0,sizeof lcd);page=column=start_line=pending=0;lcd_enabled=1;lcd_inverse=lcd_entire=0;buttons=cpu_pc=tx_packets=rx_packets=lcd_bytes_seen=0;lcd_generation++;virtual_ms=instructions=0;line_size=0;
 send_ir=tx;receive_ir=rx;session_ir=session;ir_realtime=0;rate_ms=0;rate_ticks=svcGetSystemTick();speed_log_ticks=rate_ticks;actual_speed=0;ir_log_used=ir_log_dropped=0;fm_pacer_anchor(&pacer,requested_speed,0,svcGetSystemTick());active=1;finished=0;
 if(!audio_ready && R_SUCCEEDED(ndspInit())){audio_ready=1;pcm=linearAlloc(3*1024*sizeof(int16_t));if(pcm){ndspChnReset(1);ndspChnSetInterp(1,NDSP_INTERP_NONE);ndspChnSetRate(1,32728);ndspChnSetFormat(1,NDSP_FORMAT_MONO_PCM16);memset(wave,0,sizeof wave);for(int i=0;i<3;i++){wave[i].data_vaddr=pcm+i*1024;wave[i].nsamples=1024;}}}
 thread=threadCreate(worker,NULL,262144,0x30,-2,false);if(!thread){active=0;return -6;}return 0;
}
void emu_runtime_stop(void){
 active=0;buttons=0;tone_period=0;
 if(thread && threadJoin(thread,UINT64_MAX)==0){threadFree(thread);thread=NULL;}
 fm_import_clear(&step_import);fm_retry_clear(&ir_retry);
 if(audio_ready)ndspChnWaveBufClear(1);
 if(log_file){LightLock_Lock(&lock);fflush(log_file);LightLock_Unlock(&lock);}
}
void emu_runtime_exit(void){
 emu_runtime_stop();
 /* Balance the emulator's own ndspInit reference before a 3DSX relaunch.
  * cue_audio_exit releases the music reference first. The last ndspExit
  * joins the DSP thread before the loader reuses this process memory. */
 if(audio_ready){ndspChnReset(1);ndspExit();audio_ready=0;}
 if(pcm){linearFree(pcm);pcm=NULL;}
 if(log_file){fclose(log_file);log_file=NULL;}
}
void emu_runtime_audio(void){
 if(!audio_ready || !pcm)return;
 unsigned p=tone_period,d=tone_duty;double freq=p?(double)tone_clock_hz/p:0,duty=p?(double)d/p:0;
 if(freq>=32728.0/2 || duty<=0 || duty>=1)freq=0;
 for(int i=0;i<3;i++)if(wave[i].status==NDSP_WBUF_FREE || wave[i].status==NDSP_WBUF_DONE){
  int16_t *dst=pcm+i*1024;for(int j=0;j<1024;j++){dst[j]=freq?(int16_t)(1800.0*((phase<duty?1.0:0.0)-duty)):0;phase+=freq/32728.;if(phase>=1)phase-=(unsigned)phase;}
  DSP_FlushDataCache(dst,1024*sizeof(int16_t));ndspChnWaveBufAdd(1,&wave[i]);
 }
}
void emu_runtime_render(uint16_t *fb){
 uint8_t copy[2048];unsigned first;int enabled,inverse,entire;LightLock_Lock(&lock);memcpy(copy,lcd,sizeof copy);first=start_line;enabled=lcd_enabled;inverse=lcd_inverse;entire=lcd_entire;LightLock_Unlock(&lock);
 for(unsigned i=0;i<400*240;i++)fb[i]=0x18e3;
 const uint16_t colors[]={0xdf19,0xa5d2,0x632b,0x18c3};
 /* Scale each source pixel once, then write its 3/4-pixel rectangle.
  * This preserves the same nearest-neighbor 360x240 output with fewer
  * bitplane decodes and divisions than decoding all 86,400 output pixels. */
 for(unsigned x=0;x<96;x++){
  unsigned left=20+(x*360+95)/96,right=20+((x+1)*360+95)/96;
  for(unsigned y=0;y<64;y++){
   unsigned sy=(y+first)&63,a=(sy/8)*256+x*2,bit=sy%8;
   unsigned v=((copy[a]>>bit)&1)+2*((copy[a+1]>>bit)&1);
   if(!enabled)v=0;else if(entire)v=3;if(enabled && inverse)v=3-v;
   unsigned low=(y*240+63)/64,high=((y+1)*240+63)/64;uint16_t color=colors[v];
   for(unsigned dx=left;dx<right;dx++){uint16_t *dst=fb+dx*240+240-high;for(unsigned dy=low;dy<high;dy++)*dst++=color;}
  }
 }
}
void emu_runtime_status(char *out,size_t cap){
 load_source_preference();
 const char *file_state="unreadable";errno=0;FILE *file=fopen(EMU_GAME_EEPROM_PATH,"rb");
 if(file){if(!fseek(file,0,SEEK_END))file_state=ftell(file)==65536?"ready":"invalid";fclose(file);}else if(errno==ENOENT)file_state="missing";
 unsigned ptr=mem_get_hi(0xffce0);int counter_valid=!active && game_profile && last_engine_game_profile && instructions>0 && ptr>=0xf400 && ptr<=0xfffc;
 unsigned total=counter_valid?mem_get_si(0xf0000|ptr):0;
 unsigned calptr=mem_get_hi(0xffcea);
 unsigned live_steps=instructions>0 && ptr>=0xf400 && ptr<=0xfffc?mem_get_si(0xf0000|ptr):0;
 unsigned live_calories=instructions>0 && calptr>=0xf400 && calptr<=0xfffc?mem_get_si(0xf0000|calptr):0;
 unsigned year=mem_get_hi(0xff482),month=mem_get_qi(0xff480),day=mem_get_qi(0xff47f);char counter_day[16]="";
 if(counter_valid && year>=2000 && year<=2099 && month>=1 && month<=12 && day>=1 && day<=31)snprintf(counter_day,sizeof counter_day,"%04u-%02u-%02u",year,month,day);
 snprintf(out,cap,"{\"live_steps\":%u,\"live_calories\":%u,\"step_import_mode\":\"manual\",\"retry_policy\":\"cached-data-frame\",\"pre_tx_retry_policy\":\"satisfied-by-current-send\",\"ir_realtime\":%s,\"effective_speed\":%.6f,\"actual_speed\":%.3f,\"speed\":%.6f,\"speed_index\":%u,\"speed_label\":\"%s\",\"active\":%s,\"finished\":%s,\"lcd_enabled\":%s,\"lcd_bytes\":%u,\"pc\":%u,\"virtual_ms\":%llu,\"instructions\":%llu,\"tx_packets\":%u,\"rx_packets\":%u,\"game_profile\":%s,\"game_save_state\":\"%s\",\"native_counter_valid\":%s,\"native_steps\":%u,\"counter_day\":\"%s\"}",live_steps,live_calories,ir_realtime?"true":"false",(double)fm_speed_numerator[fm_effective_speed(requested_speed,ir_realtime)]/fm_speed_denominator[fm_effective_speed(requested_speed,ir_realtime)],actual_speed,(double)fm_speed_numerator[requested_speed]/fm_speed_denominator[requested_speed],requested_speed,fm_speed_labels[requested_speed],active?"true":"false",finished?"true":"false",lcd_enabled?"true":"false",lcd_bytes_seen,cpu_pc,(unsigned long long)virtual_ms,(unsigned long long)instructions,tx_packets,rx_packets,game_profile?"true":"false",file_state,counter_valid?"true":"false",total,counter_day);}
int emu_runtime_lcd(uint8_t *out,size_t cap){
 if(cap<96*64 || !lock_ready)return -1;
 LightLock_Lock(&lock);
 for(unsigned y=0;y<64;y++)for(unsigned x=0;x<96;x++){
  unsigned sy=(y+start_line)&63,a=(sy/8)*256+x*2,bit=sy%8;
  unsigned v=((lcd[a]>>bit)&1)+2*((lcd[a+1]>>bit)&1);
  if(!lcd_enabled)v=0;else if(lcd_entire)v=3;if(lcd_enabled && lcd_inverse)v=3-v;
  out[y*96+x]=(uint8_t)v;
 }
 LightLock_Unlock(&lock);return 96*64;
}
int emu_runtime_log(uint8_t *out,size_t cap){
 if(lock_ready)LightLock_Lock(&lock);
 if(ir_log_used){size_t n=ir_log_used>cap?cap:ir_log_used;memcpy(out,ir_log+ir_log_used-n,n);if(lock_ready)LightLock_Unlock(&lock);return (int)n;}
 if(log_file)fflush(log_file);
 FILE *f=fopen(EMU_LOG_PATH,"rb");if(!f){if(lock_ready)LightLock_Unlock(&lock);return -1;}
 fseek(f,0,SEEK_END);long size=ftell(f);fseek(f,size>(long)cap?size-(long)cap:0,SEEK_SET);size_t n=fread(out,1,cap,f);fclose(f);if(lock_ready)LightLock_Unlock(&lock);return (int)n;
}

int emu_runtime_log_size(uint32_t *size){
 if(lock_ready)LightLock_Lock(&lock);
 if(log_file && !ir_realtime)fflush(log_file);
 FILE *f=fopen(EMU_LOG_PATH,"rb");int r=-1;if(f){if(!fseek(f,0,SEEK_END)){long n=ftell(f);if(n>=0){*size=(uint32_t)n;r=0;}}fclose(f);}
 if(lock_ready)LightLock_Unlock(&lock);
 return r;
}
int emu_runtime_log_read(uint32_t offset,uint8_t *out,size_t capacity){
 if(ir_realtime)return -1;
 if(lock_ready)LightLock_Lock(&lock);
 if(log_file)fflush(log_file);
 FILE *f=fopen(EMU_LOG_PATH,"rb");int r=-1;if(f){if(!fseek(f,offset,SEEK_SET)){r=(int)fread(out,1,capacity,f);if(ferror(f))r=-1;}fclose(f);}
 if(lock_ready)LightLock_Unlock(&lock);
 return r;
}
