#include <assert.h>
#include "meter_controls.h"
#include "meter_audio.h"
int main(void){
 FmMeterControls s={0};
 assert(!fm_meter_control_step(&s,4,1,4,8,16,0,1));
 fm_meter_control_step(&s,1,1,4,8,16,0,1);assert(s.active && !s.buttons);
 fm_meter_control_step(&s,0,1,4,8,16,0,1);
 fm_meter_control_step(&s,4,1,4,8,16,0,1);assert(s.buttons==1);
 fm_meter_control_step(&s,8,1,4,8,16,0,1);assert(s.buttons==2);
 fm_meter_control_step(&s,16,1,4,8,16,0,1);assert(s.buttons==4);
 fm_meter_control_step(&s,2,1,4,8,16,0,1);assert(s.active && !s.buttons); /* R is not a meter button. */
 fm_meter_control_step(&s,1,1,4,8,16,0,1);assert(!s.active && !s.buttons);
 fm_meter_control_step(&s,0,1,4,8,16,0,1);s.pending_toggle=1;
 fm_meter_control_step(&s,0,1,4,8,16,7,1);assert(s.active && s.buttons==7);
 fm_meter_control_step(&s,8,1,4,8,16,0,0);assert(!s.active && !s.buttons);
 assert(fm_meter_hit(280,210,320,240,4.f/3));assert(!fm_meter_hit(200,210,320,240,4.f/3));
 assert(fm_meter_hit(1160,620,1280,720,16.f/9));assert(!fm_meter_hit(100,100,1280,720,16.f/9));
 assert(fm_meter_hit(580,480,640,600,4.f/3)); /* letterboxed 640x480 at vertical offset 60 */
 float camera[3]={0,0,0},focus[3]={0,0,-1},near[3]={0,0,-100},far[3]={0,0,-2000},right_source[3]={100,0,-100};
 float l0,r0,l1,r1;fm_meter_audio_gains(near,camera,focus,1,&l0,&r0);fm_meter_audio_gains(far,camera,focus,1,&l1,&r1);
 assert(fabsf(l0-r0)<.0001f && l1<l0/10 && r1<r0/10);
 fm_meter_audio_gains(right_source,camera,focus,1,&l1,&r1);assert(r1>l1);
 assert(fm_meter_mix_sample(32000,2000)==32767 && fm_meter_mix_sample(-32000,-2000)==-32768);
 return 0;
}
