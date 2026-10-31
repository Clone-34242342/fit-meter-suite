/* GPL-3.0-or-later adapter for the existing GNU RL78/original-firmware lab. */
#include <3ds.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <stdarg.h>
#include <time.h>
#include "emu_runtime.h"
#include "emu_pacing.h"
static Thread thread;
static volatile int active,finished;
static volatile unsigned buttons,cpu_pc,tx_packets,rx_packets;
static volatile uint64_t virtual_ms,instructions;
static uint64_t last_flush;
static FmEmuPacer pacer;
static volatile unsigned requested_speed;
static LightLock lock;
static int lock_ready;
static FILE *log_file;
static char line[8192];static size_t line_size;
static uint8_t lcd[2048];static unsigned page,column,start_line,pending;
static int lcd_enabled,lcd_inverse,lcd_entire;
static EmuTransmit send_ir;static EmuReceive receive_ir;
static volatile unsigned tone_period,tone_duty,lcd_bytes_seen,lcd_generation;
static int audio_ready;
static int16_t *pcm;static ndspWaveBuf wave[3];static double phase;
static void log_line(const char *s){
 if(!log_file)return;
 /* LCD data has a direct framebuffer path. Keep packet/task/error traces. */
 if(strstr(s,"modeled_watchdog") || strstr(s,"modeled_timer_wait") || strstr(s,"virtual_eeprom_read") || strstr(s,"native_task_state") || strstr(s,"debugger_paused") || strstr(s,"board_state") || strstr(s,"lcd_bus") || strstr(s,"native_animation_phase") || (strstr(s,"firmware_button_event") && strstr(s,"\"value\":0")))return;
 LightLock_Lock(&lock);fputs(s,log_file);fputc('\n',log_file);
 uint64_t now=osGetTime();if(now-last_flush>1000){fflush(log_file);last_flush=now;}LightLock_Unlock(&lock);
}
int emu_engine_printf(const char *format,...){
 char part[8192];va_list args;va_start(args,format);int n=vsnprintf(part,sizeof part,format,args);va_end(args);
 if(n<0)return n;
 for(size_t i=0;part[i];i++){if(part[i]=='\n'){line[line_size]=0;log_line(line);line_size=0;}else if(line_size+1<sizeof line)line[line_size++]=part[i];}
 return n;
}
int emu_engine_puts(const char *s){emu_engine_printf("%s\n",s);return 0;}
int emu_runtime_active(void){return active;}
void emu_runtime_input(unsigned state){buttons=state;}
unsigned emu_engine_buttons(void){return buttons;}
unsigned emu_runtime_speed(void){return requested_speed;}
const char *emu_runtime_speed_label(void){return fm_speed_labels[requested_speed];}
void emu_runtime_set_speed(unsigned index){if(index<FM_SPEED_COUNT)requested_speed=index;}
void emu_runtime_step_speed(int direction){unsigned index=requested_speed;requested_speed=direction<0?(index?index-1:FM_SPEED_COUNT-1):(index+1)%FM_SPEED_COUNT;}

int emu_engine_yield(uint64_t ms,unsigned pc,uint64_t steps){
 virtual_ms=ms;cpu_pc=pc;instructions=steps;
 while(active){
  unsigned selected=requested_speed;uint64_t now=svcGetSystemTick();
  if(selected!=pacer.speed){
   fm_pacer_anchor(&pacer,selected,ms,now);
   char event[192];snprintf(event,sizeof event,"{\"event\":\"emulator_speed_changed\",\"speed\":%.6f,\"label\":\"%s\",\"virtual_ms\":%llu}",(double)fm_speed_numerator[selected]/fm_speed_denominator[selected],fm_speed_labels[selected],(unsigned long long)ms);log_line(event);
  }
  if(now>=fm_pacer_due(&pacer,ms,SYSCLOCK_ARM11))break;
  svcSleepThread(1000000LL);
 }
 /* Faster profiles must still let the UI/network thread run when the CPU
  * falls behind its target and therefore has no pacing sleep to take. */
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
void emu_engine_tone(unsigned period,unsigned duty){tone_period=period;tone_duty=duty;}
int emu_engine_transmit(const uint8_t *data,unsigned size){
 if(!active)return -1;
 int r=send_ir?send_ir(data,size):-1;tx_packets++;return r;
}
int emu_engine_receive(uint8_t *data,unsigned cap,unsigned timeout,unsigned *waited){
 if(!active)return -1;
 int count=receive_ir?receive_ir(data,cap,timeout,waited):-1;if(count>0)rx_packets++;return count;
}
static void worker(void *unused){
 (void)unused;
 char clock[40];time_t now=(time_t)((int64_t)(osGetTime()/1000)-2208988800LL);struct tm date=*gmtime(&now);strftime(clock,sizeof clock,"%Y-%m-%dT%H:%M:%S",&date);
 char *argv[]={"fitmeter-engine","--firmware",EMU_ROM_PATH,"--scenario","normal","--debugger","--board-ui","--eeprom-in",EMU_EEPROM_PATH,"--eeprom-out",EMU_EEPROM_PATH,"--clock",clock,"--max-steps","1000000000000",NULL};
 log_line("{\"event\":\"3ds_emulator_start\",\"firmware_unmodified\":true,\"sensors_synthetic\":true,\"ir_transport\":\"3DS IRU\"}");
 emu_engine_main(15,argv);tone_period=0;active=0;finished=1;log_line("{\"event\":\"3ds_emulator_stopped\"}");
}
static uint32_t crc32(uint32_t c,const uint8_t *p,unsigned n){while(n--){c^=*p++;for(int i=0;i<8;i++)c=(c>>1)^((c&1)?0xedb88320u:0);}return c;}
int emu_runtime_start(EmuTransmit tx,EmuReceive rx){
 if(active)return 0;
 if(thread){if(threadJoin(thread,0)!=0)return -1;threadFree(thread);thread=NULL;}
 FILE *rom=fopen(EMU_ROM_PATH,"rb");if(!rom)return -2;uint8_t block[4096];size_t n;unsigned size=0;uint32_t crc=0xffffffff;
 while((n=fread(block,1,sizeof block,rom))){size+=(unsigned)n;crc=crc32(crc,block,n);}int bad=ferror(rom);fclose(rom);
 if(bad || size!=65536 || (crc^0xffffffff)!=EMU_ROM_CRC32)return -3;
 FILE *f=fopen(EMU_EEPROM_PATH,"rb");if(f){fseek(f,0,SEEK_END);long size=ftell(f);fclose(f);if(size!=65536)return -4;}
 else{f=fopen(EMU_EEPROM_PATH,"wb");if(!f)return -4;memset(block,255,sizeof block);for(int i=0;i<16;i++)if(fwrite(block,1,sizeof block,f)!=sizeof block){fclose(f);return -4;}if(fclose(f))return -4;}
 if(!lock_ready){LightLock_Init(&lock);lock_ready=1;}
 if(log_file)fclose(log_file);
 log_file=fopen(EMU_LOG_PATH,"a");if(!log_file)return -5;
 /* The engine starts after board startup, where the physical LCD was enabled. */
 memset(lcd,0,sizeof lcd);page=column=start_line=pending=0;lcd_enabled=1;lcd_inverse=lcd_entire=0;buttons=cpu_pc=tx_packets=rx_packets=lcd_bytes_seen=0;lcd_generation++;virtual_ms=instructions=0;line_size=0;
 send_ir=tx;receive_ir=rx;fm_pacer_anchor(&pacer,requested_speed,0,svcGetSystemTick());active=1;finished=0;
 if(!audio_ready && R_SUCCEEDED(ndspInit())){audio_ready=1;pcm=linearAlloc(3*1024*sizeof(int16_t));if(pcm){ndspChnReset(1);ndspChnSetInterp(1,NDSP_INTERP_NONE);ndspChnSetRate(1,32728);ndspChnSetFormat(1,NDSP_FORMAT_MONO_PCM16);memset(wave,0,sizeof wave);for(int i=0;i<3;i++){wave[i].data_vaddr=pcm+i*1024;wave[i].nsamples=1024;}}}
 thread=threadCreate(worker,NULL,262144,0x30,-2,false);if(!thread){active=0;return -6;}return 0;
}
void emu_runtime_stop(void){
 active=0;buttons=0;tone_period=0;
 if(thread && threadJoin(thread,UINT64_MAX)==0){threadFree(thread);thread=NULL;}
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
 unsigned p=tone_period,d=tone_duty;double freq=p?8000000.0/p:0,duty=p?(double)d/p:0;
 for(int i=0;i<3;i++)if(wave[i].status==NDSP_WBUF_FREE || wave[i].status==NDSP_WBUF_DONE){
  int16_t *dst=pcm+i*1024;for(int j=0;j<1024;j++){dst[j]=freq?(phase<duty?900:-900):0;phase+=freq/32728.;if(phase>=1)phase-=(unsigned)phase;}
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
void emu_runtime_status(char *out,size_t cap){snprintf(out,cap,"{\"speed\":%.6f,\"speed_index\":%u,\"speed_label\":\"%s\",\"active\":%s,\"finished\":%s,\"lcd_enabled\":%s,\"lcd_bytes\":%u,\"pc\":%u,\"virtual_ms\":%llu,\"instructions\":%llu,\"tx_packets\":%u,\"rx_packets\":%u}",(double)fm_speed_numerator[requested_speed]/fm_speed_denominator[requested_speed],requested_speed,fm_speed_labels[requested_speed],active?"true":"false",finished?"true":"false",lcd_enabled?"true":"false",lcd_bytes_seen,cpu_pc,(unsigned long long)virtual_ms,(unsigned long long)instructions,tx_packets,rx_packets);}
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
 if(log_file)fflush(log_file);
 FILE *f=fopen(EMU_LOG_PATH,"rb");if(!f){if(lock_ready)LightLock_Unlock(&lock);return -1;}
 fseek(f,0,SEEK_END);long size=ftell(f);fseek(f,size>(long)cap?size-(long)cap:0,SEEK_SET);size_t n=fread(out,1,cap,f);fclose(f);if(lock_ready)LightLock_Unlock(&lock);return (int)n;
}
