#include <assert.h>
#include <stdint.h>
#include "../3ds/source/ir_receive_policy.h"
int main(void){
 const uint8_t ad[]={0xa5,0,0x84,1,4,4,0x1e,0x2a};
 const uint8_t ack[]={0xa5,0x1e,3,0,0,0xf3,0};
 assert(fm_ir_bootstrap_size(0)==8);assert(fm_ir_bootstrap_size(0x1e)==7);
 for(unsigned n=0;n<=8;n++)assert(fm_ir_bootstrap_prefix(ad,n));
 for(unsigned n=0;n<=7;n++)assert(fm_ir_bootstrap_prefix(ack,n));
 assert(fm_ir_bootstrap_chunk(0,ad,0)==8);
 assert(fm_ir_bootstrap_chunk(0x1e,ad,7)==1);
 assert(fm_ir_bootstrap_chunk(0,ad,5)==3);
 assert(fm_ir_bootstrap_chunk(0x1e,ack,3)==4);
 const uint8_t bogus[]={0xa5,0,0x7f};assert(!fm_ir_bootstrap_prefix(bogus,3));
 const uint8_t noise[]={0,0xa5};assert(!fm_ir_bootstrap_prefix(noise,1));
 const uint8_t wrong_type[]={0xa5,0,0x84,1,4,5};assert(!fm_ir_bootstrap_prefix(wrong_type,6));
 const uint8_t identity[]={0xa5,0x1e,12,0,0,0xf1,0xaa,0xaa,0xaa,0xaa,0xaa,0xaa,0xaa,0xaa,0xaa,0};
 assert(!fm_ir_bootstrap_prefix(identity,7)); /* Existing app would reject it. */
 for(unsigned n=0;n<=sizeof identity;n++)assert(fm_ir_identity_probe_prefix(0x1e,identity,n));
 assert(fm_ir_identity_probe_chunk(0x1e,identity,0)==7);
 assert(fm_ir_identity_probe_chunk(0x1e,identity,7)==9);
 assert(fm_ir_identity_probe_chunk(0x1e,identity,15)==1);
 assert(!fm_ir_identity_probe_prefix(0x20,identity,7));
 uint8_t wrong[sizeof identity];for(unsigned i=0;i<sizeof identity;i++)wrong[i]=identity[i];
 wrong[5]=0xf0;assert(!fm_ir_identity_probe_prefix(0x1e,wrong,7));
 wrong[5]=0xf1;wrong[2]=13;assert(!fm_ir_identity_probe_prefix(0x1e,wrong,7));
 return 0;
}
