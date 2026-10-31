/* Deterministic BMP085-compatible register peripheral. GPL-3.0-or-later.
 * Calibration: Bosch's published compensation example, not a personal sensor.
 * Models pressure, not location; default 101325 Pa and approximately 15 C. */
#ifndef FM_PRESSURE_MODEL_H
#define FM_PRESSURE_MODEL_H
#include <stdint.h>
#include <string.h>
typedef struct {uint8_t regs[256],command;uint64_t ready_us;uint32_t pascals;int temperature_tenths_c;unsigned conversions;} FmPressure;
static inline int32_t fm_pressure_temperature_b5(uint32_t ut){
 int64_t x1=(((int64_t)ut-23153)*32757)>>15;
 return (int32_t)(x1+(-8711LL*2048)/(x1+2868));
}
static inline uint32_t fm_pressure_raw_temperature(int tenths){
 if(tenths==150)return 27898; /* Preserve the published Bosch reference vector. */
 uint32_t lo=23000,hi=40000;
 while(lo<hi){uint32_t mid=lo+(hi-lo)/2;if(((fm_pressure_temperature_b5(mid)+8)>>4)<tenths)lo=mid+1;else hi=mid;}
 return lo;
}
static inline int32_t fm_pressure_compensate_at(uint32_t up,unsigned oss,uint32_t ut){
 int64_t x1=(((int64_t)ut-23153)*32757)>>15;
 int64_t x2=(-8711LL*2048)/(x1+2868),b6=x1+x2-4000;
 x1=(4*((b6*b6)>>12))>>11;x2=(-72*b6)>>11;
 int64_t b3=(((408*4+x1+x2)*(1LL<<oss))+2)/4;
 x1=(-14383*b6)>>13;x2=(6190*((b6*b6)>>12))>>16;
 uint64_t b4=(32741ULL*(uint64_t)(((x1+x2+2)>>2)+32768))>>15;
 int64_t b7=((int64_t)up-b3)*(50000>>oss),p=(b7*2)/(int64_t)b4;
 x1=(p>>8)*(p>>8);x1=(x1*3038)>>16;x2=(-7357*p)>>16;
 return (int32_t)(p+((x1+x2+3791)>>4));
}
static inline int32_t fm_pressure_compensate(uint32_t up,unsigned oss){return fm_pressure_compensate_at(up,oss,27898);}
static inline void fm_pressure_environment(FmPressure *s,uint32_t pa,int tenths){
 s->pascals=pa<30000?30000:pa>110000?110000:pa;
 s->temperature_tenths_c=tenths < -400?-400:tenths>850?850:tenths;
}
static inline void fm_pressure_init(FmPressure *s,uint32_t pa){
 static const int32_t calibration[11]={408,-72,-14383,32741,32757,23153,6190,4,-32768,-8711,2868};
 memset(s,0,sizeof *s);s->pascals=pa;s->temperature_tenths_c=150;s->regs[0xd0]=0x55;
 for(unsigned i=0;i<11;i++){uint16_t v=(uint16_t)calibration[i];s->regs[0xaa+2*i]=v>>8;s->regs[0xab+2*i]=v;}
}
static inline void fm_pressure_update(FmPressure *s,uint64_t now){
 if(!s->ready_us || now<s->ready_us)return;
 unsigned oss=s->command>>6;uint32_t value,ut=fm_pressure_raw_temperature(s->temperature_tenths_c);
 if((s->command&0x3f)==0x2e)value=ut<<8;
 else{
  uint32_t lo=1,hi=65535u<<oss;
  while(lo<hi){uint32_t mid=lo+(hi-lo)/2;if(fm_pressure_compensate_at(mid,oss,ut)<(int32_t)s->pascals)lo=mid+1;else hi=mid;}
  value=lo<<(8-oss);
 }
 s->regs[0xf6]=value>>16;s->regs[0xf7]=value>>8;s->regs[0xf8]=value;
 s->regs[0xf4]&=~0x20;s->ready_us=0;s->conversions++;
}
static inline void fm_pressure_write(FmPressure *s,unsigned reg,uint8_t v,uint64_t now){
 fm_pressure_update(s,now);
 if(reg==0xe0 && v==0xb6){uint32_t pa=s->pascals;int t=s->temperature_tenths_c;fm_pressure_init(s,pa);s->temperature_tenths_c=t;return;}
 if(reg!=0xf4 || ((v&0x3f)!=0x2e && (v&0x3f)!=0x34))return;
 static const unsigned delay[4]={4500,7500,13500,25500};
 s->command=v;s->regs[0xf4]=v|0x20;s->ready_us=now+((v&0x3f)==0x2e?4500:delay[v>>6]);
}
static inline uint8_t fm_pressure_read(FmPressure *s,unsigned reg,uint64_t now){fm_pressure_update(s,now);return s->regs[reg&255];}
#endif
