/* Restore a running meter from its native 64 KiB EEPROM, not host sidecars.
 * Daily values are serialized by the original 524B reader. The original 3FF5
 * routine then resumes history bookkeeping with those live totals present. */
#ifndef FM_BOOT_RESTORE_H
#define FM_BOOT_RESTORE_H
static unsigned boot_saved_steps,boot_saved_calories,boot_restore_valid;
static unsigned restore_date(unsigned start,unsigned size,unsigned width){
 unsigned latest=0;
 for(unsigned i=0;i<size;i+=width){
  const unsigned char *p=virtual_eeprom+start+i;
  unsigned marker=p[0]|(width==2?(unsigned)p[1]<<8:0);
  if(marker!=(width==2?0xfffd:0xfd))continue;
  unsigned v[5];for(unsigned j=0;j<5;j++){unsigned at=(i+(j+1)*width)%size;v[j]=virtual_eeprom[start+at]|(width==2?(unsigned)virtual_eeprom[start+(at+1)%size]<<8:0);}
  if(v[0]>99 || v[1]<1 || v[1]>12 || v[2]<1 || v[2]>31 || v[3]>23 || v[4]>59)continue;
  const unsigned days[12]={31,28,31,30,31,30,31,31,30,31,30,31};
  unsigned maxday=days[v[1]-1]+(v[1]==2 && (2000+v[0])%4==0);
  if(v[2]>maxday)continue;
  unsigned date=(2000+v[0])*10000+v[1]*100+v[2];if(date>latest)latest=date;
 }
 return latest;
}
static void boot_history_read(unsigned kind,unsigned phase){
 unsigned sp=get_reg(RL78_Reg_SP);
 /* 524B ABI: output length, history kind, segment, destination; AX length. */
 const unsigned args[4]={2,kind,0,0xfb08};
 for(unsigned i=0;i<4;i++){sp=(sp-2)&65535;mem_put_hi(0xf0000|sp,args[i]);}
 set_reg(RL78_Reg_SP,sp);normal_phase=phase;normal_call(0x524b,2);
}
static unsigned boot_history_value(void){
 set_reg(RL78_Reg_SP,(get_reg(RL78_Reg_SP)+8)&65535);
 return ((unsigned)memory[0xffb08]<<8)|memory[0xffb09];
}
static void boot_clock(void){
 memory[0xffe96]=0;for(unsigned i=0;i<5;i++)memory[0xffe97+i]=clock_initial[i];
 mem_put_hi(0xff482,2000+clock_initial[0]);memory[0xff480]=clock_initial[1];memory[0xff47f]=clock_initial[2];memory[0xff47e]=clock_initial[3];memory[0xff47d]=clock_initial[4];
}
static void boot_clock_record(void){
 /* Preserve 6A99's native clock-valid record write, without its history edit. */
 memory[0xffb0c]=0;unsigned sp=get_reg(RL78_Reg_SP);
 sp=(sp-2)&65535;mem_put_hi(0xf0000|sp,0);
 sp=(sp-2)&65535;mem_put_hi(0xf0000|sp,0xfb0c);
 set_reg(RL78_Reg_SP,sp);normal_phase=34;normal_call(0x3d11,0xa3);
}
#endif
