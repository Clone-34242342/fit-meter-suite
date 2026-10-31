"""Execute captured IR power handlers; infer polarity from actual register writes."""
import struct,unittest
from pathlib import Path
from unicorn import Uc,UC_ARCH_ARM,UC_MODE_ARM,UC_HOOK_CODE
from unicorn.arm_const import UC_ARM_REG_R0,UC_ARM_REG_R1,UC_ARM_REG_R2,UC_ARM_REG_R3,UC_ARM_REG_PC,UC_ARM_REG_LR,UC_ARM_REG_SP
ROOT=Path(__file__).resolve().parent
DUMP=ROOT.parent/'fitmeter-ir-bridge/diagnostics/ir-sysmodule'
def run_power(value):
 u=Uc(UC_ARCH_ARM,UC_MODE_ARM);u.mem_map(0x100000,0x20000);u.mem_map(0x200000,0x10000)
 u.mem_write(0x100000,(DUMP/'code.bin').read_bytes());u.mem_write(0x111000,(DUMP/'data.bin').read_bytes())
 u.mem_write(0x113290,struct.pack('<I',0x114000));u.mem_write(0x113294,b'\0');u.mem_write(0x113280,b'\0');u.mem_write(0x1132a1,b'\x01')
 u.mem_write(0x11400b,b'\x01');u.mem_write(0x114008,b'\x01');u.mem_write(0x114006,b'\x01')
 u.reg_write(UC_ARM_REG_R1,value);u.reg_write(UC_ARM_REG_SP,0x20f000);u.reg_write(UC_ARM_REG_LR,0x11f000)
 regs={8:0x10,0x58:1};writes=[];sleeps=[]
 def ret(v=0):u.reg_write(UC_ARM_REG_R0,v);u.reg_write(UC_ARM_REG_PC,u.reg_read(UC_ARM_REG_LR))
 def hook(uc,pc,n,data):
  if pc==0x108af0:
   a=uc.reg_read(UC_ARM_REG_R2);v=uc.reg_read(UC_ARM_REG_R3);regs[a]=v;writes.append((a,v));ret()
  elif pc==0x108c84:ret(regs[8])
  elif pc==0x102fdc:sleeps.append(uc.reg_read(UC_ARM_REG_R0));ret()
 u.hook_add(UC_HOOK_CODE,hook);u.emu_start(0x10bde8,0x11f000,count=10000)
 assert u.reg_read(UC_ARM_REG_PC)==0x11f000
 return {'result':u.reg_read(UC_ARM_REG_R0),'ier':regs[8],'gpio':regs[0x58],'sleep_flag':u.mem_read(0x114008,1)[0],'writes':writes,'sleeps':sleeps}
class Tests(unittest.TestCase):
 def test_state_one_wakes_in_captured_installed_service(self):
  r=run_power(1);self.assertEqual(r['result'],0);self.assertEqual(r['sleep_flag'],0)
  self.assertEqual(r['ier']&0x10,0);self.assertEqual(r['gpio']&1,0);self.assertEqual(r['sleeps'],[200000])
 def test_state_zero_sleeps_in_captured_installed_service(self):
  r=run_power(0);self.assertEqual(r['result'],0);self.assertEqual(r['sleep_flag'],1)
  self.assertEqual(r['ier']&0x10,0x10);self.assertEqual(r['gpio']&1,1)
  self.assertIn((0x78,6),r['writes']);self.assertIn((0x10,6),r['writes'])
if __name__=='__main__':unittest.main()
