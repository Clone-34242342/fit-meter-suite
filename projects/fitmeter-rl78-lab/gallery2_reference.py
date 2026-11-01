#!/usr/bin/env python3
"""Extract the user's Gallery 2 Classic Ball reference without editing a ROM/save.
Research dependency: PyBoy 2.9.0. Only the verified DMG release is accepted.
Outputs are local sprite/timing assets, not the game ROM or an IR payload.
"""
import argparse,hashlib,json,io,tempfile
from pathlib import Path
from pyboy import PyBoy
SUPPORTED='68653fc5d9fac5e7cf19861145ad5b4a545865a7570fbfdd75df67621d6723f2'
parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--rom',type=Path,required=True);parser.add_argument('--output',type=Path,required=True);args=parser.parse_args()
rom=args.rom.read_bytes()
if hashlib.sha256(rom).hexdigest()!=SUPPORTED:raise SystemExit('This script is validated only for the documented DMG ROM SHA-256; use the matching local ROM or investigate the other revision separately.')
args.output.mkdir(parents=True,exist_ok=True)
temporary=tempfile.TemporaryDirectory(prefix='gallery2-reference-');copy=Path(temporary.name)/'reference.gb';copy.write_bytes(rom)
p=PyBoy(str(copy),window='null',sound_emulated=True,cgb=False);p.set_emulation_speed(0)
p.memory[0,0x01ee]=0x20 # In-memory equivalent of the documented debug-menu code.
p.tick(240)
def press(key,frames=10):p.button(key);p.tick(frames)
def state():
 f=io.BytesIO();p.save_state(f);return f.getvalue()
def load(data):p.load_state(io.BytesIO(data))
press('a',20)
for _ in range(10):press('right') # BALL 1 is Classic in this debug menu.
menu=state();press('a',40);easy=state()
if p.memory[0xc236]!=2:raise RuntimeError('Unexpected Classic A state')
load(menu);press('down',8);press('right',8);press('a',40);hard=state()
if p.memory[0xc236]!=3:raise RuntimeError('Unexpected Classic B state')
load(easy)
def image_without_balls():
 v=p.memory;lcdc=v[0xff40];buf=[[0]*160 for _ in range(144)];bg=[[0]*160 for _ in range(144)]
 def color(addr,x,y):return (v[addr+2*y]>>(7-x)&1)+2*(v[addr+2*y+1]>>(7-x)&1)
 for y in range(144):
  for x in range(160):
   xx=(x+v[0xff43])&255;yy=(y+v[0xff42])&255;t=v[(0x9c00 if lcdc&8 else 0x9800)+(yy//8)*32+xx//8]
   a=0x8000+t*16 if lcdc&16 else 0x9000+(t if t<128 else t-256)*16;c=color(a,xx%8,yy%8);bg[y][x]=c;buf[y][x]=(v[0xff47]>>(2*c))&3
 for i in range(39,-1,-1):
  y,x,t,a=[v[0xfe00+i*4+j]for j in range(4)];x-=8;y-=16
  if not -8<x<160 or not -8<y<144 or t==0:continue
  for dy in range(8):
   for dx in range(8):
    xx=x+dx;yy=y+dy
    if not 0<=xx<160 or not 0<=yy<144:continue
    c=color(0x8000+t*16,7-dx if a&32 else dx,7-dy if a&64 else dy)
    if not c or (a&128 and bg[yy][xx]):continue
    buf[yy][xx]=(v[0xff49 if a&16 else 0xff48]>>(2*c))&3
 return buf
poses={}
for name,keys in [('center',[]),('left',['left']),('right',['right','right'])]:
 for key in keys:press(key,8)
 buf=image_without_balls();mask=bytearray(96*64)
 # Preserve enclosed white details (eyes/mouth) when reducing thin pixel art.
 white={(x,y) for y in range(76,134) for x in range(16,144) if buf[y][x]!=3}
 outside=set();todo=[p for p in white if p[0] in (16,143) or p[1] in (76,133)]
 while todo:
  point=todo.pop()
  if point in outside:continue
  outside.add(point);x,y=point
  todo.extend(q for q in ((x-1,y),(x+1,y),(x,y-1),(x,y+1)) if q in white and q not in outside)
 holes=white-outside
 for y in range(64):
  for x in range(8,88):
   sy=8+2*y;sx=2*(x-8)
   if 76<=sy<134 and 16<=sx<144 and any(buf[yy][xx]==3 for yy in range(sy,min(144,sy+2))for xx in range(sx,min(160,sx+2))) and not any((xx,yy) in holes for yy in range(sy,min(144,sy+2)) for xx in range(sx,min(160,sx+2))):mask[y*96+x]=1
 runs=[];i=0
 while i<len(mask):
  if not mask[i]:i+=1;continue
  start=i
  while i<len(mask) and mask[i]:i+=1
  runs.append([start,i-start])
 poses[name]=runs
periods=set();low=[0]
def apu_write(_):
 r=p.register_file
 if r.C==0x1d:low[0]=r.A
 elif r.C==0x1e and r.A&0x80:periods.add(((r.A&7)<<8)|low[0])
p.hook_register(0,0x190b,apu_write,None) # Verified LDH (C),A in this ROM's audio driver.
paths=[{}, {}, {}];timings={}
for mode,saved in [('A',easy),('B',hard)]:
 load(saved);rows=[];last=-1
 for addr in range(0xca90,0xce00,6):
  row=list(p.memory[addr:addr+6]);score=row[0]*100+row[1]*10+row[2]
  if any(v>9 for v in row[:3]) or score<=last:break
  last=score;rows.append([score*(10 if mode=='B' else 1),*row[3:]])
 timings[mode]=rows
 cooldown=0
 for frame in range(3000):
  choices=[]
  for i in range(p.memory[0xc236]):
   b=list(p.memory[0xc202+i*8:0xc20a+i*8]);direction,path,phase,x,y=b[:5]
   if direction not in (1,2) or path>2:continue
   length=[12,10,8][path];full=phase if direction==1 else length-1-phase;paths[path][full]=[x,y]
   choices.append((length-1-phase,i,2-path if direction==1 else path))
  if choices and not cooldown:
   target=min(choices)[2];position=p.memory[0xc200]
   if target!=position:p.button('right' if target>position else 'left');cooldown=2
  if cooldown:cooldown-=1
  p.tick()
if [len(p) for p in paths]!=[12,10,8]:raise RuntimeError('Incomplete observed paths')
if periods!={0x7cc,0x7d8,0x7e0}:raise RuntimeError('Unexpected movement beep periods')
p.memory[0xff1a]=0 # Disable only the temporary emulator DAC to read its wave RAM.
wave=bytes(p.memory[0xff30:0xff40]).hex()
obj={'format':'fitmeter-ball-classic-v2','source':'Game & Watch Gallery 2 (US) Classic Ball, user-supplied ROM','rom_sha256':SUPPORTED,
'crop_transform':{'source_x':0,'source_y':8,'scale_numerator':1,'scale_denominator':2,'target_x':8,'target_y':0,'mask_method':'2x2 any-ink reduction with enclosed white-detail preservation; source background plus non-ball OAM sprites'},
'width':96,'height':64,'poses':poses,'paths_gb_centers':[[path[i]for i in range(len(path))]for path in paths],
 'timing_tables':timings,'wave_ram_hex':wave,'frequency_registers':sorted(periods),'beep_frames':1,'frame_rate_numerator':4194304,'frame_rate_denominator':70224,'native_rl78_payload':False}
(args.output/'reference.json').write_text(json.dumps(obj,separators=(',',':'))+'\n')
p.stop(save=False);temporary.cleanup()
print('Extracted three poses, 30 ball positions, and both timing tables; ROM and saves unchanged.')
