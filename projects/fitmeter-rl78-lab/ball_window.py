# SPDX-License-Identifier: GPL-3.0-or-later
"""Classic Ball Qt preview; gameplay/assets are separate from this host interface."""
import json,time
from pathlib import Path
from PyQt5.QtCore import Qt,QTimer
from PyQt5.QtGui import QImage,QPixmap
from PyQt5.QtWidgets import QWidget,QVBoxLayout,QHBoxLayout,QLabel,QPushButton,QComboBox,QCheckBox,QSizePolicy
from ball_game import Game
from ball_audio import BallAudio
class BallWindow(QWidget):
 keys={Qt.Key_Left:'left',Qt.Key_Z:'left',Qt.Key_Down:'center',Qt.Key_X:'center',Qt.Key_Right:'right',Qt.Key_C:'right'}
 def __init__(self,state_dir,clock_path=None):
  super().__init__();self.setWindowTitle('Classic Ball — offline Fit Meter preview');self.resize(760,650);self.setMinimumSize(480,430);self.setFocusPolicy(Qt.StrongFocus)
  self.clock_path=Path(clock_path) if clock_path else None;self.menu_elapsed_ms=0
  self.state_dir=Path(state_dir);self.state_dir.mkdir(parents=True,exist_ok=True)
  self.game=Game(3);self.highs={};self.waiting=True;self.unreported=True;self.audio=BallAudio(self)
  try:self.highs=json.loads((self.state_dir/'scores-v2.json').read_text())['high_scores']
  except (ValueError,KeyError,OSError,TypeError):pass
  layout=QVBoxLayout(self);title=QLabel('Classic Ball · Gallery 2 reference · Offline PC recreation');title.setWordWrap(True);layout.addWidget(title)
  top=QHBoxLayout();self.mode=QComboBox();self.mode.addItems(['1 ball — practice','2 balls — Game A','3 balls — Game B']);self.mode.setCurrentIndex(2);self.mode.setFocusPolicy(Qt.NoFocus);top.addWidget(self.mode,1)
  self.new_button=QPushButton('N · New game');self.new_button.setFocusPolicy(Qt.NoFocus);self.new_button.clicked.connect(self.new_game);top.addWidget(self.new_button);layout.addLayout(top)
  options=QHBoxLayout();self.sound=QCheckBox('Sound');self.sound.setChecked(True);self.sound.setFocusPolicy(Qt.NoFocus);self.sound.toggled.connect(self.set_sound);options.addWidget(self.sound)
  self.ghosts=QCheckBox('Gray ghost positions');self.ghosts.setChecked(True);self.ghosts.setFocusPolicy(Qt.NoFocus);self.ghosts.toggled.connect(self.draw);options.addWidget(self.ghosts)
  test=QPushButton('Test beeps');test.setFocusPolicy(Qt.NoFocus);test.clicked.connect(self.test_beeps);options.addWidget(test);layout.addLayout(options)
  self.status=QLabel();self.status.setWordWrap(True);layout.addWidget(self.status)
  self.screen=QLabel();self.screen.setAlignment(Qt.AlignCenter);self.screen.setMinimumSize(192,128);self.screen.setSizePolicy(QSizePolicy.Ignored,QSizePolicy.Ignored);layout.addWidget(self.screen,1)
  row=QHBoxLayout();self.buttons={}
  for name,label in [('left','← / Z · Left'),('center','↓ / X · Sleep / wake'),('right','→ / C · Right')]:
   b=QPushButton(label);b.setMinimumHeight(42);b.setFocusPolicy(Qt.NoFocus);b.pressed.connect(lambda n=name:self.button(n,True));b.released.connect(lambda n=name:self.button(n,False));row.addWidget(b);self.buttons[name]=b
  layout.addLayout(row)
  note=QLabel('N starts/restarts · 1/2/3 select ball count · Center starts at the menu; pauses during play.\nFixed Gallery-reference paths and movement beeps. This PC model is not an RL78 RAM payload.');note.setWordWrap(True);layout.addWidget(note)
  self.last=time.monotonic();self.last_render=0;self.timer=QTimer(self);self.timer.setInterval(4);self.timer.timeout.connect(self.pump);self.timer.start();self.mode.currentIndexChanged.connect(self.mode_changed);self.draw()
 def new_game(self,*_):
  self.audio.stop();self.game.new_game(self.mode.currentIndex()+1);self.last=time.monotonic();self.waiting=False;self.unreported=True;self.menu_elapsed_ms=0;self.draw();self.log_events();self.setFocus()
 def mode_changed(self,*_):
  if not self.waiting and not self.game.over:self.new_game();return
  self.menu_elapsed_ms=0;self.game.awake=True;self.audio.stop();self.draw()
 def clock_text(self):
  if self.clock_path is not None:
   from rtc_runtime import load_clock
   return load_clock(self.clock_path).strftime('%H:%M:%S')
  from datetime import datetime
  return datetime.now().strftime('%H:%M:%S')
 def advance_time(self,elapsed_ms):
  if not self.waiting and not self.game.over:self.game.advance(min(250,elapsed_ms))
  if self.game.over and self.game.awake:
   self.menu_elapsed_ms+=elapsed_ms
   if self.menu_elapsed_ms>=10000:
    self.game.awake=False;self.audio.stop();self.game.events.append({'event':'ball_menu_sleep','idle_ms':10000})
 def set_sound(self,enabled):self.audio.enabled=enabled;self.audio.stop()
 def test_beeps(self):
  self.audio.stop()
  # Gaps are queued, so this works without a timer callback racing a short note.
  for path in range(3):self.audio.note(path);self.audio.stream.enqueue(bytes(4800))
 def button(self,name,down):
  if down and (self.waiting or self.game.over):
   if name=='center':self.new_game();return
   if name in ('left','right'):
    index=1 if name=='left' else 2
    if self.mode.currentIndex()==index:self.mode_changed()
    else:self.mode.setCurrentIndex(index)
    return
  self.game.key(name,down)
  if name=='center' and down:self.audio.stop()
  self.draw();self.log_events()
 def keyPressEvent(self,e):
  if e.isAutoRepeat():e.accept();return
  if e.key() in self.keys:self.button(self.keys[e.key()],True);e.accept()
  elif e.key()==Qt.Key_N:self.new_game();e.accept()
  elif e.key() in (Qt.Key_1,Qt.Key_2,Qt.Key_3):
   i=e.key()-Qt.Key_1
   if self.mode.currentIndex()==i:self.new_game()
   else:self.mode.setCurrentIndex(i)
   e.accept()
  else:super().keyPressEvent(e)
 def keyReleaseEvent(self,e):
  if e.key() in self.keys:
   if not e.isAutoRepeat():self.button(self.keys[e.key()],False)
   e.accept()
  else:super().keyReleaseEvent(e)
 def focusOutEvent(self,e):self.game.held.clear();super().focusOutEvent(e)
 def pump(self):
  now=time.monotonic();dt=max(0,(now-self.last)*1000);self.last=now
  self.advance_time(dt)
  if now-self.last_render>=1/60:self.draw();self.last_render=now
  if self.game.over and self.unreported:
   self.unreported=False;key=str(self.game.count);self.highs[key]=max(int(self.highs.get(key,0)),self.game.score)
   path=self.state_dir/'scores-v2.json';tmp=path.with_suffix('.tmp');tmp.write_text(json.dumps({'high_scores':self.highs,'rules':'gallery2-classic-v2'})+'\n');tmp.replace(path)
  self.log_events()
 def log_events(self):
  if not self.game.events:return
  events,self.game.events=self.game.events,[]
  with (self.state_dir/'events.jsonl').open('a') as f:
   for e in events:
    if e['event']=='ball_move':self.audio.note(e['path'])
    f.write(json.dumps({'wall_time':time.time(),**e})+'\n')
 def draw(self,*_):
  if not hasattr(self,'screen'):return
  img=QImage(96,64,QImage.Format_RGB32);pixels=self.game.pixels(self.ghosts.isChecked(),self.clock_text(),{'count':self.mode.currentIndex()+1} if self.waiting or self.game.over else None);palette=(0xffdce2cb,0xffa3ad90,0xff687254,0xff293121)
  for y in range(64):
   for x in range(96):img.setPixel(x,y,palette[pixels[y*96+x]])
  size=self.screen.size();self.screen.setPixmap(QPixmap.fromImage(img.scaled(size,Qt.KeepAspectRatio,Qt.FastTransformation)))
  state='Left: A · Right: B · Center: Start' if self.waiting else 'Sleeping — center to wake' if not self.game.awake else 'Game over — center restarts; sleep in '+str(max(0,10-int(self.menu_elapsed_ms/1000)))+'s' if self.game.over else 'Playing'
  device='' if self.audio.output is not None else ' · No audio device'
  self.status.setText(f'{state} · Score {self.game.score} · Best {self.highs.get(str(self.game.count),0)}{device}')
 def resizeEvent(self,e):super().resizeEvent(e);self.draw()
 def showEvent(self,e):self.last=time.monotonic();self.timer.start();super().showEvent(e)
 def closeEvent(self,e):self.timer.stop();self.game.held.clear();self.audio.stop();self.log_events();super().closeEvent(e)

if __name__=='__main__':
 import argparse,sys
 from PyQt5.QtWidgets import QApplication
 parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--state-dir',type=Path,default=Path.home()/'.local/share/fitmeter-suite/ball');args=parser.parse_args()
 app=QApplication(sys.argv);window=BallWindow(args.state_dir);window.show();sys.exit(app.exec_())
