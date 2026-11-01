#!/usr/bin/env python3
"""Optional original-ROM comparison. Requires local PyBoy and the user's DMG ROM.
No original ROM/save is modified and no network or physical device is accessed.
"""
import argparse,hashlib,io,json,tempfile
from pathlib import Path
from pyboy import PyBoy
from ball_game import Game,PATHS
SHA='68653fc5d9fac5e7cf19861145ad5b4a545865a7570fbfdd75df67621d6723f2'
def main():
 parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--rom',type=Path,required=True);parser.add_argument('--frames',type=int,default=18000);parser.add_argument('--output',type=Path,required=True);a=parser.parse_args()
 rom=a.rom.read_bytes()
 if hashlib.sha256(rom).hexdigest()!=SHA:raise SystemExit('Unsupported reference ROM SHA-256')
 if not 1<=a.frames<=100000:raise SystemExit('Choose a bounded frame count, 1..100000')
 with tempfile.TemporaryDirectory(prefix='ball-native-reference-')as td:
  copy=Path(td)/'reference.gb';copy.write_bytes(rom);p=PyBoy(str(copy),window='null',cgb=False,sound_emulated=True);p.set_emulation_speed(0);p.memory[0,0x1ee]=0x20;p.tick(240)
  def press(name,frames=10):p.button(name);p.tick(frames)
  def save():
   f=io.BytesIO();p.save_state(f);return f.getvalue()
  press('a',20)
  for _ in range(10):press('right')
  menu=save();press('a',40);easy=save();p.load_state(io.BytesIO(menu));press('down',8);press('right',8);press('a',40);hard=save()
  report={'rom_sha256':SHA,'physical_device_accessed':False,'reference':'original Gallery 2 Classic CPU execution','modes':{}}
  for mode,state in [('A',easy),('B',hard)]:
   p.load_state(io.BytesIO(state));g=Game(mode);cool=0;last_score=0;bad=[]
   for frame in range(a.frames):
    choices=[]
    for i in range(p.memory[0xc236]):
     b=list(p.memory[0xc202+i*8:0xc20a+i*8])
     if b[0]in(1,2) and b[1]<3:choices.append((len(PATHS[b[1]])-1-b[2],i,2-b[1]if b[0]==1 else b[1]))
    if choices and not cool:
     target=min(choices)[2];pos=p.memory[0xc200]
     if target!=pos:p.button('right'if target>pos else'left');cool=2
    if cool:cool-=1
    p.tick();g.position=p.memory[0xc200];g.step_frame()
    expected=[]
    for i in range(p.memory[0xc236]):
     b=list(p.memory[0xc202+i*8:0xc20a+i*8]);expected.append((b[1],b[2]if b[0]==1 else len(PATHS[b[1]])-1-b[2],1 if b[0]==1 else-1))
    actual=[(b.path,b.phase,b.direction)for b in g.balls];score=int(''.join(map(str,p.memory[0xc17e:0xc182])))
    if sorted(expected)!=sorted(actual)or score!=g.score:
     bad.append({'frame':frame,'expected':expected,'actual':actual,'rom_score':score,'model_score':g.score});break
    last_score=score
   report['modes'][mode]={'frames_checked':frame+1,'score':last_score,'passed':not bad,'mismatches':bad}
  p.stop(save=False)
 a.output.parent.mkdir(parents=True,exist_ok=True);a.output.write_text(json.dumps(report,indent=2)+'\n');print(json.dumps(report))
 if not all(m['passed']for m in report['modes'].values()):raise SystemExit(1)
if __name__=='__main__':main()
