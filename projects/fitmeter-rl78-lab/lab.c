/* Original firmware execution harness, GPL-3.0-or-later.
 * Hooked hardware functions are reported; no modeled protocol decision replaces firmware. */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <stdint.h>
#include <stdarg.h>
#include <ctype.h>
#include "vendor/cpu.h"
#include "vendor/mem.h"
#include "clock_model.h"
#include "../fitmeter-ir-bridge/3ds/source/rl78/pressure_model.h"
static FmPressure pressure;
#define NORMAL_RETURN_PC 0xefff0
static unsigned long long steps,limit=100000;
static FILE *trace_file;
static unsigned executing_pc,hits[65536],rx_index,rx_count,tx_count;
static unsigned char rx_frames[64][1024];static unsigned rx_sizes[64],rx_status[64];
static const char *scenario="boot",*stop_reason="step_limit";
static int instruction_trace,interactive,watch_prerequisites,started;
static unsigned timer_events,timer_wait_completions,storage_98;
static int finish_session,live_debugger,debugger_active;
static unsigned debugger_budget;
static unsigned char lcd_bytes[1024];
static unsigned lcd_count;
static int board_ui,tick_mode;
static unsigned long long virtual_ms,tick_target,ir_last_tick_irq;
static int board_ir_wait_active;
static uint64_t board_us,interval_due_us,rtc_due_us,tau6_due_us;
static unsigned interval_running,interval_ready,interval_count,tau6_running;
static uint32_t board_cpu_hz(void){return fm_cpu_hz(memory[0xc2],memory[0xf00a8],memory[0xfffa4]);}
static uint64_t board_tau_period(unsigned channel){
 unsigned address=channel<4?0xfff18+2*channel:0xfff60+2*channel;
 return fm_timer_us(fm_tau_hz(board_cpu_hz(),mem_get_hi(0xf01b6),mem_get_hi(0xf0190+2*channel)),mem_get_hi(address));
}
static uint64_t board_next_event(void){
 uint64_t next=board_us+1000;
 if(interval_due_us>board_us && interval_due_us<next)next=interval_due_us;
 if(tau6_due_us>board_us && tau6_due_us<next)next=tau6_due_us;
 return next;
}
static void board_advance(uint64_t us){
 board_us+=us;virtual_ms=board_us/1000;
 if(rtc_due_us && board_us>=rtc_due_us){
  uint64_t period=(memory[0xfff9d]&7)==1?500000:1000000;
  memory[0xfffe3]|=2;rtc_due_us+=(1+(board_us-rtc_due_us)/period)*period;
 }
}
static void board_interrupt(unsigned vector){
 unsigned psw=get_reg(RL78_Reg_PSW),sp=get_reg(RL78_Reg_SP);
 set_reg(RL78_Reg_SP,(sp-4)&65535);mem_put_psi(0xf0000|((sp-4)&65535),pc);
 mem_put_qi(0xf0000|((sp-1)&65535),psw);set_reg(RL78_Reg_PSW,psw&~RL78_PSW_IE);pc=mem_get_hi(vector);
}

static unsigned sensor_refresh_paused,normal_phase,normal_resume_phase,normal_sleep_requested;
static int keep_display_awake;
static int fast_sensor_updates;
static unsigned long long fast_sensor_next_ms;
static unsigned fast_sensor_poll_active;
static int corrected_feet_display;
static unsigned imported_steps,have_imported_steps,commit_imported_steps;
static unsigned met_probe_count,met_probe_index;
static unsigned game_active,game_steps,game_met100=100,game_activity;
#include "hello_payload.h"
static unsigned ram_payload_active;
static unsigned game_history_flush_pending,game_minute_met100=100,game_last_minute_steps;
/* Integrate game effort on the native virtual clock, across the actual native
 * minute boundaries. No host rolling-minute phase or synthetic gait calories. */
static unsigned game_instant_met100=100;
static unsigned long long game_energy_last_ms,game_energy_net_met_ms,game_energy_snapshot_ms;
static void game_integrate_energy(void){
 if(game_active){
  game_energy_net_met_ms+=(virtual_ms-game_energy_last_ms)*(game_instant_met100-100);
  game_energy_last_ms=virtual_ms;
 }
}
static unsigned requested_activity=255,motion_mode,motion_enabled,sensor_samples;

static unsigned pose_preview,lcd_wake_latched,lcd_wake_resume;
static unsigned last_step_total,last_step_writer;
static const int gait_wave[32]={0,195,383,556,707,831,924,981,1000,981,924,831,707,556,383,195,0,-195,-383,-556,-707,-831,-924,-981,-1000,-981,-924,-831,-707,-556,-383,-195};
static unsigned char accel_regs[64];
/* Optional offline replay at the SPI register boundary: no forced counter/METs. */
typedef struct { unsigned ms; int xyz[3]; } AccelTraceSample;
static AccelTraceSample accel_trace[100000];
static unsigned accel_trace_count,accel_trace_index;
static void load_accel_trace(const char *path){
 FILE *f=fopen(path,"r");char line[256];unsigned lineno=0;
 if(!f){perror(path);exit(2);}
 while(fgets(line,sizeof line,f)){
  lineno++;if(line[0]=='#' || line[0]=='\n' || line[0]=='\r')continue;
  unsigned ms;int x,y,z;char extra;
  if(accel_trace_count>=100000 || sscanf(line,"%u,%d,%d,%d %c",&ms,&x,&y,&z,&extra)!=4 || ms>3600000 || x<-32768 || x>32767 || y<-32768 || y>32767 || z<-32768 || z>32767 || (!accel_trace_count && ms!=0) || (accel_trace_count && ms<=accel_trace[accel_trace_count-1].ms)){
   fprintf(stderr,"Invalid acceleration trace line %u\n",lineno);fclose(f);exit(2);
  }
  AccelTraceSample *sample=&accel_trace[accel_trace_count++];sample->ms=ms;sample->xyz[0]=x;sample->xyz[1]=y;sample->xyz[2]=z;
 }
 fclose(f);if(!accel_trace_count){fprintf(stderr,"Empty acceleration trace\n");exit(2);}motion_enabled=1;
}
static void sensor_sample(void){
 unsigned period=motion_mode==2?333:500;unsigned phase=(unsigned)((virtual_ms%period)*32/period);int delta=motion_mode?gait_wave[phase]*(6000)/1000:0;
 int xyz[3]={delta/5,delta/8,8192+delta};
 if(accel_trace_count){
  while(accel_trace_index+1<accel_trace_count && accel_trace[accel_trace_index+1].ms<=virtual_ms)accel_trace_index++;
  for(unsigned i=0;i<3;i++)xyz[i]=accel_trace[accel_trace_index].xyz[i];
 }
 for(unsigned i=0;i<3;i++){unsigned value=(unsigned)(xyz[i]&65535);accel_regs[0x28+i*2]=value;accel_regs[0x29+i*2]=value>>8;}
}
static unsigned requested_page=255,clock_enabled,clock_initial[6],clock_last_second=999;

static unsigned digital_buttons;
static unsigned held_buttons,accel_command,accel_phase,accel_reg;
static unsigned gpio_value(unsigned a,unsigned v){
 if(a==0xfff02)return (v|0x60)&~((held_buttons&1?0x20:0)|(held_buttons&2?0x40:0));
 if(a==0xfff0e)return (v|0x80)&~(held_buttons&4?0x80:0);
 return v;
}

static const char *eeprom_output_path;
static unsigned char virtual_eeprom[65536];
static int eeprom_enabled;
static unsigned eeprom_reads,eeprom_writes;
static void event(const char *type,unsigned address,unsigned value){
 printf("{\"event\":\"%s\",\"step\":%llu,\"pc\":%u,\"address\":%u,\"value\":%u,\"virtual_ms\":%llu}\n",type,steps,executing_pc,address,value,virtual_ms);
}
void opcodes_error_handler(const char *f,...){va_list a;va_start(a,f);vfprintf(stderr,f,a);va_end(a);}
void lab_write(unsigned a,unsigned v){
 if(board_ui && started && a==0xff2ee)event("factory_error_code",a,v);
 if(board_ui && motion_enabled && normal_phase>=2){unsigned pointer=0xf0000|mem_get_hi(0xffce0);if(a>=pointer && a<pointer+4)last_step_writer=executing_pc;}

 if(live_debugger && (a==0xffff1 || a==0xffff3) && !(memory[0xf00e8]&0x80)){
  uint32_t x=memory[0xffff0]|((unsigned)memory[0xffff1]<<8),y=memory[0xffff2]|((unsigned)memory[0xffff3]<<8),product=x*y;
  if(memory[0xf00e8]&0x40)product=(uint32_t)((int32_t)(int16_t)x*(int32_t)(int16_t)y);
  memory[0xffff6]=product;memory[0xffff7]=product>>8;memory[0xffff4]=product>>16;memory[0xffff5]=product>>24;
 }
 if(live_debugger && a==0xf00e8 && (v&0x81)==0x81){
  uint32_t dividend=(uint32_t)memory[0xffff0]|((uint32_t)memory[0xffff1]<<8)|((uint32_t)memory[0xffff2]<<16)|((uint32_t)memory[0xffff3]<<24);
  uint32_t divisor=(uint32_t)memory[0xffff6]|((uint32_t)memory[0xffff7]<<8)|((uint32_t)memory[0xffff4]<<16)|((uint32_t)memory[0xffff5]<<24);
  uint32_t quotient=divisor?dividend/divisor:UINT32_MAX,remainder=divisor?dividend%divisor:dividend;
  for(unsigned i=0;i<4;i++){memory[0xffff0+i]=quotient>>(8*i);memory[0xf00e0+i]=remainder>>(8*i);}
  memory[a]=v&~1u;
 }
 /* TAU06 runs independently of the current foreground task. TS0 starts it;
  * TT0 stops it. Rewriting TS while enabled does not restart the counter. */
 if(board_ui && !strcmp(scenario,"normal") && (a==0xf01b2 || a==0xf01b4) && (v&0x40))event("tau06_control",a,v);
 if(board_ui && !strcmp(scenario,"normal") && a==0xf01b2 && (v&0x40) && !tau6_due_us)tau6_due_us=board_us+board_tau_period(6);
 if(board_ui && !strcmp(scenario,"normal") && a==0xf01b4 && (v&0x40))tau6_due_us=0;
 if(board_ui && a==0xfff9d){
  unsigned ct=v&7;rtc_due_us=(v&0x80) && (ct==1 || ct==2)?board_us+(ct==1?500000:1000000):0;
 }
 if(board_ui && a==0xff47d && executing_pc==0x1a1c)event("native_clock_minute",a,v);
 if(board_ui && a==0xfff91){
  uint64_t period=fm_interval_us(mem_get_hi(0xfff90),memory[0xf00f3]);
  interval_due_us=period?board_us+period:0;
 }
 /* E2A/E3B switch CKC.CSS and poll CKC.CLS. Immediate
  * completion is a focused peripheral model, not oscillator startup timing. */
 if(board_ui && a==0xfffa4)memory[a]=(v&0x7f)|((v&0x40)<<1);
 if(board_ui && a==0xfff30 && (v&0x80)){memory[a]=v&0x7f;memory[0xfff1e]=(900u<<6)&255;memory[0xfff1f]=(900u<<6)>>8;}
 if(board_ui && a==0xfff02 && (v&2))accel_phase=0;
 if(board_ui && a==0xfff10 && executing_pc>=0x6f0c && executing_pc<0x702f){
  if(!accel_phase){if(motion_enabled){sensor_samples++;sensor_sample();}accel_command=v;accel_reg=v&63;accel_phase=1;memory[a]=0;}
  else{memory[a]=(accel_command&0x80)?accel_regs[accel_reg]:0;
   if(!(accel_command&0x80))accel_regs[accel_reg]=v;
   if(accel_command&0x40)accel_reg=(accel_reg+1)&63;
  }
  memory[0xfffe1]|=0x20;
 }
 if(board_ui && started && a==0xff484)event("native_animation_phase",a,v);
 if(board_ui && started && a==0xff479)event(!strcmp(scenario,"normal") && normal_phase==0?"normal_initialization_mode":"normal_ui_mode",a,v);
 if(board_ui && started && (a==0xffc6a || a==0xff76e || a==0xff820))event(a==0xffc6a?"firmware_button_event":a==0xff76e?"factory_state":"firmware_ui_event",a,v);
 if(live_debugger && a==0xfff10 && (executing_pc==0x8231 || executing_pc==0x829a)){
  if(lcd_count<sizeof lcd_bytes)lcd_bytes[lcd_count++]=v;
  memory[0xfffe1]|=0x20; /* Explicit instantaneous CSI completion, not calibrated SPI timing. */
 }
 if(started && watch_prerequisites && (a==0xffc52 || a==0xffc4d || a==0xffc4b))event("prerequisite_write",a,v);
 if(trace_file && !board_ui && ((a>=0xff000 && a<0xffee0)||a>=0xfff00 || (a>=0xf0000 && a<0xf1000)))fprintf(trace_file,"{\"event\":\"write\",\"step\":%llu,\"pc\":%u,\"address\":%u,\"value\":%u}\n",steps,executing_pc,a,v);
}
unsigned lab_read(unsigned a,unsigned v){
 /* RL78/G13 TS0 and TT0 read as zero, not the previous trigger write. */
 if(board_ui && a>=0xf01b2 && a<=0xf01b5)return 0;
 return live_debugger?gpio_value(a,v):v;
}
static unsigned stack_word(unsigned offset){return mem_get_hi(0xf0000 | ((get_reg(RL78_Reg_SP)+offset)&65535));}
static void return_from_hook(void){unsigned sp=get_reg(RL78_Reg_SP);pc=mem_get_psi(sp|0xf0000);set_reg(RL78_Reg_SP,(sp+4)&65535);}
static void hex_event(const char *type,unsigned pointer,unsigned count){
 printf("{\"event\":\"%s\",\"step\":%llu,\"pc\":%u,\"hex\":\"",type,steps,executing_pc);
 for(unsigned i=0;i<count;i++){printf("%02x",mem_get_qi((pointer+i)&0xfffff));}
 puts("\"}");
}
static void clock_state(void){
 if(ram_payload_active || !clock_enabled || normal_phase==0 || normal_phase==9 || normal_phase==10 || mem_get_hi(0xff482)<2000 || !memory[0xff480] || !memory[0xff47f])return;
 unsigned context=0xf0000|mem_get_hi(0xffcde);
 unsigned seconds=((memory[context+325]%5)*256+mem_get_hi(context+304))*3/64;
 if(seconds==clock_last_second)return;
 clock_last_second=seconds;
 printf("{\"event\":\"clock_state\",\"year\":%u,\"month\":%u,\"day\":%u,\"hour\":%u,\"minute\":%u,\"second\":%u,\"virtual_ms\":%llu}\n",mem_get_hi(0xff482),memory[0xff480],memory[0xff47f],memory[0xff47e],memory[0xff47d],seconds,virtual_ms);
}
static void debugger_state(void){
 clock_state();
 if(board_ui)printf("{\"event\":\"native_task_state\",\"sequencer_idle\":%u,\"sequencer_countdown\":%u,\"ir_pending\":%u,\"sequence_index\":%u,\"sequence_length\":%u}\n",memory[0xff5dd],mem_get_hi(0xff5de),memory[0xff5c8],mem_get_hi(0xff7f0),memory[0xff7ec]);
 if(trace_file)fflush(trace_file);
 printf("{\"event\":\"debugger_paused\",\"virtual_ms\":%llu,\"pc\":%u,\"steps\":%llu,\"ax\":%u,\"bc\":%u,\"de\":%u,\"hl\":%u,\"sp\":%u,\"psw\":%u,\"port2\":%u,\"port14\":%u}\n",virtual_ms,pc,steps,get_reg(RL78_Reg_AX),get_reg(RL78_Reg_BC),get_reg(RL78_Reg_DE),get_reg(RL78_Reg_HL),get_reg(RL78_Reg_SP),get_reg(RL78_Reg_PSW),gpio_value(0xfff02,memory[0xfff02]),gpio_value(0xfff0e,memory[0xfff0e]));
 if(board_ui && !ram_payload_active)printf("{\"event\":\"board_state\",\"virtual_ms\":%llu,\"button_event\":%u,\"factory_state\":%u,\"sensor_refresh_paused\":%u,\"virtual_step_count\":%lu,\"motion_mode\":%u,\"sensor_samples\":%u}\n",virtual_ms,memory[0xffc6a],memory[0xff76e],sensor_refresh_paused,mem_get_si(0xf0000|mem_get_hi(0xffce0)),motion_mode,sensor_samples);
}
static int debugger_command(void){
 char line[1024];debugger_state();
 while(fgets(line,sizeof line,stdin)){
  unsigned count=0;
  line[strcspn(line,"\r\n")]=0;
  if(!strcmp(line,"quit")){stop_reason="debugger_closed";return -1;}
  if(board_ui && !strcmp(scenario,"normal") && !strcmp(line,"payload hello")){
   memcpy(memory+HELLO_BASE,hello_payload,sizeof hello_payload);
   pc=HELLO_BASE;ram_payload_active=1;tick_mode=0;debugger_budget=1000000;
   printf("{\"event\":\"ram_payload_loaded\",\"entry\":%u,\"bytes\":%u,\"loader\":\"offline-debugger\",\"ir_execution_proven\":false}\n",HELLO_BASE,(unsigned)sizeof hello_payload);
   return 0;
  }
  char display_unit[16],unit_hex[361];
  if(board_ui && eeprom_enabled && !strcmp(scenario,"normal") && sscanf(line,"units %15s %360s",display_unit,unit_hex)==2){
   unsigned size=0,offset=0,pref=0,flag=0;
   if(!strcmp(display_unit,"celsius") || !strcmp(display_unit,"fahrenheit")){size=60;offset=0x167c;flag=0x7f68;pref=!strcmp(display_unit,"celsius");}
   if(!strcmp(display_unit,"metres") || !strcmp(display_unit,"feet")){size=60;offset=0x4440;flag=0x7f6a;pref=!strcmp(display_unit,"metres");}
   int valid=size && strlen(unit_hex)==size*2;
   for(unsigned i=0;valid && i<size*2;i++)if(!isxdigit((unsigned char)unit_hex[i]))valid=0;
   if(valid){
    for(unsigned i=0;i<size;i++){unsigned v;sscanf(unit_hex+i*2,"%2x",&v);virtual_eeprom[offset+i]=v;}
    virtual_eeprom[flag]=pref;
    if(flag==0x7f6a)corrected_feet_display=!pref;
    memory[0xff20d]=255; /* Native full redraw of the selected page, including its unit label. */
    event("host_display_units",flag,pref);debugger_state();continue;
   }
  }
  if(board_ui && !strcmp(scenario,"normal") && (!strcmp(line,"display sleep on") || !strcmp(line,"display sleep off"))){
   keep_display_awake=!strcmp(line,"display sleep off");event("host_keep_display_awake",0xff81e,keep_display_awake);debugger_state();continue;
  }
  if(board_ui && !strcmp(scenario,"normal") && (!strcmp(line,"sensor timing accurate") || !strcmp(line,"sensor timing fast"))){
   fast_sensor_updates=!strcmp(line,"sensor timing fast");fast_sensor_next_ms=virtual_ms;event("host_fast_sensor_updates",0xff47a,fast_sensor_updates);debugger_state();continue;
  }
  unsigned gs,gm,ga,gp,gi;int gt;int game_fields;
  if(board_ui && !strcmp(scenario,"normal") && (game_fields=sscanf(line,"game %u %u %u %u %d %u",&gs,&gm,&ga,&gp,&gt,&gi))>=5 && gs<=99999999 && gm>=100 && gm<=1800 && (game_fields==5 || (gi>=100 && gi<=1800)) && ga<3 && gp>=30000 && gp<=110000 && gt>=-400 && gt<=850){
   if(!game_active){game_last_minute_steps=gs;game_energy_last_ms=virtual_ms;}
   game_integrate_energy();game_instant_met100=game_fields==6?gi:gm;
   game_active=1;game_steps=gs;game_met100=gm;game_activity=ga;
   /* Normal virtual-game recording remains enabled while the LCD sleeps.
    * The adapter enters after boot's UI states which normally enable 769. */
   memory[0xff769]=1;
   fm_pressure_environment(&pressure,gp,gt);motion_enabled=1;motion_mode=ga;
   printf("{\"event\":\"game_sensor_input\",\"steps\":%u,\"met100\":%u,\"activity\":%u,\"pressure_pa\":%u,\"temperature_tenths_c\":%d}\n",gs,gm,ga,gp,gt);debugger_state();continue;
  }
  if(eeprom_enabled && !strcmp(line,"checkpoint")){
   if(eeprom_output_path){FILE *ef=fopen(eeprom_output_path,"wb");int ok=ef && fwrite(virtual_eeprom,1,sizeof virtual_eeprom,ef)==sizeof virtual_eeprom;if(ef)fclose(ef);event("eeprom_checkpoint",0,ok);}
   debugger_state();continue;
  }
  if(board_ui && !strcmp(scenario,"normal") && sscanf(line,"motion %u",&count)==1 && count<3){motion_enabled=1;motion_mode=count;pose_preview=0;event("synthetic_motion_input",pc,count);debugger_state();continue;}
  if(board_ui && !strcmp(scenario,"normal") && !strcmp(line,"pose auto")){pose_preview=0;debugger_state();continue;}
  if(board_ui && !strcmp(scenario,"normal") && sscanf(line,"pose %u",&count)==1 && count<4){requested_activity=count;pose_preview=1;debugger_state();continue;}
  if(board_ui && !strcmp(scenario,"normal") && !strcmp(line,"page steps")){requested_page=6;debugger_state();continue;}
  if(board_ui && !strcmp(scenario,"normal") && sscanf(line,"page %u",&count)==1 && count>=6 && count<=16){requested_page=count;debugger_state();continue;}
  if(board_ui && !strcmp(scenario,"normal") && !strcmp(line,"sleep")){normal_sleep_requested=1;debugger_state();continue;}
  if(board_ui && sscanf(line,"tick %u",&count)==1 && count>=1 && count<=10000){tick_mode=1;tick_target=virtual_ms+count;debugger_budget=50000000;return 0;}
  if(sscanf(line,"step %u",&count)==1 && count>=1 && count<=10000){tick_mode=0;debugger_budget=count;return 0;}
  if(board_ui && !strcmp(scenario,"normal") && (!strcmp(line,"input digital on") || !strcmp(line,"input digital off"))){
   digital_buttons=!strcmp(line,"input digital on");event("digital_button_input",0x1203,digital_buttons);debugger_state();continue;
  }
  char name[32],action[32];
  if(sscanf(line,"key %31s %31s",name,action)==2){
   unsigned address=0,logical=0;
   /* Center inferred from native long-hold event 4. Side order follows events 2/1. */
   if(!strcmp(name,"left")){address=0xfff02;logical=1;}
   else if(!strcmp(name,"center")){address=0xfff02;logical=2;}
   else if(!strcmp(name,"right")){address=0xfff0e;logical=4;}
   if(address && (!strcmp(action,"down") || !strcmp(action,"up"))){
    unsigned down=!strcmp(action,"down"),changed=((held_buttons&logical)!=0)!=down;
    if(down)held_buttons|=logical;else held_buttons&=~logical;
    if(digital_buttons && changed){
     unsigned index=logical==1?0:logical==2?1:2;
     /* SDL buttons are already debounced. Seed the prior contact sample so
      * untouched native 1203 recognizes this digital edge on its next poll.
      * A delivered release (state 1) is idle for a subsequent digital press.
      * Native 12A4, hold counters, RTC and all other tasks keep their timing. */
     memory[0xff116+index]=down?1:0;
     /* 12A4 also rejects new events for five polls (~234 ms). That is a
      * contact/chatter guard, not the center hold timer at F11A. A new SDL
      * edge is authoritative; do not discard a deliberate second tap. */
     memory[0xff119]=0;
     if(down && memory[0xff113+index]==1)memory[0xff113+index]=0;
    }
    printf("{\"event\":\"button\",\"name\":\"%s\",\"pressed\":%s,\"address\":%u,\"value\":%u}\n",name,down?"true":"false",address,gpio_value(address,memory[address]));
   }
  }
  debugger_state();
 }
 stop_reason="debugger_closed";return -1;
}
static void normal_call(unsigned address,unsigned ax){
 set_reg(RL78_Reg_AX,ax);unsigned sp=get_reg(RL78_Reg_SP);set_reg(RL78_Reg_SP,(sp-4)&65535);mem_put_psi(0xf0000|((sp-4)&65535),NORMAL_RETURN_PC);pc=address;
}
#include "boot_restore.h"
static int hardware_hook(void){
 /* Fast full conversions must not execute the startup reference-height stores.
  * Skip before PUSH HL at 1584, after the new current altitude is stored. The
  * target resumes with the same stack at 15A2. Never expose transient reset
  * references to native timer/altitude processing, even during the conversion. */
 if(fast_sensor_poll_active && pc==0x1584){pc=0x15a2;return 1;}

 /* Optional Mario display correction: the ROM multiplies metres by 3 here.
  * Use the exact international-foot ratio only when its Feet menu option is
  * selected. Leave sensor compensation and stored native history unchanged. */
 if(corrected_feet_display && board_ui && !strcmp(scenario,"normal") && pc==0x885e){
  unsigned context=0xf0000|mem_get_hi(0xffcde);
  int32_t cm=(int32_t)((uint32_t)mem_get_si(context+76)-(uint32_t)mem_get_si(0xff5ba));
  int feet=(int)((int64_t)cm*25/762);if(feet>9999)feet=9999;if(feet< -9999)feet=-9999;
  set_reg(RL78_Reg_AX,(uint16_t)feet);event("host_corrected_feet",0x885e,(unsigned)(uint16_t)feet);
 }
 /* Mario's always-visible HUD is not battery powered. Refresh only the normal
  * pages' idle countdown before native housekeeping decrements it. Connection
  * mode 19 and its genuine IR deadline remain untouched. This is an explicit
  * opt-in runtime policy, not a claim about physical firmware behavior. */
 if(keep_display_awake && board_ui && !strcmp(scenario,"normal") && pc==0x7af6 && memory[0xff479]>=6 && memory[0xff479]<=16)
  mem_put_hi(0xff81e,1200);
 if(!strcmp(scenario,"temperature-display") && pc==0x89b9)
  printf("{\"event\":\"temperature_input\",\"tenths_c\":%d}\n",(int16_t)get_reg(RL78_Reg_AX));
 if(!strcmp(scenario,"temperature-display") && pc==0x89e5){
  unsigned context=0xf0000|get_reg(RL78_Reg_HL);
  printf("{\"event\":\"temperature_conversion\",\"preference\":%u,\"output_tenths\":%d}\n",mem_get_qi(context+1),(int16_t)mem_get_hi(context+6));
 }
 if(!strcmp(scenario,"altitude-display") && (pc==0x8860 || pc==0x887e)){
  unsigned context=0xf0000|get_reg(RL78_Reg_HL);
  printf("{\"event\":\"altitude_conversion\",\"clamped\":%s,\"preference\":%u,\"value\":%d}\n",pc==0x887e?"true":"false",mem_get_qi(context+1),(int16_t)mem_get_hi(context+6));
 }
 if(!strcmp(scenario,"temperature-display") && (pc==0x89f8 || pc==0x8a25)){
  unsigned context=0xf0000|get_reg(RL78_Reg_HL);
  printf("{\"event\":\"temperature_digits\",\"negative\":%s,\"digits\":[%u,%u,%u,%u]}\n",pc==0x8a25?"true":"false",mem_get_qi(context+2),mem_get_qi(context+3),mem_get_qi(context+4),mem_get_qi(context+5));
 }
 if(game_active && pc==0xb58d){
  /* Original B58D divides five net-effort windows by five, multiplies by
   * the registered profile's factor at +198, then accumulates Q10 calories.
   * B1EE adds the resting 1 MET only for the gross/display path. Supply net
   * Q10 effort here, before that ORIGINAL arithmetic, not after serialization. */
  game_integrate_energy();
  unsigned context=0xf0000|mem_get_hi(0xffcde);
  unsigned long long net=game_energy_net_met_ms;
  unsigned sum=(unsigned)((net*5*1024+3000000)/6000000);
  game_minute_met100=100+(unsigned)((net+30000)/60000);
  if(game_minute_met100>1800)game_minute_met100=1800;
  mem_put_si(context+32,sum);mem_put_si(0xffd02,sum);
  game_energy_net_met_ms=0;game_energy_snapshot_ms=virtual_ms;
  printf("{\"event\":\"game_native_minute_energy\",\"met100\":%u,\"net_met100_ms\":%llu,\"native_q10_sum\":%u,\"profile_factor\":%u,\"virtual_ms\":%llu}\n",game_minute_met100,net,sum,mem_get_hi(context+198),virtual_ms);
 }
 if(game_active && pc==0xb644){
  unsigned context=0xf0000|mem_get_hi(0xffcde);
  printf("{\"event\":\"game_native_calories\",\"calories\":%u,\"accumulator_q10\":%lu,\"virtual_ms\":%llu}\n",mem_get_hi(0xf0000|mem_get_hi(0xffcea)),mem_get_si(context+20),virtual_ms);
 }
 if(game_active && pc==0x0fdb){
  /* Feed the original minute classifier, before it selects the activity tag.
   * These are authoritative Mario footfalls and the documented MET estimate,
   * not a class/color invented by the HUD. The native clock calls this once. */
  unsigned sp=get_reg(RL78_Reg_SP),count=game_steps>=game_last_minute_steps?game_steps-game_last_minute_steps:game_steps;
  if(count>65529)count=65529;
  game_last_minute_steps=game_steps;
  if(!game_energy_snapshot_ms || virtual_ms-game_energy_snapshot_ms>1000)game_minute_met100=game_met100;
  mem_put_hi(0xf0000|((sp+4)&65535),count);
  mem_put_hi(0xf0000|((sp+6)&65535),game_minute_met100);
  mem_put_hi(0xf0000|((sp+8)&65535),0);
  printf("{\"event\":\"game_native_minute_inputs\",\"steps\":%u,\"met100\":%u,\"virtual_ms\":%llu}\n",count,game_minute_met100,virtual_ms);
 }
 if(game_active && pc==0x43c8){game_history_flush_pending=1;unsigned context=0xf0000|mem_get_hi(0xffcde);
  printf("{\"event\":\"game_native_minute_altitude\",\"delta_cm\":%ld,\"activity_tag\":%u,\"virtual_ms\":%llu}\n",(long)(int32_t)mem_get_si(context+96),memory[0xff48e],virtual_ms);
 }
 if(game_active && pc==0x45e2){unsigned context=0xf0000|mem_get_hi(0xffcde);mem_put_si(context+44,game_minute_met100);event("game_native_minute_met",context+44,game_minute_met100);}
 if(game_active && board_ui && !strcmp(scenario,"normal") && pc==NORMAL_RETURN_PC && normal_phase==16){
  unsigned pointer=0xf0000|mem_get_hi(0xffce0);
  if(mem_get_si(pointer)!=game_steps){mem_put_si(pointer,game_steps);commit_imported_steps=1;}
 }

 if(board_ui && pc==0x887e)printf("{\"event\":\"native_altitude_display\",\"value\":%d,\"virtual_ms\":%llu}\n",(int16_t)mem_get_hi((0xf0000|get_reg(RL78_Reg_HL))+6),virtual_ms);
 if(board_ui && !strcmp(scenario,"normal") && pc==0x89e5){
  unsigned context=0xf0000|get_reg(RL78_Reg_HL);
  printf("{\"event\":\"native_temperature_display\",\"value\":%d,\"celsius\":%u,\"virtual_ms\":%llu}\n",(int16_t)mem_get_hi(context+6),mem_get_qi(context+1)!=0,virtual_ms);
 }
 if(board_ui && pc==0x1578)printf("{\"event\":\"native_altitude_initial\",\"value\":%ld,\"virtual_ms\":%llu}\n",(long)(int32_t)((unsigned)get_reg(RL78_Reg_BC)|((unsigned)get_reg(RL78_Reg_DE)<<16)),virtual_ms);
 if(board_ui && (pc==0x1dc || pc==0x156d))printf("{\"event\":\"native_pressure\",\"pascals\":%u,\"temperature_tenths_c\":%d,\"virtual_ms\":%llu}\n",(unsigned)get_reg(RL78_Reg_BC)|((unsigned)get_reg(RL78_Reg_DE)<<16),(int16_t)mem_get_hi(0xff5ae),virtual_ms);
 if(board_ui && pc==0x27b)event("native_button_sample",0x1203,held_buttons);
 if(eeprom_enabled && pc==0x3d11){
  unsigned record=get_reg(RL78_Reg_AX),mode=stack_word(6),pointer=0xf0000|stack_word(4),length=record<221?mem_get_hi((mode==1?0x244e:0x20da)+record*4):0;
  printf("{\"event\":\"native_record_write\",\"record\":%u,\"command\":%u,\"bank\":%u,\"segment\":%u,\"mode\":%u,\"hex\":\"",record,memory[0xffc52],mem_get_hi(0xffc54),memory[0xffc56],mode);
  if(length<=4096)for(unsigned i=0;i<length;i++)printf("%02x",mem_get_qi(pointer+i));
  puts("\"}");
 }

 if(!strcmp(scenario,"record") && pc==0x1000){unsigned n=get_reg(RL78_Reg_BC);if(n>4096){stop_reason="record_length_invalid";return -1;}hex_event("native_record_readback",0xff822,n);stop_reason="record_readback";return -1;}

 if(board_ui && !strcmp(scenario,"normal") && pc==NORMAL_RETURN_PC){
  if(normal_phase==26){normal_phase=16;return 1;}
  if(normal_phase==24){normal_phase=16;return 1;}
  if(normal_phase==25){set_reg(RL78_Reg_SP,(get_reg(RL78_Reg_SP)+2)&65535);normal_phase=16;return 1;}
  if(normal_phase==22){normal_phase=16;return 1;}
  if(normal_phase==18){normal_phase=lcd_wake_resume;return 1;}
  if(normal_phase==19){interval_ready=1;mem_put_hi(0xfff90,0x81ff);memory[0xfffe7]&=~4;normal_phase=7;if(memory[0xff5a3])normal_call(0x7192,0);else normal_call(0x799e,18);return 1;}
  if(memory[0xff810]!=1 && memory[0xff810]!=2)lcd_wake_latched=0;
  if(normal_phase>=2 && normal_phase<=7 && memory[0xff810]==2 && !lcd_wake_latched){
   /* The native interval ISR now performs the actual clock-ready 1 -> 2
    * transition. Keep only the display backend's original E1 AF command. */
   lcd_wake_latched=1;lcd_wake_resume=normal_phase;normal_phase=18;
   event("native_interval_lcd_ready",0x8505,2);normal_call(0x8505,0);return 1;
  }
  if(normal_phase==17){normal_phase=16;normal_call(0x67cd,0);return 1;}
  if(normal_phase==16 && game_history_flush_pending){
   /* The native minute task has already computed and stored its samples.
    * Flush its three streams only after that task returns; do not create a
    * competing host minute which can consume a stale/duplicate altitude. */
   /* 6ADF clears the previous FD anchor before replacing it, finalizes
    * pending RLE runs, and saves daily totals too. Calling only 6616 leaves
    * stale FD bytes which Wii Fit U mistakes for an end of history. */
   game_history_flush_pending=0;normal_phase=26;normal_call(0x6adf,0);return 1;
  }
  if(normal_phase==16 && met_probe_index<met_probe_count){
   unsigned context=0xf0000|mem_get_hi(0xffcde);static const unsigned code[]={10,0,0,20,20};
   mem_put_si(context+44,(code[met_probe_index%5]+10)*10);met_probe_index++;normal_phase=24;normal_call(0x45e2,0);return 1;
  }
  if(normal_phase==16 && met_probe_count && met_probe_index==met_probe_count){
   met_probe_index++;unsigned sp=get_reg(RL78_Reg_SP);set_reg(RL78_Reg_SP,(sp-2)&65535);mem_put_hi(0xf0000|((sp-2)&65535),0);normal_phase=25;normal_call(0x6616,mem_get_hi(0xff742));return 1;
  }
  if(normal_phase==16 && commit_imported_steps){commit_imported_steps=0;normal_phase=22;normal_call(0x4a0d,0);return 1;}
  if(normal_phase==16){
   unsigned total=mem_get_si(0xf0000|mem_get_hi(0xffce0));
   if(total!=last_step_total){printf("{\"event\":\"native_step_total\",\"total\":%u,\"delta\":%d,\"writer_pc\":%u,\"virtual_ms\":%llu}\n",total,(int)total-(int)last_step_total,last_step_writer,virtual_ms);last_step_total=total;}

   uint64_t period=fm_interval_us(mem_get_hi(0xfff90),memory[0xf00f3]);
   uint64_t target=period?board_next_event():board_us+1000;
   if(tick_mode && target>tick_target*1000){
    if(tick_target*1000>board_us)board_advance(tick_target*1000-board_us);
    debugger_budget=0;return 1;
   }
   board_advance(target-board_us);
   normal_phase=6;if(virtual_ms>=tick_target)debugger_budget=0;return 1;
  }
  if(requested_page!=255){unsigned mode=requested_page;requested_page=255;normal_resume_phase=normal_phase;normal_phase=8;normal_call(0x799e,mode);event("debugger_page_selected",pc,mode);return 1;}
  if(normal_sleep_requested){normal_sleep_requested=0;normal_resume_phase=normal_phase;normal_phase=8;normal_call(0x799e,18);return 1;}
  if(normal_phase==8){normal_phase=normal_resume_phase;return 1;}

  if(normal_phase==0){normal_phase=23;normal_call(0x5f70,0);return 1;}
  if(normal_phase==23){normal_phase=9;normal_call(0x54d6,0);return 1;}
  if(normal_phase==9){ /* Read the actual registration byte using native record reader. */
   unsigned sp=get_reg(RL78_Reg_SP);set_reg(RL78_Reg_SP,(sp-2)&65535);mem_put_hi(0xf0000|((sp-2)&65535),0xf492);normal_call(0x3f57,0x97);normal_phase=1;
  }else if(normal_phase==1){set_reg(RL78_Reg_SP,(get_reg(RL78_Reg_SP)+2)&65535);if(have_imported_steps)mem_put_si(0xf0000|mem_get_hi(0xffce0),imported_steps);last_step_total=mem_get_si(0xf0000|mem_get_hi(0xffce0));
   event("normal_meter_ready",pc,memory[0xff492]);
   if(clock_enabled){boot_clock();boot_clock_record();}
   else{normal_phase=19;normal_call(0x8403,0);}}
  else if(normal_phase==34){set_reg(RL78_Reg_SP,(get_reg(RL78_Reg_SP)+4)&65535);boot_history_read(1,30);return 1;}
  else if(normal_phase==30){boot_saved_calories=boot_history_value();boot_history_read(3,31);return 1;}
  else if(normal_phase==31){
   boot_saved_steps=boot_history_value();
   unsigned today=(2000+clock_initial[0])*10000+clock_initial[1]*100+clock_initial[2];
   unsigned step_day=restore_date(0xd44a,120,2),cal_day=restore_date(0xac72,120,2);
   if(step_day!=today || boot_saved_steps>65529)boot_saved_steps=0;
   if(cal_day!=today || boot_saved_calories>=0xfffc)boot_saved_calories=0;
   if(!have_imported_steps)mem_put_si(0xf0000|mem_get_hi(0xffce0),boot_saved_steps);
   mem_put_si(0xf0000|mem_get_hi(0xffcea),boot_saved_calories);
   /* B58D derives the visible counter from this daily net-energy Q10 sum.
    * Restoring only the counter loses prior calories at the next minute. */
   mem_put_si((0xf0000|mem_get_hi(0xffcde))+20,boot_saved_calories*1024u);
   boot_restore_valid=step_day || cal_day || restore_date(0x8512,10080,1) || restore_date(0xd4c2,10080,1);
   if(boot_restore_valid){normal_phase=32;normal_call(0x3ff5,0);return 1;}
   normal_phase=32;
  }
  else if(normal_phase==32){normal_phase=33;normal_call(0x4a0d,0);return 1;}
  else if(normal_phase==33){
   printf("{\"event\":\"eeprom_startup_restore\",\"steps\":%lu,\"calories\":%lu,\"calorie_accumulator_q10\":%lu,\"met_cursor\":%u,\"alt_cursor\":%u,\"daily_cursor\":%u,\"source\":\"native EEPROM history\"}\n",mem_get_si(0xf0000|mem_get_hi(0xffce0)),mem_get_si(0xf0000|mem_get_hi(0xffcea)),mem_get_si((0xf0000|mem_get_hi(0xffcde))+20),mem_get_hi(0xff742),mem_get_hi(0xff73e),mem_get_hi(0xff74c));
   last_step_total=mem_get_si(0xf0000|mem_get_hi(0xffce0));

   unsigned context=0xf0000|mem_get_hi(0xffcde),ticks=(clock_initial[5]*64+2)/3;
   mem_put_hi(context+304,ticks%256);memory[context+325]=ticks/256;
   normal_phase=19;normal_call(0x8403,0);
  }
  else if(normal_phase==7){normal_phase=20;normal_call(0x7192,0);}
  else if(normal_phase==6){normal_phase=20;normal_call(0x7192,0);}
  else if(normal_phase==20){
   /* Opt-in live sensor mode: request the original full conversion path at
    * most four times a second. Native compensation, clock, and history stay
    * on their normal paths. Never alter an IR session's timing. */
   if(fast_sensor_updates && memory[0xff479]>=6 && memory[0xff479]<=18 && virtual_ms>=fast_sensor_next_ms){
    fast_sensor_poll_active=1;
    fast_sensor_next_ms=virtual_ms+250;memory[0xff47a]=1;event("host_fast_sensor_poll",0xff47a,1);
   }
   normal_phase=21;normal_call(0x14f7,0);
  }
  else if(normal_phase==21){
   fast_sensor_poll_active=0;
   normal_phase=4;normal_call(0x15cc,0);
  }
  else if(normal_phase==4){normal_phase=5;normal_call(0xa502,0);}
  else{normal_phase=17;normal_call(0x5d32,0); /* Native deferred-task dispatcher, main 14DC. */}
  return 1;
 }

 if(board_ui && !strcmp(scenario,"normal") && pc==0x8d18 && pose_preview && requested_activity!=255){unsigned pose=requested_activity;memory[0xff814]=0;mem_put_hi(0xff804,pose==1?100:pose==2?300:0);unsigned context=0xf0000|mem_get_hi(0xffcde);mem_put_hi(context+200,pose==3?mem_get_hi(0xff490):0);event("synthetic_pose_input",pc,pose);}
 if(board_ui && pc==0xdff4){event("firmware_factory_complete",pc,0);stop_reason="factory_complete_stop";return -1;}
 if(board_ui && pc==0xd241){sensor_refresh_paused=get_reg(RL78_Reg_HL)>>8;event("sensor_refresh_state",pc,sensor_refresh_paused);}
 if(live_debugger && pc==0xa9d){
  unsigned period=mem_get_hi(0xfff18)+1,duty=mem_get_hi(0xfff1a)+1,clock=fm_tau_hz(board_cpu_hz(),mem_get_hi(0xf01b6),mem_get_hi(0xf0190));
  printf("{\"event\":\"buzzer_pwm\",\"step\":%llu,\"period\":%u,\"duty_ticks\":%u,\"clock_hz\":%u,\"virtual_ms\":%llu}\n",steps,period,duty,clock,virtual_ms);
 }
 if(live_debugger && pc==0xad8)event("buzzer_off",pc,0);

 if(live_debugger && (pc==0x8255 || pc==0x82be)){
  printf("{\"event\":\"lcd_bus\",\"step\":%llu,\"pc\":%u,\"data\":%s,\"hex\":\"",steps,pc,pc==0x82be?"true":"false");
  for(unsigned i=0;i<lcd_count;i++)printf("%02x",lcd_bytes[i]);
  puts("\"}");lcd_count=0;
 }
 if(!strcmp(scenario,"boot") || !strcmp(scenario,"boot-timer"))return 0;
 /* Record original E4 return sites; never replace the firmware decision. */
 if(pc==0xbcfa || pc==0xbd1b || pc==0xbdd2 || pc==0xbe3c || pc==0xbe9d || pc==0xbed1 || pc==0xbef0)event("native_protocol_rejection",pc,0xe4);
 if(pc==0x6802){event("session_return",pc,get_reg(RL78_Reg_BC));if(get_reg(RL78_Reg_BC)!=0xda && !finish_session && strcmp(scenario,"normal")){stop_reason="session_return";return -1;}}
 if(finish_session && pc==0x851b){event("modeled_display_control",pc,get_reg(RL78_Reg_AX));return_from_hook();return 1;}
 if(finish_session && pc==0x183e && memory[0xff5c9]==3){event("erase_completed_reinitialization",pc,0);stop_reason="erase_completed_reinitialization";return -1;}
 if(finish_session && pc==0x6a6d){stop_reason="sync_finalization_wait";return -1;}
 if(pc==0x666c && board_ui && !strcmp(scenario,"normal") && rx_index>=rx_count){
  if(board_ir_wait_active){board_ir_wait_active=0;event("modeled_ir_receive_timeout_completed",pc,0);set_reg(RL78_Reg_BC,2);return_from_hook();return 1;}
  unsigned duration=stack_word(6);if(duration>3000)duration=3000;
  event("modeled_ir_receive_wait_ms",pc,duration);board_ir_wait_active=1;
  unsigned sp=get_reg(RL78_Reg_SP);set_reg(RL78_Reg_SP,(sp-4)&65535);mem_put_psi(0xf0000|((sp-4)&65535),pc);set_reg(RL78_Reg_AX,duration?duration:1);pc=0xe17;return 1;
 }
 if(pc==0x666c){
  unsigned pointer=0xf0000|get_reg(RL78_Reg_AX),capacity=stack_word(4);
  if(interactive){
   char line[4096];printf("{\"event\":\"ir_receive_wait\",\"step\":%llu,\"pc\":%u,\"address\":%u,\"value\":%u,\"timeout_units\":%u,\"byte_timeout_units\":%u}\n",steps,executing_pc,pointer,capacity,stack_word(6),stack_word(8));
   if(!fgets(line,sizeof line,stdin)){stop_reason="controller_closed";return -1;}
   line[strcspn(line,"\r\n")]=0;
   if(!strcmp(line,"timeout")){event("modeled_rx_timeout",pointer,capacity);set_reg(RL78_Reg_BC,2);}
   else{size_t len=strlen(line);if(len%2 || len/2>capacity){stop_reason="interactive_rx_invalid";return -1;}
    for(size_t i=0;i<len/2;i++){unsigned value;if(!isxdigit((unsigned char)line[2*i]) || !isxdigit((unsigned char)line[2*i+1]) || sscanf(line+2*i,"%2x",&value)!=1){stop_reason="interactive_rx_invalid";return -1;}mem_put_qi(pointer+i,value);}
    rx_index++;hex_event("injected_ir_receive",pointer,len/2);set_reg(RL78_Reg_BC,1);
   }
  }else if(rx_index<rx_count){
   unsigned n=rx_sizes[rx_index];if(n>capacity){event("rx_exceeds_capacity",pointer,n);stop_reason="rx_exceeds_capacity";return -1;}
   if(rx_status[rx_index]==2){rx_index++;event("modeled_rx_timeout",pointer,capacity);set_reg(RL78_Reg_BC,2);}
   else{mem_put_blk(pointer,rx_frames[rx_index++],n);hex_event("injected_ir_receive",pointer,n);set_reg(RL78_Reg_BC,1);}
  }else{event("modeled_rx_timeout",pointer,capacity);set_reg(RL78_Reg_BC,2);}
  return_from_hook();return 1;
 }
 if(pc==0x675d){unsigned pointer=0xf0000|get_reg(RL78_Reg_AX),n=stack_word(4);if(n>1024){stop_reason="tx_length_invalid";return -1;}hex_event("captured_ir_transmit",pointer,n);tx_count++;return_from_hook();return 1;}
 if(board_ui && pc==0x6540){
  unsigned op=get_reg(RL78_Reg_AX),reg=stack_word(4)&255,pointer=0xf0000|stack_word(6),n=stack_word(8);
  if(n>256 || op>1){stop_reason="pressure_bus_invalid";return -1;}
  /* Native write branch always sends one data byte; its length argument is 0. */
  if(op)n=1;
  for(unsigned i=0;i<n;i++){
   if(op)fm_pressure_write(&pressure,reg+i,mem_get_qi(pointer+i),board_us);
   else mem_put_qi(pointer+i,fm_pressure_read(&pressure,reg+i,board_us));
  }
  if(reg==0xd0 || reg==0xaa || reg==0xf6 || (reg==0xf4 && op))printf("{\"event\":\"pressure_bus\",\"register\":%u,\"write\":%u,\"length\":%u,\"pressure_pa\":%u,\"virtual_ms\":%llu}\n",reg,op,n,pressure.pascals,virtual_ms);
  if(reg==0xf6)printf("{\"event\":\"pressure_raw\",\"command\":%u,\"first\":%u,\"second\":%u,\"third\":%u}\n",pressure.command,mem_get_qi(pointer),n>1?mem_get_qi(pointer+1):0,n>2?mem_get_qi(pointer+2):0);
  set_reg(RL78_Reg_BC,0);return_from_hook();return 1;
 }
 if((pc==0xe17 && !board_ui) || pc==0x6cb2){event("modeled_timer_wait",pc,get_reg(RL78_Reg_AX));return_from_hook();return 1;}
 if(pc==0xce0){event("modeled_watchdog",pc,0);return_from_hook();return 1;}
 if(eeprom_enabled && pc==0x570f){
  unsigned operation=get_reg(RL78_Reg_AX),address_pointer=0xf0000|stack_word(4),data_pointer=0xf0000|stack_word(6),n=stack_word(8);
  unsigned offset=((unsigned)mem_get_qi(address_pointer)<<8)|mem_get_qi(address_pointer+1);
  if(operation>2 || offset+n>sizeof virtual_eeprom){event("virtual_eeprom_invalid",offset,n);stop_reason="virtual_eeprom_invalid";return -1;}
  if(operation){for(unsigned i=0;i<n;i++)virtual_eeprom[offset+i]=mem_get_qi(data_pointer+i);eeprom_writes++;event("virtual_eeprom_write",offset,n);}
  else{mem_put_blk(data_pointer,virtual_eeprom+offset,n);eeprom_reads++;event("virtual_eeprom_read",offset,n);}
  set_reg(RL78_Reg_BC,0);return_from_hook();return 1;
 }
 if(pc==0x3f57 && !eeprom_enabled){unsigned id=get_reg(RL78_Reg_AX),pointer=0xf0000|stack_word(4);event("modeled_storage_read",id,pointer);if(id!=0x98){stop_reason="unmodeled_storage_read";return -1;}mem_put_qi(pointer,storage_98);set_reg(RL78_Reg_BC,1);return_from_hook();return 1;}
 if((pc==0xd20e || (pc==0xd143 && board_ui)) && live_debugger){if(!debugger_active){event(pc==0xd20e?"live_sensor_entry":"factory_entry",pc,get_reg(RL78_Reg_AX));debugger_active=1;debugger_budget=0;return 1;}return 0;}
 if(pc==0xd20e || pc==0xd143 || (pc==0x3d11 && !eeprom_enabled)){event(pc==0xd20e?"live_sensor_entry":pc==0xd143?"factory_entry":"storage_write_entry",pc,get_reg(RL78_Reg_AX));stop_reason=pc==0xd20e?"live_sensor_entry":pc==0xd143?"factory_entry":"storage_write_entry";return -1;}
 return 0;
}
static void usage(const char *app){fprintf(stderr,"usage: %s --firmware PATH [--scenario boot|boot-timer|normal|buzzer|connection|session|debug-dispatch|seeded-debug-session|temperature-display|altitude-display] [--rx HEX | --rx-timeout ...] [--interactive] [--finish-session] [--debugger] [--board-ui] [--watch-prerequisites] [--accel-trace CSV] [--storage-98 N] [--eeprom-in PATH] [--eeprom-out PATH] [--subcommand N] [--max-steps N] [--trace PATH] [--instructions] [--write ADDR:VALUE]\n",app);exit(2);}
int main(int argc,char **argv){
 fm_pressure_init(&pressure,101325);
 setvbuf(stdout,NULL,_IOLBF,0);
 const char *firmware=NULL,*trace_path=NULL,*eeprom_in=NULL;unsigned subcommand=0xf2,writes[64][2],nwrites=0;
 for(int i=1;i<argc;i++){
  if(!strcmp(argv[i],"--keep-display-awake")){keep_display_awake=1;continue;}
  if(!strcmp(argv[i],"--commit-steps")){commit_imported_steps=1;continue;}
  if(!strcmp(argv[i],"--board-ui")){board_ui=1;continue;}
  if(!strcmp(argv[i],"--debugger")){live_debugger=1;continue;}
  if(!strcmp(argv[i],"--finish-session")){finish_session=1;continue;}
  if(!strcmp(argv[i],"--interactive")){interactive=1;continue;}
  if(!strcmp(argv[i],"--watch-prerequisites")){watch_prerequisites=1;continue;}
  if(!strcmp(argv[i],"--rx-timeout")){if(rx_count>=64)usage(argv[0]);rx_status[rx_count++]=2;continue;}
  if(!strcmp(argv[i],"--instructions")){instruction_trace=1;continue;}
  if(i+1==argc)usage(argv[0]);
  const char *key=argv[i++],*value=argv[i];
  if(!strcmp(key,"--firmware"))firmware=value;
  else if(!strcmp(key,"--eeprom-in"))eeprom_in=value;
  else if(!strcmp(key,"--eeprom-out"))eeprom_output_path=value;
  else if(!strcmp(key,"--met-probe")){met_probe_count=(unsigned)strtoul(value,NULL,10);if(met_probe_count>1440)usage(argv[0]);}
  else if(!strcmp(key,"--pressure-pa")){char *end;unsigned long pa=strtoul(value,&end,10);if(*end || pa<30000 || pa>110000)usage(argv[0]);fm_pressure_init(&pressure,pa);}
  else if(!strcmp(key,"--accel-trace"))load_accel_trace(value);
  else if(!strcmp(key,"--motion")){motion_enabled=1;if(!strcmp(value,"stationary"))motion_mode=0;else if(!strcmp(value,"walk"))motion_mode=1;else if(!strcmp(value,"run"))motion_mode=2;else usage(argv[0]);}
  else if(!strcmp(key,"--steps")){char *end;unsigned long count=strtoul(value,&end,10);if(*end || count>99999999)usage(argv[0]);imported_steps=count;have_imported_steps=1;}
  else if(!strcmp(key,"--clock")){unsigned y,mo,d,h,mi,se;if(sscanf(value,"%u-%u-%uT%u:%u:%u",&y,&mo,&d,&h,&mi,&se)!=6 || y<2000 || y>2099 || mo<1 || mo>12 || d<1 || d>31 || h>23 || mi>59 || se>59)usage(argv[0]);clock_enabled=1;clock_initial[0]=y-2000;clock_initial[1]=mo;clock_initial[2]=d;clock_initial[3]=h;clock_initial[4]=mi;clock_initial[5]=se;}
  else if(!strcmp(key,"--scenario"))scenario=value;
  else if(!strcmp(key,"--max-steps"))limit=strtoull(value,0,0);
  else if(!strcmp(key,"--trace"))trace_path=value;
  else if(!strcmp(key,"--storage-98")){storage_98=strtoul(value,0,0);if(storage_98>255)usage(argv[0]);}
  else if(!strcmp(key,"--subcommand"))subcommand=strtoul(value,0,0);
  else if(!strcmp(key,"--write")){unsigned a,v;if(nwrites>=64 || sscanf(value,"%x:%x",&a,&v)!=2 || a<0xf0000 || a>=MEM_SIZE || v>255)usage(argv[0]);writes[nwrites][0]=a;writes[nwrites++][1]=v;}
  else if(!strcmp(key,"--rx")){size_t len=strlen(value);if(rx_count>=64 || len%2 || len>2048)usage(argv[0]);for(size_t j=0;j<len/2;j++){unsigned b;if(!isxdigit((unsigned char)value[2*j]) || !isxdigit((unsigned char)value[2*j+1]) || sscanf(value+2*j,"%2x",&b)!=1)usage(argv[0]);rx_frames[rx_count][j]=b;}rx_sizes[rx_count]=len/2;rx_status[rx_count++]=1;}
  else usage(argv[0]);
 }
 if(!firmware || !limit || (limit>100000000 && !board_ui))usage(argv[0]);
 if(trace_path){trace_file=fopen(trace_path,"w");if(!trace_file){perror(trace_path);return 2;}}
 init_cpu();timer_enabled=0;
 eeprom_enabled=eeprom_in || eeprom_output_path;memset(virtual_eeprom,0xff,sizeof virtual_eeprom);
 if(eeprom_in){FILE *ef=fopen(eeprom_in,"rb");if(!ef){perror(eeprom_in);return 2;}size_t count=fread(virtual_eeprom,1,sizeof virtual_eeprom,ef);int tail=fgetc(ef);fclose(ef);if(count!=sizeof virtual_eeprom || tail!=EOF){fprintf(stderr,"Virtual EEPROM must be exactly 65536 bytes\n");return 2;}}
 FILE *f=fopen(firmware,"rb");if(!f){perror(firmware);return 2;}size_t n=fread(memory,1,0x10000,f);int extra=fgetc(f);fclose(f);if(n!=65536 || extra!=EOF){fprintf(stderr,"Expected 65536 firmware bytes\n");return 2;}
 if(!strcmp(scenario,"boot") || !strcmp(scenario,"boot-timer"))pc=memory[0]|memory[1]<<8;
 else{
  memcpy(memory+0xff100,memory+0xed46,0xefb2-0xed46); /* same initialized-data copy as reset startup */
  set_reg(RL78_Reg_SP,0xeffc);mem_put_psi(0xfeffc,0x1000);set_reg(RL78_Reg_HL,0xf020);
  memory[0xff212]=0x11;memory[0xff213]=0x22;
  if(!strcmp(scenario,"normal")){
   if(!live_debugger || !board_ui){fprintf(stderr,"normal requires --debugger --board-ui\n");return 2;}
   pc=0x1ae4;mem_put_psi(0xfeffc,NORMAL_RETURN_PC);set_reg(RL78_Reg_AX,0xf5e8);debugger_active=1;
   memory[0xff484]=43;memory[0xff809]=11; /* Native startup 1B4C/1B50 timer phases; focused boot fixture. */
   memory[0xff479]=18;memory[0xff20d]=255;memory[0xff492]=255;memory[0xff5dd]=1;
  }
  else if(!strcmp(scenario,"portrait-select")){
   if(subcommand!=0 && subcommand!=255)usage(argv[0]);
   /* Same record-D5 write used by original sync finalization at 6A40. */
   pc=0x3d11;set_reg(RL78_Reg_AX,0xd5);memory[0xffb08]=subcommand;
   mem_put_hi(0xff000,0xfb08);mem_put_hi(0xff002,0);
  }
  else if(!strcmp(scenario,"record")){pc=0x3f57;set_reg(RL78_Reg_AX,subcommand);mem_put_hi(0xff000,0xf822);}
  /* Explicit post-sensor fixture: execute the untouched native temperature UI.
   * --subcommand is the signed Celsius-tenths input encoded as a 16-bit word.
   * Preference is read by native 3F57 from record 9E in the supplied EEPROM. */
  else if(!strcmp(scenario,"temperature-display")){pc=0x89b9;set_reg(RL78_Reg_AX,subcommand&65535);}
  else if(!strcmp(scenario,"altitude-display")){pc=0x8836;set_reg(RL78_Reg_AX,subcommand&65535);}
  else if(!strcmp(scenario,"connection"))pc=0xc966;
  else if(!strcmp(scenario,"session")){
   pc=0x67ff;
   if(finish_session){pc=0x67cd;memory[0xff5c8]=1;memory[0xff5dd]=1;memory[0xff479]=0x13;}
  }
  else if(!strcmp(scenario,"seeded-debug-session")){
   /* Deliberate unreachable-so-far precondition fixture, NOT a network-derived state. */
   pc=0xc873;set_reg(RL78_Reg_SP,0xeff8);mem_put_psi(0xfeff8,0x6802);
   memory[0xff210]=1;memory[0xffc4a]=0x33;memory[0xffc4b]=2;
   memory[0xffc4d]=3;memory[0xffc52]=0xff;mem_put_hi(0xffc5c,600);
  }
  else if(!strcmp(scenario,"buzzer")){pc=0x9ef;set_reg(RL78_Reg_AX,subcommand);mem_put_hi(0xffed8,0);mem_put_hi(0xfeffc+4,128);live_debugger=1;}
  else if(!strcmp(scenario,"debug-dispatch")){pc=0xd0f9;memory[0xffb08]=subcommand;}
  else usage(argv[0]);
 }
 if(board_ui){
  /* Focused post-startup board context: no debug role/status flags seeded. */
  mem_put_hi(0xffcde,0xf5e8);memory[0xf00a8]=memory[0xc2]&7; /* Reset HOCO divider; ROM8FA later writes2. */
  memory[0xfffa4]=0;memory[0xfffa1]=0x80;memory[0xf00f3]=0;memory[0xfff9d]=9; /* Native B18: 0.5s RTC sync edge. */
  mem_put_hi(0xf01b6,2);mem_put_hi(0xfff6c,1999); /* Native96D boot combination. */
  accel_regs[0x0f]=0x33;accel_regs[0x27]=8;
 }
 if(live_debugger){memory[0xfff02]=255;memory[0xfff0e]=255;}
 for(unsigned i=0;i<nwrites;i++)memory[writes[i][0]]=writes[i][1];
 printf("{\"event\":\"start\",\"scenario\":\"%s\",\"pc\":%u,\"physical_ir\":false,\"timer_model\":%s}\n",scenario,pc,!strcmp(scenario,"boot-timer")?"true":"false");
 started=1;
 if(keep_display_awake)event("host_keep_display_awake",0xff81e,1);
 int result=setjmp(decode_jmp_buf);
 if(result)stop_reason="cpu_trap";
 else for(steps=0;steps<limit;steps++){
  executing_pc=pc;if(pc<65536)hits[pc]++;
  if(ram_payload_active==1 && pc==HELLO_HALT){
   ram_payload_active=2;debugger_budget=0;tick_mode=0;
   printf("{\"event\":\"ram_payload_complete\",\"pc\":%u,\"loader\":\"offline-debugger\",\"ir_execution_proven\":false}\n",pc);
  }

  if(debugger_active && !debugger_budget && debugger_command()<0)break;
  if(debugger_active && debugger_budget)debugger_budget--;
  if(tau6_running && pc==0x3f6)tau6_running=0;
  if(!ram_payload_active && board_ui && !strcmp(scenario,"normal") && tau6_due_us && board_us>=tau6_due_us && !tau6_running && !(memory[0xfffe6]&0x40) && (get_reg(RL78_Reg_PSW)&RL78_PSW_IE)){
   uint64_t period=board_tau_period(6);if(!period){stop_reason="unsupported_timer_clock";break;}
   tau6_due_us+=period;tau6_running=1;memory[0xfffe2]&=~0x40;
   event("native_tau06_interrupt",0x46,0);board_interrupt(0x46);
  }
  if(interval_running && pc==0x382)interval_running=0;
  if(!ram_payload_active && board_ui && !strcmp(scenario,"normal") && interval_ready && !interval_running && interval_due_us && board_us>=interval_due_us && (mem_get_hi(0xfff90)&0x8000) && !(memory[0xfffe7]&4) && (get_reg(RL78_Reg_PSW)&RL78_PSW_IE)){
   uint64_t period=fm_interval_us(mem_get_hi(0xfff90),memory[0xf00f3]);
   if(period){interval_due_us+=period;interval_running=1;interval_count++;memory[0xfffe3]&=~4;
    event("native_interval_interrupt",0x38,interval_count);board_interrupt(0x38);}
  }
  if(board_ui && board_ir_wait_active && pc==0xe20 && virtual_ms && virtual_ms%5==0 && ir_last_tick_irq!=virtual_ms && (get_reg(RL78_Reg_PSW)&RL78_PSW_IE)){
   /* TDR01=39999, assumed 8 MHz: nominal 5 ms. Execute the actual ISR,
    * never fabricate the connection-deadline completion flag. */
   ir_last_tick_irq=virtual_ms;unsigned psw=get_reg(RL78_Reg_PSW),sp=get_reg(RL78_Reg_SP);event("native_ir_deadline_interrupt",0x48,mem_get_hi(0x48));
   set_reg(RL78_Reg_SP,(sp-4)&65535);mem_put_psi(0xf0000|((sp-4)&65535),pc);mem_put_qi(0xf0000|((sp-1)&65535),psw);set_reg(RL78_Reg_PSW,psw&~RL78_PSW_IE);pc=mem_get_hi(0x48);
  }
  if(board_ui && ((pc==0xe20 && mem_get_hi(0xff5da)>0) || (!strcmp(scenario,"normal") && ((pc==0x67ee && !memory[0xff5dd]) || (pc==0x6a6d && !(memory[0xfffe3]&2))))) && (get_reg(RL78_Reg_PSW)&RL78_PSW_IE)){
   if(debugger_active && tick_mode && virtual_ms>=tick_target){debugger_budget=0;continue;}
   /* Tick-driven native ISR. Host time and modeled SPI transfers are not cycle-accurate. */
   unsigned psw=get_reg(RL78_Reg_PSW),sp=get_reg(RL78_Reg_SP);
   uint64_t elapsed=board_tau_period(6);
   if(!elapsed){stop_reason="unsupported_timer_clock";break;}
   if(!strcmp(scenario,"normal")){
    uint64_t target=board_next_event();
    if(tick_mode && target>tick_target*1000)target=tick_target*1000;
    if(target>board_us)board_advance(target-board_us);
    continue; /* Pending hardware interrupts are dispatched above. */
   }
   board_advance(elapsed);timer_events++;
   set_reg(RL78_Reg_SP,(sp-4)&65535);mem_put_psi(0xf0000|((sp-4)&65535),pc);mem_put_qi(0xf0000|((sp-1)&65535),psw);
   set_reg(RL78_Reg_PSW,psw&~RL78_PSW_IE);pc=mem_get_hi(0x46);
  }
  /* Opt-in event model: execute the real timer ISR at its ROM vector.
   * No guessed real-time rate, no RAM completion flag fabricated. */
  if(!strcmp(scenario,"boot-timer") && pc==0xe20 && mem_get_hi(0xff5da) && (get_reg(RL78_Reg_PSW)&RL78_PSW_IE)){
   if(timer_events>=32){stop_reason="timer_event_budget";break;}
   unsigned psw=get_reg(RL78_Reg_PSW),sp=get_reg(RL78_Reg_SP);
   event("synthetic_timer_interrupt",0x46,mem_get_hi(0x46));timer_events++;
   set_reg(RL78_Reg_SP,(sp-4)&65535);mem_put_psi(0xf0000|((sp-4)&65535),pc);mem_put_qi(0xf0000|((sp-1)&65535),psw);
   set_reg(RL78_Reg_PSW,psw&~RL78_PSW_IE);pc=mem_get_hi(0x46);
  }
  if(!strcmp(scenario,"boot-timer") && pc==0xe25){timer_wait_completions++;event("timer_wait_completed_by_firmware",pc,timer_wait_completions);}
  if(strcmp(scenario,"boot") && strcmp(scenario,"boot-timer") && strcmp(scenario,"normal") && strcmp(scenario,"record") && pc==0x1000){stop_reason="returned";break;}
  if(trace_file && instruction_trace)fprintf(trace_file,"{\"event\":\"step\",\"step\":%llu,\"pc\":%u,\"ax\":%u,\"bc\":%u,\"de\":%u,\"hl\":%u,\"psw\":%u,\"sp\":%u}\n",steps,pc,get_reg(RL78_Reg_AX),get_reg(RL78_Reg_BC),get_reg(RL78_Reg_DE),get_reg(RL78_Reg_HL),get_reg(RL78_Reg_PSW),get_reg(RL78_Reg_SP));
  int hooked=hardware_hook();if(hooked<0)break;if(hooked)continue;
  result=decode_opcode();if(!RL78_STEPPED(result)){stop_reason="cpu_stop";break;}
 }
 printf("{\"event\":\"summary\",\"stop\":\"%s\",\"steps\":%llu,\"pc\":%u,\"result\":%d,\"rx_consumed\":%u,\"tx_count\":%u,\"eeprom_reads\":%u,\"eeprom_writes\":%u,\"timer_interrupts\":%u,\"timer_wait_completions\":%u,\"connected\":%u,\"connection_id\":%u,\"role\":%u,\"app_state\":%u,\"session_status\":%u,\"payload_first\":%u,\"bc\":%u,\"hot\":[",stop_reason,steps,pc,result,rx_index,tx_count,eeprom_reads,eeprom_writes,timer_events,timer_wait_completions,memory[0xff210],memory[0xffc4a],memory[0xffc4b],memory[0xff5c9],memory[0xffc49],memory[0xffb08],get_reg(RL78_Reg_BC));
 for(int i=0;i<10;i++){unsigned best=0;for(unsigned j=0;j<65536;j++)if(hits[j]>hits[best])best=j;printf("%s{\"pc\":%u,\"hits\":%u}",i?",":"",best,hits[best]);hits[best]=0;}
 puts("]}");
 if(eeprom_output_path){FILE *ef=fopen(eeprom_output_path,"wb");if(!ef){perror(eeprom_output_path);return 2;}if(fwrite(virtual_eeprom,1,sizeof virtual_eeprom,ef)!=sizeof virtual_eeprom){fclose(ef);return 2;}fclose(ef);}
 if(trace_file)fclose(trace_file);
 return 0;
}
