/* Port regression driver: virtual button input and timeout-only IR; no hardware. */
#include <stdio.h>
#include <stdint.h>
#include <stdarg.h>
#include <string.h>
#include <stdlib.h>
#include "emu_runtime.h"
static unsigned long long now;static unsigned lcd,tone,tx,rx;
int emu_engine_printf(const char *fmt,...){va_list a;va_start(a,fmt);int n=vprintf(fmt,a);va_end(a);return n;}
int emu_engine_puts(const char *s){return puts(s);}
int emu_engine_yield(uint64_t ms,unsigned pc,uint64_t steps){now=ms;return ms<(getenv("FM_TIMING_ONLY")?65000:12000) && steps<50000000;}
void emu_engine_ir_mode(int enabled,uint64_t ms){printf("{\"event\":\"ir_clock\",\"enabled\":%d,\"virtual_ms\":%llu}\n",enabled,(unsigned long long)ms);}
unsigned emu_engine_buttons(void){if(getenv("FM_RESTORE_ONLY"))return 0;if(getenv("FM_PRESSURE_TEST")){if(now>=100 && now<1500)return 2;return now>=2000 && now<10000 && now%1000<200?4:0;}return !getenv("FM_TIMING_ONLY") && now>=100 && now<3400?2:0;}
void emu_engine_lcd(int data,const unsigned char *p,unsigned n){if(data)lcd+=n;printf("{\"event\":\"lcd_bus\",\"data\":%s,\"hex\":\"",data?"true":"false");for(unsigned i=0;i<n;i++)printf("%02x",p[i]);puts("\"}");}
void emu_engine_tone(unsigned p,unsigned d,unsigned hz){if(p)tone++;printf("{\"event\":\"audio_callback\",\"period\":%u,\"duty\":%u,\"clock_hz\":%u}\n",p,d,hz);}
void emu_engine_activity_applied(uint32_t day,unsigned minutes){(void)day;(void)minutes;}
int emu_engine_step_hours(uint32_t *day,uint16_t *hours,unsigned *minute){
 const char *v=getenv("FM_SYSTEM_HOURS");if(!v)return 0;
 *day=1;*minute=getenv("FM_HISTORY_MINUTE")?(unsigned)strtoul(getenv("FM_HISTORY_MINUTE"),NULL,10):120;memset(hours,0,48);hours[0]=600;hours[1]=!strcmp(v,"zero")?0:!strcmp(v,"change")?2400:3000;return 1;
}
int emu_engine_system_steps(uint32_t *day,uint32_t *n,int force){(void)force;const char *v=getenv("FM_SYSTEM_STEPS");if(!v)return 0;*day=1;*n=(uint32_t)strtoul(v,NULL,10);return 1;}
void emu_engine_steps_applied(uint32_t day,uint32_t before,uint32_t n){printf("{\"event\":\"system_steps_applied\",\"day\":%u,\"before\":%u,\"steps\":%u}\n",day,before,n);}
int emu_engine_transmit(const uint8_t *p,unsigned n){tx++;return getenv("FM_FAIL_TX")?-1:0;}
int emu_engine_receive(uint8_t *p,unsigned n,unsigned timeout,unsigned *waited){*waited=timeout;rx++;return 0;}
int emu_engine_cancelled(void){return getenv("FM_CANCEL_RX") && rx>1;}
int main(int argc,char **argv){int result=emu_engine_main(argc,argv);fprintf(stderr,"PORT SMOKE: time=%llu LCD=%u tones=%u TX=%u RX=%u result=%d\n",now,lcd,tone,tx,rx,result);if(getenv("FM_CANCEL_RX"))return result || !lcd || !rx;return result || now<12000 || !lcd || (!getenv("FM_TIMING_ONLY") && !getenv("FM_PRESSURE_TEST") && ((!tone && !getenv("FM_FACTORY")) || !tx || !rx));}
