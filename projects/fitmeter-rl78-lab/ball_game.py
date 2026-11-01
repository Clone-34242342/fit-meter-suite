# SPDX-License-Identifier: GPL-3.0-or-later
"""Original Ball-style PC recreation, not Nintendo ROM emulation or an IR payload.
Integer trajectories, deterministic timing/randomness, independent of meter saves.
"""
from dataclasses import dataclass
FONT={'0':[7,5,5,5,7],'1':[2,6,2,2,7],'2':[7,1,7,4,7],'3':[7,1,7,1,7],
'4':[5,5,7,1,1],'5':[7,4,7,1,7],'6':[7,4,7,5,7],'7':[7,1,1,1,1],
'8':[7,5,7,5,7],'9':[7,5,7,1,7],'A':[2,5,7,5,5],'B':[6,5,6,5,6],
'E':[7,4,6,4,7],'G':[7,4,5,5,7],'L':[4,4,4,4,7],'M':[5,7,7,5,5],
'O':[7,5,5,5,7],'R':[6,5,6,5,5],'V':[5,5,5,5,2],' ':[0]*5}
@dataclass
class Ball:
 phase:int
 source:int
 target:int
 reverse:bool=False
class Game:
 width=96;height=64
 def __init__(self,mode='B',seed=1):self.events=[];self.new_game(mode,seed)
 def new_game(self,mode='B',seed=1):
  if mode not in ('A','B'):raise ValueError('Mode must be A or B')
  self.mode=mode;self.seed=seed&0xffffffff;self.position=1;self.score=0;self.misses=0
  self.awake=True;self.over=False;self.accumulator=0;self.freeze=0;self.held=set()
  self._reset_balls();self.events.append({'event':'ball_new_game','mode':mode,'seed':seed})
 def _reset_balls(self):
  self.balls=[Ball(1,1,0),Ball(9,1,2)]
  if self.mode=='B':self.balls.append(Ball(5,1,1,True))
 def _next_lane(self):
  self.seed=(1664525*self.seed+1013904223)&0xffffffff
  return (self.seed>>16)%3
 @property
 def interval_ms(self):return max(80,240-(self.score//10)*10)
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
 def advance(self,elapsed_ms):
  if elapsed_ms<0:raise ValueError('Negative elapsed time')
  if not self.awake or self.over:return
  if self.freeze:
   used=min(self.freeze,elapsed_ms);self.freeze-=used;elapsed_ms-=used
   if not elapsed_ms:return
  self.accumulator+=elapsed_ms
  while self.accumulator>=self.interval_ms and not self.over:
   self.accumulator-=self.interval_ms
   # Collect simultaneous arrivals before changing their trajectories.
   for b in self.balls:b.phase+=1
   arrivals=[b for b in self.balls if b.phase>=12]
   missed=[b for b in arrivals if b.target!=self.position]
   if missed:
    self.misses+=1;self.over=self.misses>=3;self.freeze=600;self.accumulator=0
    self.events.append({'event':'ball_miss','misses':self.misses,'score':self.score,'game_over':self.over})
    self._reset_balls();break
   for b in arrivals:
    self.score+=1;b.phase=0;b.source=b.target;b.target=self._next_lane();b.reverse=not b.reverse
    self.events.append({'event':'ball_catch','score':self.score,'interval_ms':self.interval_ms})
 def pixels(self):
  p=bytearray(self.width*self.height)
  if not self.awake:return p
  def dot(x,y):
   if 0<=x<96 and 0<=y<64:p[y*96+x]=3
  def line(x0,y0,x1,y1):
   dx=abs(x1-x0);sx=1 if x0<x1 else -1;dy=-abs(y1-y0);sy=1 if y0<y1 else -1;e=dx+dy
   while True:
    dot(x0,y0)
    if x0==x1 and y0==y1:break
    t=2*e
    if t>=dy:e+=dy;x0+=sx
    if t<=dx:e+=dx;y0+=sy
  def text(x,y,s):
   for c in s:
    for j,row in enumerate(FONT[c]):
     for i in range(3):
      if row&(4>>i):dot(x+i,y+j)
    x+=4
  text(2,1,'BALL '+self.mode);text(64,1,str(self.score%100000).rjust(5,'0'))
  for miss in range(self.misses):line(3+miss*6,9,6+miss*6,12);line(6+miss*6,9,3+miss*6,12)
  for b in self.balls:
   left=(10,18,26);right=(70,78,86)
   x0=right[b.source] if b.reverse else left[b.source];x1=left[b.target] if b.reverse else right[b.target]
   k=min(12,b.phase);x=x0+(x1-x0)*k//12;y=49-(4*k*(12-k)*(29+2*b.target)//144)
   for ox,oy in ((0,0),(-1,0),(1,0),(0,-1),(0,1)):dot(x+ox,y+oy)
  # Original small figure, no Nintendo artwork.
  line(45,48,51,48);line(44,49,44,54);line(52,49,52,54);line(45,55,51,55)
  dot(46,51);dot(50,51);line(47,53,49,53);line(48,56,48,60)
  line(48,60,43,63);line(48,60,53,63)
  for hand,shoulder in ((10+8*self.position,45),(70+8*self.position,51)):
   line(shoulder,57,hand,51);line(hand-3,50,hand+3,50)
  if self.over:text(30,25,'GAME OVER')
  return p
