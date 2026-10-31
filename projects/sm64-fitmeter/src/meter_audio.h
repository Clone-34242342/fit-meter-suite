#ifndef FM_METER_AUDIO_H
#define FM_METER_AUDIO_H
#include <math.h>
static inline void fm_meter_audio_gains(const float source[3],const float camera[3],const float focus[3],float volume,float *left,float *right){
 float dx=source[0]-camera[0],dy=source[1]-camera[1],dz=source[2]-camera[2];
 float distance=sqrtf(dx*dx+dy*dy+dz*dz),fx=focus[0]-camera[0],fz=focus[2]-camera[2];
 float norm=sqrtf(fx*fx+fz*fz)*sqrtf(dx*dx+dz*dz),pan=norm>1e-5f?(-fz*dx+fx*dz)/norm:0;
 pan=fmaxf(-1,fminf(1,pan));float gain=2.5f*volume/(1+distance*distance/160000.f);
 *left=gain*sqrtf((1-pan)*.5f);*right=gain*sqrtf((1+pan)*.5f);
}
static inline short fm_meter_mix_sample(int base,float addition){
 int sum=base+(int)addition;return (short)(sum>32767?32767:sum < -32768?-32768:sum);
}
#endif
