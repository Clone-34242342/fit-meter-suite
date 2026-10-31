#!/usr/bin/env python3
"""Offscreen UI integration with original firmware and temporary saves only."""
import os
os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
import json,tempfile,time
from pathlib import Path
from PyQt5.QtWidgets import QApplication
from PyQt5.QtTest import QTest
from PyQt5.QtCore import Qt
from emulator_window import Window,ROOT
app=QApplication([]);checks=[]
with tempfile.TemporaryDirectory(prefix='fitmeter-gui-test-') as td:
    w=Window(state_dir=td);w.show()
    def until(check,seconds=12):
        end=time.monotonic()+seconds
        while not check() and time.monotonic()<end:app.processEvents();QTest.qWait(5)
        assert check(),(w.status.text(),w.virtual_ms,w.log.toPlainText()[-500:])
    def operation(name):
        w.control(name);until(lambda:w.control_result and w.control_result.get('operation')==name and w.ready)
        assert w.control_result['passed'];return w.control_result
    def wake():
        QTest.keyPress(w,Qt.Key_X);until(lambda:not w.native_sleep);QTest.keyRelease(w,Qt.Key_X)
    try:
        until(lambda:w.virtual_ms>300);assert w.native_mode==2 and w.mode.currentData()=='normal'
        assert operation('pair')['identity']=='112233445566778800'
        until(lambda:w.virtual_ms>300);assert w.native_sleep
        assert 'Original firmware reached' not in w.log.toPlainText();checks.append('Normal meter default')
        QTest.keyPress(w,Qt.Key_X);QTest.qWait(70);app.processEvents();QTest.keyRelease(w,Qt.Key_X);QTest.qWait(150);app.processEvents();assert w.native_sleep;checks.append('Short center press does not wake')
        wake();checks.append('Original firmware center-hold wake')
        w.sleep_display();until(lambda:w.native_sleep);wake();checks.append('Sleep button uses native mode 18 and wakes again')
        assert operation('pair')['identity']=='112233445566778800';checks.append('Live fake pairing plus independent readback')
        assert operation('sync')['passed'];assert w.image_path.with_suffix('.rtc.json').exists();checks.append('Clock sync control persists native readback')
        custom=Path(td)/'custom.json';custom.write_text(json.dumps({'format':'fitmeter-custom-v1','steps':23456}));w.import_path=str(custom);operation('import');wake();w.show_steps();until(lambda:getattr(w,'native_mode',None)==6);assert '23456' in w.display_note.text();checks.append('Custom import drives native step screen')
        baseline=w.saved_step_total;w.motion.setCurrentIndex(1);until(lambda:w.saved_step_total>=baseline+7,seconds=10);w.motion.setCurrentIndex(0);QTest.qWait(1500);app.processEvents();saved=w.saved_step_total;assert saved>baseline;w.grab().save(str(ROOT/'steps-running-screen.png'));w.restart();until(lambda:w.ready and w.virtual_ms>100);assert w.saved_step_total==saved;assert w.motion.currentIndex()==0;checks.append('Original detector counts walking and preserves total across restart')
        until(lambda:w.virtual_ms>500);w.grab().save(str(ROOT/'normal-paired-screen.png'))
        operation('snapshot');assert operation('reset')['identity']=='ff'*9;checks.append('Native reset verifies erased identity')
        assert operation('restore')['identity']=='112233445566778800';assert len(w.journal.handlers)==1;checks.append('Snapshot restore updates identity')
        old=w.session_dir;w.mode.setCurrentIndex(1);until(lambda:w.session_dir!=old and w.virtual_ms>200)
        QTest.keyPress(w,Qt.Key_X);QTest.qWait(120);app.processEvents();QTest.keyRelease(w,Qt.Key_X)
        until(lambda:'factory test state: 8' in w.log.toPlainText());checks.append('Native factory navigation')
        w.grab().save(str(ROOT/'factory-test-screen.png'))
        old=w.session_dir;w.mode.setCurrentIndex(2);until(lambda:w.session_dir!=old and w.virtual_ms>200)
        w.sleep_display();assert w.sleeping;QTest.keyPress(w,Qt.Key_X);until(lambda:not w.sleeping);QTest.keyRelease(w,Qt.Key_X);checks.append('Diagnostic display-sleep wrapper wakes from native hold event')
    finally:w.close()
report={'passed':len(checks),'checks':checks,'physical_hardware_used':False,'temporary_saves_only':True,'normal_full_boot_claimed':False,'full_game_initialization_complete':False}
(ROOT/'results/gui-controls-report.json').write_text(json.dumps(report,indent=2)+'\n');print(json.dumps(report))
