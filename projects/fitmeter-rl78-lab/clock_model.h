/* RL78/G13 clock/interval formulae: R01UH0146 Rev3.80, chapters5,6,8.
 * External main-clock mode and fIL calibration are intentionally unsupported. */
#ifndef FITMETER_RL78_CLOCK_MODEL_H
#define FITMETER_RL78_CLOCK_MODEL_H
#include <stdint.h>
static inline uint32_t fm_hoco_hz(unsigned option,unsigned divider){
 if(divider>5 || (!(option&8) && divider>3))return 0;
 return (option&8?32000000u:24000000u)>>divider;
}
static inline uint32_t fm_cpu_hz(unsigned option,unsigned divider,unsigned ckc){
 if(ckc&0x40)return 32768;
 if(ckc&0x10)return 0;
 return fm_hoco_hz(option,divider);
}
static inline uint32_t fm_tau_hz(uint32_t cpu,unsigned tps,unsigned tmr){
 unsigned selector=(tmr>>14)&3;
 if(selector>1)return 0; /* Fit Meter channels00,06,07 use CKm0/CKm1. */
 return cpu>>((tps>>(selector*4))&15);
}
static inline uint64_t fm_timer_us(uint32_t clock,unsigned reload){
 return clock?((uint64_t)(reload+1)*1000000u+clock/2)/clock:0;
}
static inline uint64_t fm_interval_us(unsigned itmc,unsigned osmc){
 if(!(itmc&0x8000) || (osmc&0x10))return 0;
 return fm_timer_us(32768,itmc&0xfff);
}
#endif
