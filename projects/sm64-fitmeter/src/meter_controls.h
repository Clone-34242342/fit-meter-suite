#ifndef FM_METER_CONTROLS_H
#define FM_METER_CONTROLS_H
#include <math.h>
#include <stdint.h>
typedef struct {unsigned active,previous_l,pending_toggle,buttons,toggle_guard;} FmMeterControls;
static inline int fm_meter_hit(float x,float y,float w,float h,float aspect){
 if(w<=0 || h<=0 || aspect<=0)return 0;
 float vh=fminf(h,w/aspect),vw=vh*aspect,s=vh/240.f,ox=(w-vw)/2,oy=(h-vh)/2;
 return x>=ox+vw-56*s && x<ox+vw-8*s && y>=oy+196*s && y<oy+228*s;
}
static inline int fm_meter_control_step(FmMeterControls *s,unsigned raw,unsigned lmask,unsigned left,unsigned middle,unsigned right,unsigned keyboard,unsigned focused){
 unsigned held=lmask && (raw&lmask)==lmask;
 unsigned edge=held && !s->previous_l;s->previous_l=held;
 if(!focused){s->active=0;s->pending_toggle=0;s->buttons=0;s->toggle_guard=0;return 0;}
 unsigned toggle=edge || s->pending_toggle;s->pending_toggle=0;
 if(toggle){s->active=!s->active;if(edge)s->toggle_guard=1;}
 if(!(raw&lmask))s->toggle_guard=0;
 s->buttons=s->active && !s->toggle_guard?((raw&left?1:0)|(raw&middle?2:0)|(raw&right?4:0)|keyboard):0;
 return s->active || toggle || s->toggle_guard;
}
#endif
