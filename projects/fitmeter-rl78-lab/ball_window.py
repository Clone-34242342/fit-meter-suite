# SPDX-License-Identifier: GPL-3.0-or-later
"""Qt front end for the independent, offline Ball recreation."""
import json,time
from pathlib import Path
from PyQt5.QtCore import Qt,QTimer
from PyQt5.QtGui import QImage,QPixmap
from PyQt5.QtWidgets import QWidget,QVBoxLayout,QHBoxLayout,QLabel,QPushButton,QComboBox
from ball_game import Game
class BallWindow(QWidget):
 keys={Qt.Key_Left:'left',Qt.Key_Z:'left',Qt.Key_Down:'center',Qt.Key_X:'center',Qt.Key_Right:'right',Qt.Key_C:'right'}
 def __init__(self,state_dir):
  super().__init__();self.setWindowTitle('Ball — offline Fit Meter game');self.resize(800,650);self.setFocusPolicy(Qt.StrongFocus)
  self.state_dir=Path(state_dir);self.state_dir.mkdir(parents=True,exist_ok=True)
  self.game=Game();self.high=0;self.unreported=True
  try:self.high=max(0,int(json.loads((self.state_dir/'scores.json').read_text())['high_score']))
  except (ValueError,KeyError,OSError,TypeError):pass
  layout=QVBoxLayout(self);layout.addWidget(QLabel('Original Ball-style recreation · PC only · no IR or meter-save changes'))
  self.screen=QLabel();self.screen.setAlignment(Qt.AlignCenter);self.screen.setMinimumSize(480,320);layout.addWidget(self.screen,1)
  self.status=QLabel();layout.addWidget(self.status)
  top=QHBoxLayout();self.mode=QComboBox();self.mode.addItems(['A — two balls','B — three balls']);self.mode.setCurrentIndex(1);self.mode.setFocusPolicy(Qt.NoFocus);top.addWidget(self.mode)
  start=QPushButton('New game');start.setFocusPolicy(Qt.NoFocus);start.clicked.connect(self.new_game);top.addWidget(start);layout.addLayout(top)
  row=QHBoxLayout()
  for name,label in [('left','← / Z · left'),('center','↓ / X · sleep / wake'),('right','→ / C · right')]:
   b=QPushButton(label);b.setMinimumHeight(48);b.setFocusPolicy(Qt.NoFocus);b.pressed.connect(lambda n=name:self.button(n,True));b.released.connect(lambda n=name:self.button(n,False));row.addWidget(b)
  layout.addLayout(row)
  layout.addWidget(QLabel('Left/right shift both hands. Catch each arriving ball. Three misses end the game.\nCenter pauses into a blank sleeping LCD; center again wakes it. Timing/rules are a recreation, not verified Nintendo behavior.'))
  self.last=time.monotonic();self.last_render=0;self.timer=QTimer(self);self.timer.setInterval(4);self.timer.timeout.connect(self.pump);self.timer.start();self.draw()
 def new_game(self):
  self.game.new_game('A' if self.mode.currentIndex()==0 else 'B');self.last=time.monotonic();self.unreported=True;self.draw();self.log_events()
 def button(self,name,down):self.game.key(name,down);self.draw();self.log_events()
 def keyPressEvent(self,e):
  if e.key() in self.keys:
   if not e.isAutoRepeat():self.button(self.keys[e.key()],True)
   e.accept()
  else:super().keyPressEvent(e)
 def keyReleaseEvent(self,e):
  if e.key() in self.keys:
   if not e.isAutoRepeat():self.button(self.keys[e.key()],False)
   e.accept()
  else:super().keyReleaseEvent(e)
 def focusOutEvent(self,e):self.game.held.clear();super().focusOutEvent(e)
 def pump(self):
  now=time.monotonic();dt=min(250,max(0,(now-self.last)*1000));self.last=now
  self.game.advance(dt)
  if now-self.last_render>=1/60:self.draw();self.last_render=now
  if self.game.over and self.unreported:
   self.unreported=False;self.high=max(self.high,self.game.score)
   path=self.state_dir/'scores.json';tmp=path.with_suffix('.tmp');tmp.write_text(json.dumps({'high_score':self.high,'rules':'original-ball-style-v1'})+'\n');tmp.replace(path)
  self.log_events()
 def log_events(self):
  if not self.game.events:return
  with (self.state_dir/'events.jsonl').open('a') as f:
   for e in self.game.events:f.write(json.dumps({'wall_time':time.time(),**e})+'\n')
  self.game.events.clear()
 def draw(self):
  img=QImage(96,64,QImage.Format_RGB32);pixels=self.game.pixels()
  for y in range(64):
   for x in range(96):img.setPixel(x,y,0xff293121 if pixels[y*96+x] else 0xffdce2cb)
  size=self.screen.size();self.screen.setPixmap(QPixmap.fromImage(img.scaled(size,Qt.KeepAspectRatio,Qt.FastTransformation)))
  state='Sleeping — center to wake' if not self.game.awake else 'Game over — New game to restart' if self.game.over else 'Playing'
  self.status.setText(f'{state} · Score {self.game.score} · Misses {self.game.misses}/3 · Best {self.high}')
 def resizeEvent(self,e):super().resizeEvent(e);self.draw()
 def showEvent(self,e):
  self.last=time.monotonic();self.timer.start();super().showEvent(e)
 def closeEvent(self,e):self.timer.stop();self.log_events();super().closeEvent(e)

if __name__=='__main__':
 import argparse,sys
 from PyQt5.QtWidgets import QApplication
 parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--state-dir',type=Path,default=Path.home()/'.local/share/fitmeter-suite/ball');args=parser.parse_args()
 app=QApplication(sys.argv);window=BallWindow(args.state_dir);window.show();sys.exit(app.exec_())
