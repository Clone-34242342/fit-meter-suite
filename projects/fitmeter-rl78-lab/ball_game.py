# SPDX-License-Identifier: GPL-3.0-or-later
"""Classic Ball PC recreation using measured Gallery 2 paths/timing and sprites.
The frame-step model has no Qt, filesystem writes, IR or meter-save dependency.
This Python implementation is not an RL78 RAM payload.
"""
from dataclasses import dataclass
from pathlib import Path
import json
REFERENCE=json.loads((Path(__file__).resolve().parent/'assets/ball-classic/reference.json').read_text())
FRAME_MS=1000*REFERENCE['frame_rate_denominator']/REFERENCE['frame_rate_numerator']
PATHS=tuple(tuple(map(tuple,p))for p in REFERENCE['paths_gb_centers'])
FONT={'0':[7,5,5,5,7],'1':[2,6,2,2,7],'2':[7,1,7,4,7],'3':[7,1,7,1,7],
'4':[5,5,7,1,1],'5':[7,4,7,1,7],'6':[7,4,7,5,7],'7':[7,1,1,1,1],
'8':[7,5,7,5,7],'9':[7,5,7,1,7],'A':[2,5,7,5,5],'B':[6,5,6,5,6],
'E':[7,4,6,4,7],'G':[7,4,5,5,7],'L':[4,4,4,4,7],'M':[5,7,7,5,5],
':':[0,2,0,2,0],'S':[7,4,7,1,7],'T':[7,2,2,2,2],
'O':[7,5,5,5,7],'R':[6,5,6,5,5],'V':[5,5,5,5,2],' ':[0]*5}
@dataclass
class Ball:
 path:int
 phase:int
 direction:int
 pending:bool=False
class Game:
 width=96;height=64
 def __init__(self,mode='B',seed=1):self.events=[];self.new_game(mode,seed)
 def new_game(self,mode='B',seed=1):
  modes={'P':1,'A':2,'B':3,1:1,2:2,3:3}
  if mode not in modes:raise ValueError('Choose one, two or three balls')
  self.count=modes[mode];self.mode={1:'P',2:'A',3:'B'}[self.count]
  self.position=1;self.score=0;self.misses=0;self.awake=True;self.over=False
  self.accumulator=0.;self.frames=0;self.held=set()
  # Captured initial Classic screen: outer ball starts on the left,
  # middle ball returns from the right; B adds the low ball on the left.
  self.balls=[Ball(0,0,1)]
  if self.count>=2:self.balls.append(Ball(1,8,-1))
  if self.count==3:self.balls.append(Ball(2,0,1))
  self.turn=2 if self.count==3 else 0
  self.countdown={2:24,3:4}.get(self.count,self.interval_frames)
  self.events.append({'event':'ball_new_game','mode':self.mode,'balls':self.count,'rules':'gallery2-classic-v2'})
 @property
 def timing_entry(self):
  m='B' if self.count==3 else 'A';score=self.score%(10000 if m=='B' else 1000)
  chosen=REFERENCE['timing_tables'][m][0]
  for row in REFERENCE['timing_tables'][m]:
   if row[0]>score:break
   chosen=row
  return chosen
 @property
 def interval_frames(self):return (self.timing_entry[1]+1)*(2 if self.count==1 else 1)
 @property
 def interval_ms(self):return self.interval_frames*FRAME_MS
 def key(self,name,down=True):
  if name not in ('left','center','right'):raise ValueError('Unknown button')
  if not down:self.held.discard(name);return
  if name in self.held:return
  self.held.add(name)
  if name=='center':
   self.awake=not self.awake;self.events.append({'event':'ball_sleep','asleep':not self.awake});return
  if not self.awake or self.over:return
  self.position=max(0,min(2,self.position+(-1 if name=='left' else 1)))
  self.events.append({'event':'ball_input','button':name,'position':self.position})
  self._resolve_catches()
 def _resolve_catches(self):
  for b in self.balls:
   if not b.pending:continue
   wanted=b.path if b.phase==0 else 2-b.path
   if self.position!=wanted:continue
   b.pending=False;b.direction=-b.direction;self.score+=10 if self.count==3 else 1
   self.events.append({'event':'ball_catch','score':self.score,'interval_frames':self.interval_frames,'frame':self.frames})
 def step_frame(self):
  if not self.awake or self.over:return
  self.frames+=1;self._resolve_catches();self.countdown-=1
  if self.countdown>0:return
  b=self.balls[self.turn]
  if b.pending:
   self.misses=1;self.over=True
   self.events.append({'event':'ball_miss','score':self.score,'game_over':True,'required_position':b.path if b.phase==0 else 2-b.path,'frame':self.frames})
   return
  b.phase+=b.direction
  self.events.append({'event':'ball_move','frame':self.frames,'ball':self.turn,'path':b.path,'phase':b.phase,'direction':b.direction,'frequency_hz':65536/(2048-REFERENCE['frequency_registers'][b.path])})
  if b.phase in (0,len(PATHS[b.path])-1):b.pending=True;self._resolve_catches()
  self.turn=(self.turn+1)%self.count;self.countdown=self.interval_frames
 def advance(self,elapsed_ms):
  if elapsed_ms<0:raise ValueError('Negative elapsed time')
  if not self.awake or self.over:return
  self.accumulator+=elapsed_ms
  while self.accumulator+1e-8>=FRAME_MS and not self.over:
   self.accumulator-=FRAME_MS;self.step_frame()
 def pixels(self,ghosts=True,clock=None,menu=None):
  pixels=bytearray(self.width*self.height)
  if not self.awake:return pixels
  def pose(name,ink):
   for start,length in REFERENCE['poses'][name]:pixels[start:start+length]=bytes([ink])*length
  def ball(path,phase,ink):
   sx,sy=PATHS[path][phase];x=8+sx//2;y=(sy-8)//2
   # Four-pixel-wide reduction of the Gallery ball silhouette.
   for dy,row in enumerate((6,15,15,6)):
    for dx in range(4):
     xx=x+dx-2;yy=y+dy-2
     if row&(8>>dx) and 0<=xx<96 and 0<=yy<64:pixels[yy*96+xx]=max(pixels[yy*96+xx],ink)
  if ghosts:
   for name in ('left','center','right'):pose(name,1)
   for path in range(self.count):
    for phase in range(len(PATHS[path])):ball(path,phase,1)
  pose(('left','center','right')[self.position],3)
  for b in self.balls:ball(b.path,b.phase,3)
  def text(x,y,s,ink=3):
   for char in s:
    for j,row in enumerate(FONT[char]):
     for i in range(3):
      if row&(4>>i):pixels[(y+j)*96+x+i]=ink
    x+=4
  text(1,0,'BALL '+str(menu['count'] if menu else self.count));text(1,7,str(self.score%10000).rjust(4,'0'))
  if clock and len(clock)==8 and all(c in '0123456789:' for c in clock):text(63,0,clock)
  if menu:
   for y in range(13,35):pixels[y*96+14:y*96+83]=bytes(69)
   text(30 if self.over else 40,14,'GAME OVER' if self.over else 'BALL')
   text(38,23,'START')
   text(18,30,'A 2',3 if menu['count']==2 else 1);text(67,30,'B 3',3 if menu['count']==3 else 1)
  return pixels
