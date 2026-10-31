#include <assert.h>
#include <stdio.h>
#include "rl78/pressure_model.h"
int main(void){
 assert(fm_pressure_compensate(23843,0)==69964);
 FmPressure s;fm_pressure_init(&s,101325);
 assert(fm_pressure_read(&s,0xd0,0)==0x55);
 assert(fm_pressure_read(&s,0xaa,0)==1 && fm_pressure_read(&s,0xab,0)==0x98);
 fm_pressure_write(&s,0xf4,0x2e,100);assert(fm_pressure_read(&s,0xf4,4599)&0x20);
 assert(!(fm_pressure_read(&s,0xf4,4600)&0x20));assert(s.regs[0xf6]==0x6c && s.regs[0xf7]==0xfa);
 for(unsigned oss=0;oss<4;oss++){
  fm_pressure_write(&s,0xf4,0x34+(oss<<6),10000);assert(fm_pressure_read(&s,0xf4,10001)&0x20);
  fm_pressure_update(&s,40000);assert(!s.ready_us);
  unsigned up=((unsigned)s.regs[0xf6]<<16)|((unsigned)s.regs[0xf7]<<8)|s.regs[0xf8];
  int value=fm_pressure_compensate(up>>(8-oss),oss);assert(value>=101325 && value<=101329);
 }
 fm_pressure_write(&s,0xe0,0xb6,50000);assert(s.pascals==101325 && !s.ready_us && s.regs[0xd0]==0x55);
 puts("BMP pressure: Bosch vector, ID, calibration, temperature, busy time, four oversampling settings, reset passed");
}
