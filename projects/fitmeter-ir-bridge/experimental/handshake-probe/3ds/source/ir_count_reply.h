#ifndef FITMETER_IR_COUNT_REPLY_H
#define FITMETER_IR_COUNT_REPLY_H
#include <stdint.h>
/* Only accept the documented success layout. A positive, nonzero Result is
 * not proof that this undocumented IPC method supplied a valid count. */
static inline int fm_ir_count_reply(const uint32_t words[3],uint32_t *count){
 if(words[0]!=0x00070080u || words[1]!=0)return 0;
 *count=words[2];return 1;
}
#endif
