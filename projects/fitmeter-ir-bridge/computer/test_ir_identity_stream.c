#include <assert.h>
#include <stdint.h>
#include <string.h>
#include "../3ds/source/protocol.h"
#include "../3ds/source/ir_receive_policy.h"
/* Actual original-firmware output for synthetic all-FF identity EEPROM:
 * a5120c0010f155555555555555555555. Not a measured optical packet. */
int main(void){
 const uint8_t packet[]={0xa5,0x12,12,0,16,0xf1,0x55,0x55,0x55,0x55,0x55,0x55,0x55,0x55,0x55,0x55};
 FmFrame frame;uint8_t stream[16];size_t have=0;
 unsigned requested=fm_ir_identity_probe_chunk(0x12,stream,have);assert(requested==7);
 memcpy(stream,packet,requested);have+=requested;
 assert(!fm_ir_bootstrap_prefix(stream,have)); /* Old bootstrap drops this reply. */
 assert(fm_ir_identity_probe_prefix(0x12,stream,have));assert(fm_decode(stream,have,&frame)==0);
 requested=fm_ir_identity_probe_chunk(0x12,stream,have);assert(requested==9);
 memcpy(stream+have,packet+have,requested);have+=requested;
 assert(fm_decode(stream,have,&frame)==16 && frame.cid==0x12 && frame.size==10 && frame.payload[0]==0xf1);
 for(unsigned i=1;i<frame.size;i++)assert((frame.payload[i]^0xaa)==0xff);
 stream[15]^=1;assert(fm_decode(stream,have,&frame)==-1); /* No success on partial/corrupt identity. */
 return 0;
}
