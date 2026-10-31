#include <assert.h>
#include "../3ds/source/rl78/clock_model.h"
int main(void){
 assert(fm_hoco_hz(0xaa,2)==8000000);
 assert(fm_hoco_hz(0xaa,3)==4000000);
 assert(fm_hoco_hz(0xaa,5)==1000000);
 assert(fm_cpu_hz(0xaa,2,0xc0)==32768);
 assert(!fm_cpu_hz(0xaa,2,0x10));
 assert(fm_tau_hz(8000000,2,0)==2000000);
 assert(fm_timer_us(fm_tau_hz(8000000,2,0),1999)==1000);
 assert(fm_timer_us(fm_tau_hz(8000000,0,0),7999)==1000);
 assert(fm_timer_us(8000000,39999)==5000);
 assert(fm_interval_us(0x81ff,0)==15625);
 assert(!fm_interval_us(0x01ff,0));
 assert(!fm_interval_us(0x81ff,0x10));
 return 0;
}
