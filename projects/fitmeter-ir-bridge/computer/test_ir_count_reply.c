/* Captured hardware reply regression, not an end-to-end IR simulation. */
#include <assert.h>
#include <stdint.h>
#include "../3ds/source/ir_count_reply.h"
int main(void){
 uint32_t count=0xdeadbeef;
 const uint32_t captured[]={0x00070080,0x2f5fa344,1};
 /* Old R_SUCCEEDED interpretation accepted this and collected one byte. */
 assert((captured[1]&0x80000000u)==0);
 assert(!fm_ir_count_reply(captured,&count));assert(count==0xdeadbeef);
 const uint32_t documented_success[]={0x00070080,0,8};
 assert(fm_ir_count_reply(documented_success,&count));assert(count==8);
 const uint32_t error[]={0x00070080,0xc8810fef,8};
 assert(!fm_ir_count_reply(error,&count));
 const uint32_t unexpected_layout[]={0x00070040,0,8};
 assert(!fm_ir_count_reply(unexpected_layout,&count));
 return 0;
}
