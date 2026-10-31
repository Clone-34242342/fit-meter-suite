#ifndef FM_IR_RX_BATCH_H
#define FM_IR_RX_BATCH_H
#include <stdint.h>
#include <string.h>
typedef struct {uint8_t prefix[16];unsigned prefix_size,count,seen,queued,generation;uint64_t armed_ticks;} FmRxBatch;
static inline void fm_rx_batch_add(FmRxBatch *b,const uint8_t *p,unsigned n,unsigned seen,unsigned queued,unsigned generation,uint64_t armed_ticks){
 if(!n)return;
 if(!b->count){b->seen=seen;b->queued=queued;b->generation=generation;b->armed_ticks=armed_ticks;}
 unsigned room=sizeof b->prefix-b->prefix_size,copy=n<room?n:room;
 memcpy(b->prefix+b->prefix_size,p,copy);b->prefix_size+=copy;b->count+=n;
}
#endif
