#include <assert.h>
#include <string.h>
#include "../3ds/source/ir_rx_batch.h"
int main(void){
 FmRxBatch b={0};uint8_t frame[328];for(unsigned i=0;i<sizeof frame;i++)frame[i]=(uint8_t)i;
 frame[0]=0xa5;frame[1]=0x13;frame[2]=0x41;frame[3]=0x43;
 unsigned pos=0,parts[]={1,3,2,7,64,32,64,64,64,27};
 for(unsigned i=0;pos<sizeof frame;i++){unsigned n=parts[i%10];if(n>sizeof frame-pos)n=sizeof frame-pos;fm_rx_batch_add(&b,frame+pos,n,100+pos,30+pos,9,12345);pos+=n;}
 assert(b.count==328 && b.prefix_size==16 && !memcmp(b.prefix,frame,16));
 assert(b.seen==100 && b.queued==30 && b.generation==9 && b.armed_ticks==12345);
 FmRxBatch old=b;fm_rx_batch_add(&b,frame,0,0,0,0,0);assert(!memcmp(&b,&old,sizeof b));
 memset(&b,0,sizeof b);fm_rx_batch_add(&b,frame+300,28,428,0,10,54321);assert(b.count==28 && b.seen==428 && b.generation==10 && b.armed_ticks==54321);
 return 0;
}
