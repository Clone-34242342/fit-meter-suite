#ifndef FITMETER_IR_WAIT_RESULT_H
#define FITMETER_IR_WAIT_RESULT_H
#include <stdint.h>
/* Kernel waits return positive informational timeout 0x09401BFE. libctru's
 * R_SUCCEEDED checks >=0 and therefore cannot establish event completion. */
#define FM_WAIT_TIMEOUT UINT32_C(0x09401bfe)
static inline int fm_wait_signaled(int32_t result){return result==0;}
static inline int fm_wait_timed_out(int32_t result){return (uint32_t)result==FM_WAIT_TIMEOUT;}
/* Verified against the running IR service: cmd16 stores only a byte;
 * StartRecvTransfer returns this specific result while mode != ready. */
static inline uint8_t fm_ir_status_byte(uint32_t word){return (uint8_t)word;}
static inline int fm_ir_service_busy(uint32_t result){return result==UINT32_C(0xc8a10ff0);}
#endif
