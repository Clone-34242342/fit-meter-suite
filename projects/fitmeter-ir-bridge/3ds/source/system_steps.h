#ifndef FM_SYSTEM_STEPS_H
#define FM_SYSTEM_STEPS_H
#include <stdint.h>
#include <stddef.h>
#define FM_METER_STEP_MAX 65529u
#define FM_DAY_MS UINT64_C(86400000)
#define FM_EPOCH_2000_MS UINT64_C(3155673600000)
typedef struct {uint32_t day,total,meter_total,lifetime;uint16_t hours[24];int32_t result;unsigned valid,enabled,clamped,activity_minutes,activity_day;} FmSystemSteps;
static inline uint32_t fm_step_sum(const uint16_t hours[24]){uint32_t n=0;for(unsigned i=0;i<24;i++)n+=hours[i];return n;}
static inline uint32_t fm_step_limit(uint32_t n){return n>FM_METER_STEP_MAX?FM_METER_STEP_MAX:n;}
int32_t fm_system_steps_init(void);
void fm_system_steps_exit(void);
int fm_system_steps_read(uint32_t *day,uint32_t *count,int force);
const FmSystemSteps *fm_system_steps_state(void);
void fm_system_steps_applied(uint32_t count);
void fm_system_steps_activity_applied(uint32_t,unsigned);
void fm_system_steps_json(char *,size_t);
#endif
