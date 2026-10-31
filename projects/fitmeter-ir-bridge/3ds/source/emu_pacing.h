#ifndef FM_EMU_PACING_H
#define FM_EMU_PACING_H
#include <stdint.h>
#define FM_SPEED_COUNT 5
static const unsigned fm_speed_numerator[FM_SPEED_COUNT]={1,1,1,1,2};
static const unsigned fm_speed_denominator[FM_SPEED_COUNT]={4,3,2,1,1};
static const char *const fm_speed_labels[FM_SPEED_COUNT]={"1/4x","1/3x","1/2x","1x","2x"};
static inline unsigned fm_effective_speed(unsigned selected,int ir_active){return ir_active?3:selected;}
typedef struct {uint64_t ticks,ms;unsigned speed;} FmEmuPacer;
static inline void fm_pacer_anchor(FmEmuPacer *p,unsigned speed,uint64_t ms,uint64_t ticks){p->speed=speed;p->ms=ms;p->ticks=ticks;}
static inline uint64_t fm_pacer_due(const FmEmuPacer *p,uint64_t ms,uint64_t hz){return p->ticks+(ms-p->ms)*hz*fm_speed_denominator[p->speed]/(1000ULL*fm_speed_numerator[p->speed]);}
#endif
