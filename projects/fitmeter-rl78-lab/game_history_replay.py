"""Replay Wii Fit U v81's actual PowerPC minute-stream segment/date dispatcher.

Requires a user-supplied ELF (FITMETER_GAME_ELF), pyelftools and Unicorn.
Only GetDatePos and the two SaveU8Data dispatchers execute here. Calendar and
save-slot services are modeled; final SaveMETs/Height/Tag writes are captured,
not executed. This checks segment reachability, not the rendered Wii U graph.
No proprietary game code, user capture or save is bundled with this helper.
"""
import json,struct,sys
from pathlib import Path
from datetime import datetime,timedelta
from elftools.elf.elffile import ELFFile
from unicorn import Uc,UC_ARCH_PPC,UC_MODE_32,UC_MODE_BIG_ENDIAN,UC_HOOK_CODE
from unicorn.ppc_const import *
import os
ELF=Path(os.environ.get('FITMETER_GAME_ELF','Step_v81.elf'))
epoch=datetime(2000,1,1)
def probe(data,cmd,now):
 u=Uc(UC_ARCH_PPC,UC_MODE_32|UC_MODE_BIG_ENDIAN)
 for a,n in ((0x2330000,0x10000),(0x22cc000,0x1000),(0x1000000,0x100000)) :u.mem_map(a,n)
 with ELF.open('rb') as f:
  e=ELFFile(f)
  symbols=e.get_section_by_name('.symtab')
  expected={'GetDatePos__11SAMUProcessFPUciPQ2_11SAMUProcess8SAMUDatePb':0x2334b00,
            'SaveU8Data__11SAMUProcessFUcPUci':0x23397dc}
  actual={sym.name:sym['st_value'] for sym in symbols.iter_symbols()} if symbols else {}
  if any(actual.get(name)!=address for name,address in expected.items()):
   raise ValueError('This replay supports the Wii Fit U v81 ELF symbols/addresses only')
  for s in e.iter_sections():
   a=s['sh_addr'];b=s.data() if s['sh_type']!='SHT_NOBITS' else b''
   lo=max(a,0x2330000);hi=min(a+len(b),0x2340000)
   if lo<hi:u.mem_write(lo,b[lo-a:hi-a])
 regs=[globals()['UC_PPC_REG_'+str(i)] for i in range(32)]
 def r(i):return u.reg_read(regs[i])
 def w(i,v):u.reg_write(regs[i],v&0xffffffff)
 def put(a,v,width=4):u.mem_write(a,int(v).to_bytes(width,'big'))
 def get(a,width=4):return int.from_bytes(u.mem_read(a,width),'big')
 def rett(v=None):
  if v is not None:w(3,v)
  u.reg_write(UC_PPC_REG_PC,u.reg_read(UC_PPC_REG_LR))
 out=[]
 def hook(u,a,size,user):
  if a==0x22cc348:
   t=epoch+timedelta(minutes=get(r(3)))
   for reg,value in zip(range(4,9),(t.year,t.month,t.day,t.hour,t.minute)):put(r(reg),value)
   rett()
  elif a in (0x22cc324,0x22cc2fc):
   try:t=datetime(r(3),r(4),r(5),*( [r(6),r(7)] if a==0x22cc2fc else []))
   except ValueError as ex:out.append({'error':'invalid_calendar_input','values':[r(i) for i in range(3,8)]});u.emu_stop();return
   rett(int((t-epoch).total_seconds()//(60 if a==0x22cc2fc else 86400)))
  elif a==0x22cca70:
   if any(r(i) for i in range(4,8)):
    raise ValueError('Unexpected non-minute calendar adjustment in dispatcher')
   minutes=r(8);minutes=minutes if minutes<0x80000000 else minutes-0x100000000
   rett(get(r(3))+minutes)
  elif a==0x2334d80:
   vals=[get(r(4)+j*4) for j in range(5)]
   try:datetime(2000+vals[0],*vals[1:])
   except ValueError:out.append({'error':'invalid_segment_date','date':vals});rett(-1);return
   rett(0)
  elif a in (0x2335dd0,0x233708c,0x233832c):
   n=r(5)+1;out.append({'date':[get(r(7)+j*4) for j in range(5)],'length':n,'hex':bytes(u.mem_read(r(4),n)).hex(),'first':bool(r(9))});rett()
 u.hook_add(UC_HOOK_CODE,hook)
 obj=0x1010000;buf=0x1020000;put(obj+0xd4,int((now-epoch).total_seconds()//60));u.mem_write(buf,data)
 w(1,0x10ef000);w(3,obj);w(4,cmd);w(5,buf);w(6,len(data));u.reg_write(UC_PPC_REG_LR,0x1000000)
 u.emu_start(0x23397dc,0x1000000,count=1000000)
 if u.reg_read(UC_PPC_REG_PC)!=0x1000000:out.append({'error':'emulation_stopped','pc':hex(u.reg_read(UC_PPC_REG_PC))})
 return out
if __name__=='__main__':
 for name in sys.argv[1:]:
  p=Path(name);rep=json.loads(p.read_text());records=rep.get('operations',rep.get('records'))
  print(name)
  for cmd in (2,3,4):
   data=bytes.fromhex(next(o['hex'] for o in records if o['cmd']==cmd));ans=probe(data,cmd,datetime(2026,10,31,17,30));print(cmd,json.dumps([{**s,'hex':s['hex'][:140]} if 'hex'in s else s for s in ans]))
