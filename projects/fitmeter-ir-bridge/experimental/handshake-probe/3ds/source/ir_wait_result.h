#ifndef FITMETER_IR_WAIT_RESULT_H
#define FITMETER_IR_WAIT_RESULT_H
#include <stdint.h>
/* Kernel waits return positive informational timeout 0x09401BFE. libctru's
 * R_SUCCEEDED checks >=0 and therefore cannot establish event completion. */
#define FM_WAIT_TIMEOUT UINT32_C(0x09401bfe)
static inline int fm_wait_signaled(int32_t result){return result==0;}
static inline int fm_wait_timed_out(int32_t result){return (uint32_t)result==FM_WAIT_TIMEOUT;}
#endif
