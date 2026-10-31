#ifndef FM_OPERATION_PLAN_H
#define FM_OPERATION_PLAN_H
#include <stdint.h>
#include <stddef.h>
#define FM_OPERATION_MAX 65536u
/* FMOP, kind (1=fake registration,2=captured registration,3=clock), count,
 * two zero reserved bytes; records: command u8, bank BE16, length BE16, data. */
static inline unsigned fm_op_u16(const uint8_t *p){return (unsigned)p[0]*256+p[1];}
static inline int fm_operation_validate(const uint8_t *p,size_t size){
 if(size<8 || size>FM_OPERATION_MAX || p[0]!='F' || p[1]!='M' || p[2]!='O' || p[3]!='P' || p[4]<1 || p[4]>3 || p[6] || p[7])return 0;
 if(p[5]!=(p[4]==3?1:64))return 0;
 uint64_t text=0;unsigned mii=0,other=0;size_t offset=8;
 for(unsigned i=0;i<p[5];i++){
  if(size-offset<5)return 0;
  unsigned cmd=p[offset],bank=fm_op_u16(p+offset+1),n=fm_op_u16(p+offset+3);offset+=5;
  if(!n || n>4096 || size-offset<n)return 0;
  if(p[4]==3 && cmd!=0x81)return 0;
  if(cmd==0x82){if(bank>=52 || (text&(UINT64_C(1)<<bank)))return 0;text|=UINT64_C(1)<<bank;}
  else if(cmd==0x83){if(bank>=8 || n!=400 || (mii&(1u<<bank)))return 0;mii|=1u<<bank;}
  else{unsigned bit,expected;
   if(cmd==0x80){bit=1;expected=9;}else if(cmd==0x81){bit=2;expected=6;}else if(cmd==0x84){bit=4;expected=102;}else if(cmd==0x85){bit=8;expected=15;}else return 0;
   if(bank || n!=expected || (other&bit))return 0;
   other|=bit;
  }
  offset+=n;
 }
 return offset==size && (p[4]==3?other==2:text==((UINT64_C(1)<<52)-1) && mii==255 && other==15);
}
#endif
