#ifndef FITMETER_IR_RECEIVE_POLICY_H
#define FITMETER_IR_RECEIVE_POLICY_H
#include <stddef.h>
#include <stdint.h>
/* Bootstrap traffic has only eight-byte advertisements and seven-byte ACKs.
 * Exact transfers signal on the last byte, independently of an idle timeout.
 * General data reads and passive sniffing retain the variable-length receiver. */
static inline unsigned fm_ir_bootstrap_size(uint8_t connection_id){return connection_id?7u:8u;}
static inline int fm_ir_bootstrap_prefix(const uint8_t *p,size_t n){
 if(!n)return 1;
 if(p[0]!=0xa5)return 0;
 if(n<3)return 1;
 if(p[2]==0x84){
  if(p[1])return 0;
  if(n>=4 && p[3]!=1)return 0;
  if(n>=5 && p[4]!=3 && p[4]!=4)return 0;
  if(n>=6 && p[5]!=4)return 0;
  if(n>=7 && !p[6])return 0;
  return 1;
 }
 if(p[2]!=3 || !p[1])return 0;
 if(n>=6 && p[5]!=0xf2 && p[5]!=0xf3 && p[5]!=0xf5)return 0;
 return 1;
}
static inline unsigned fm_ir_bootstrap_chunk(uint8_t cid,const uint8_t *p,size_t n){
 unsigned total=n>=3?(p[2]==0x84?8u:7u):fm_ir_bootstrap_size(cid);
 return n<total?(unsigned)(total-n):1u;
}
/* Pending identity-probe transport policy. The current app does not opt in.
 * A nine-byte identity arrives in a 16-byte F1 frame, potentially split after
 * the normal seven-byte bootstrap transfer. No arbitrary application size. */
static inline int fm_ir_identity_probe_prefix(uint8_t cid,const uint8_t *p,size_t n){
 if(fm_ir_bootstrap_prefix(p,n))return 1;
 if(n<3 || !cid || p[0]!=0xa5 || p[1]!=cid || p[2]!=12)return 0;
 return n<6 || p[5]==0xf1;
}
static inline unsigned fm_ir_identity_probe_chunk(uint8_t cid,const uint8_t *p,size_t n){
 if(n>=3 && p[0]==0xa5 && p[1]==cid && p[2]==12)return n<16?(unsigned)(16-n):1u;
 return fm_ir_bootstrap_chunk(cid,p,n);
}
#endif
