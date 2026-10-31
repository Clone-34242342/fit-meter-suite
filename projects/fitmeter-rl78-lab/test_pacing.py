#!/usr/bin/env python3
"""Check real elapsed pacing, including repeated input acknowledgements."""
import os
os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
import json,tempfile,time
from PyQt5.QtWidgets import QApplication
from PyQt5.QtTest import QTest
from PyQt5.QtCore import Qt
from emulator_window import Window,ROOT
app=QApplication([])
with tempfile.TemporaryDirectory() as td:
 w=Window(state_dir=td);w.show();deadline=time.monotonic()+10
 while not w.ready and time.monotonic()<deadline:app.processEvents();QTest.qWait(5)
 assert w.ready
 def measure(seconds,keys=False):
  start=time.monotonic();virtual=w.virtual_ms;last=0
  while time.monotonic()-start<seconds:
   elapsed=time.monotonic()-start
   if keys and elapsed-last>.06:
    QTest.keyPress(w,Qt.Key_Z);QTest.keyRelease(w,Qt.Key_Z);last=elapsed
   app.processEvents();QTest.qWait(5)
  return (w.virtual_ms-virtual)/(1000*(time.monotonic()-start))
 try:
  normal=measure(1.2,True);assert .75<normal<1.15,normal
  w.speed.setCurrentIndex(0);quarter=measure(1.2,True);assert .13<quarter<.36,quarter
  w.toggle_run();before=w.virtual_ms;QTest.qWait(150);app.processEvents();assert w.virtual_ms-before<=20
  report={'normal_ratio':normal,'quarter_ratio':quarter,'inputs_do_not_accelerate':True,'pause_verified':True};(ROOT/'results/pacing-report.json').write_text(json.dumps(report,indent=2)+'\n');print(report)
 finally:w.close()
