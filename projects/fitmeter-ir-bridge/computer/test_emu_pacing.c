#include <assert.h>
#include "../3ds/source/emu_pacing.h"
int main(void){
 FmEmuPacer p;
 for(unsigned i=0;i<FM_SPEED_COUNT;i++){assert(fm_effective_speed(i,1)==3);assert(fm_effective_speed(i,0)==i);}
 const unsigned expected[]={4000,3000,2000,1000,500};
 for(unsigned i=0;i<FM_SPEED_COUNT;i++){
  fm_pacer_anchor(&p,i,1000000,9000000);
  assert(fm_pacer_due(&p,1000000,1000)==9000000);
  assert(fm_pacer_due(&p,1001000,1000)==9000000+expected[i]);
 }
 /* Reanchor at the moment of a speed change, without changing virtual time
  * or trying to catch up all elapsed time at the new speed. */
 fm_pacer_anchor(&p,0,1000000,12340000);
 fm_pacer_anchor(&p,3,1000010,12340040);
 assert(fm_pacer_due(&p,1000020,1000)==12340050);
 fm_pacer_anchor(&p,4,1000020,12340050);
 assert(fm_pacer_due(&p,1000040,1000)==12340060);
 return 0;
}
