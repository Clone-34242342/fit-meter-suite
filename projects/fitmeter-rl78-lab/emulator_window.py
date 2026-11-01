#!/usr/bin/env python3
"""Live window for the original-firmware debugger. Native LCD bus output and approximate firmware PWM playback."""
import argparse,json,sys,subprocess,logging,os
from logging.handlers import RotatingFileHandler
from datetime import datetime
from pathlib import Path
from PyQt5.QtCore import Qt,QEvent,QProcess,QTimer,QElapsedTimer
from PyQt5.QtGui import QFont,QImage,QPixmap
from PyQt5.QtWidgets import QApplication,QWidget,QVBoxLayout,QHBoxLayout,QLabel,QPushButton,QPlainTextEdit,QGroupBox,QGridLayout,QCheckBox,QComboBox,QFileDialog,QScrollArea,QLineEdit
from peripherals import LCD
from audio_output import Audio
from replay import DEFAULT_FIRMWARE
ROOT=Path(__file__).resolve().parent
class Window(QWidget):
    key_names={Qt.Key_Z:'left',Qt.Key_X:'center',Qt.Key_C:'right'}
    def __init__(self,snapshot=None,state_dir=None):
        super().__init__();self.setWindowTitle('Fit Meter Firmware Emulator — Offline Lab');self.resize(1160,960)
        self.state_dir=Path(state_dir) if state_dir else ROOT/'results/interactive-meter';self.state_dir.mkdir(parents=True,exist_ok=True);self.image_path=self.state_dir/'eeprom.bin'
        if not self.image_path.exists():self.image_path.write_bytes(bytes([255])*65536)
        self.closing=False;self.journal=logging.getLogger('fitmeter-window-'+str(id(self)));self.journal.setLevel(logging.INFO);self.journal.propagate=False
        self.journal_handler=RotatingFileHandler(self.state_dir/'emulator-events.jsonl',maxBytes=10000000,backupCount=2);self.journal.addHandler(self.journal_handler)
        self.payload_demo=False;self.device_buttons=[];self.pending_action=None;self.control_result=None;self.preserve_log=False;self.native_sleep=True
        self.restart_after_sync_import=False;self.snapshot=snapshot;self.saved_snapshot=False;self.buffer='';self.held=set();self.paused=False
        outer=QVBoxLayout(self);outer.setContentsMargins(22,20,22,20);outer.setSpacing(14)
        title=QLabel("World's First Fit Meter emulator");f=QFont();f.setPointSize(17);f.setBold(True);title.setFont(f);outer.addWidget(title)
        credits=QLabel('Designed and developed with ❤️ by little_mac');outer.addWidget(credits)
        self.status=QLabel('Starting the actual firmware and 3DS protocol core…');self.status.setWordWrap(True);outer.addWidget(self.status)
        split=QHBoxLayout();outer.addLayout(split,1)
        unit=QGroupBox('Device inputs and display');unit.setFixedWidth(340);unit.setStyleSheet('QLabel,QCheckBox,QComboBox,QFileDialog,QPushButton { font-size:13px; }');left=QVBoxLayout(unit);left.setSpacing(8)
        self.lcd=LCD();self.audio=Audio(self);self.auto_run=False;self.ready=False;self.sleeping=False;self.virtual_ms=0;self.lcd_dirty=False
        self.lcd_panel=QLabel();self.lcd_panel.setAlignment(Qt.AlignCenter);self.lcd_panel.setFixedHeight(220);self.lcd_panel.setStyleSheet('background:#dce2cb;border:7px solid #333b36;border-radius:12px;');left.addWidget(self.lcd_panel)
        self.mode=QComboBox();self.mode.addItem('Normal meter','normal');self.mode.addItem('Factory tests (F1)','factory');self.mode.addItem('Live sensors (F2)','sensor');left.addWidget(self.mode)
        self.display_note=QLabel('Firmware LCD · 96 × 64 grayscale\nSensors and calibration are synthetic.');self.display_note.setWordWrap(True);left.addWidget(self.display_note)
        motion_row=QHBoxLayout();motion_row.addWidget(QLabel('Motion input (simulated):'));self.motion=QComboBox();self.motion.addItems(['Stationary','Walking','Running']);self.motion.currentIndexChanged.connect(self.change_motion);motion_row.addWidget(self.motion);left.addLayout(motion_row)
        motion_note=QLabel('Walking/running feed the original detector.\nAllow about four seconds for warm-up.');motion_note.setWordWrap(True);left.addWidget(motion_note)
        pose_row=QHBoxLayout();pose_row.addWidget(QLabel('Pose preview (synthetic):'));self.pose=QComboBox();self.pose.addItems(['Automatic','Idle','Walking','Running','Goal met']);self.pose.currentIndexChanged.connect(self.preview_pose);pose_row.addWidget(self.pose);left.addLayout(pose_row)
        self.raw_view=QCheckBox('Inspect RAM while LCD is off');self.raw_view.setChecked(True);self.raw_view.toggled.connect(self.draw_lcd);left.addWidget(self.raw_view)
        self.sound_note=QLabel('Sound: PWM playback · native timer clock');self.sound_note.setWordWrap(True);left.addWidget(self.sound_note)
        sound=QPushButton('Preview firmware tone');sound.clicked.connect(self.preview_tone);left.addWidget(sound)
        self.mute=QCheckBox('Mute');self.mute.toggled.connect(lambda muted:self.audio.output.setVolume(0 if muted else 1) if self.audio.output else None);left.addWidget(self.mute)
        self.sleep_button=QPushButton('Sleep display (hold X to wake)');self.sleep_button.clicked.connect(self.sleep_display);left.addWidget(self.sleep_button)
        self.draw_lcd()
        row=QHBoxLayout();self.buttons={}
        for name,key in [('left','Z'),('center','X'),('right','C')]:
            button=QPushButton(key+'\n'+name.title());button.setMinimumHeight(62);button.pressed.connect(lambda n=name:self.button(n,True));button.released.connect(lambda n=name:self.button(n,False));row.addWidget(button);self.buttons[name]=button
        left.addLayout(row);note=QLabel('Z = left   X = center   C = right\nHold X to wake the sleeping display.\nFactory: any button starts tests.\nZ+C, then release, acknowledges errors.\nSide order provisional; sensors synthetic.');note.setWordWrap(True);left.addWidget(note);left.addStretch();split.addWidget(unit)
        right_widget=QWidget();right=QVBoxLayout(right_widget);right_scroll=QScrollArea();right_scroll.setWidgetResizable(True);right_scroll.setFrameShape(0);right_scroll.setWidget(right_widget);split.addWidget(right_scroll,1)
        self.mario_owner=QLabel();self.mario_owner.setWordWrap(True);right.addWidget(self.mario_owner)
        handoff_row=QGridLayout()
        self.mario_handoff_buttons={}
        for i,(label,action) in enumerate([('Send Mario save to 3DS','send'),('Retrieve Mario save from 3DS','receive'),('Use 3DS Activity Log profile','system')]):
            button=QPushButton(label);button.clicked.connect(lambda _=False,a=action:self.mario_handoff(a));handoff_row.addWidget(button,i//2,i%2);self.device_buttons.append(button);self.mario_handoff_buttons[action]=button
        right.addLayout(handoff_row)
        research=QGroupBox('Physical Fit Meter research');research_grid=QGridLayout(research)
        self.sync_note=QLineEdit();self.sync_note.setPlaceholderText('Experiment note: e.g. walking, running, stairs; approximate times')
        research_grid.addWidget(self.sync_note,0,0,1,2)
        for i,(label,action) in enumerate([('Capture meter sync (read-only)','capture'),('Fetch SD sync dumps','fetch'),('Analyze a sync dump','analyze'),('Import dump → PC emulator','import-pc'),('Import dump → 3DS emulator','import-3ds')]):
            b=QPushButton(label);b.clicked.connect(lambda _=False,a=action:self.sync_job(a));self.device_buttons.append(b);research_grid.addWidget(b,1+i//2,i%2)
            if action=='import-3ds':b.setToolTip('Replaces the separate game-profile EEPROM on the 3DS after backing it up. The normal Activity Log save is kept.')
            elif action=='import-pc':b.setToolTip('Imports available sync records into this offline emulator; backs up the existing save and keeps its portrait/profile resources.')
        self.sync_last=QLabel('Capture keeps all exported streams; import is a separate action.');self.sync_last.setWordWrap(True);research_grid.addWidget(self.sync_last,4,0,1,2);right.addWidget(research)
        self.refresh_mario_owner()
        self.mario_owner_timer=QTimer(self);self.mario_owner_timer.timeout.connect(self.refresh_mario_owner);self.mario_owner_timer.start(2000)
        registers=QGroupBox('Actual CPU state');grid=QGridLayout(registers);self.regs={}
        for i,name in enumerate(['PC','AX','BC','DE','HL','SP','PSW','P2','P14','Instructions']):
            label=QLabel(name);value=QLabel('—');value.setFont(QFont('monospace',12));grid.addWidget(label,i//2,(i%2)*2);grid.addWidget(value,i//2,(i%2)*2+1);self.regs[name]=value
        right.addWidget(registers)
        controls=QGridLayout();self.step_buttons=[]
        for column,count in enumerate([1,100,1000]):
            b=QPushButton('CPU +'+str(count));b.clicked.connect(lambda _=False,n=count:self.step(n));controls.addWidget(b,0,column);self.step_buttons.append(b)
        self.speed=QComboBox();self.speed.addItem('¼× speed',0.25);self.speed.addItem('½× speed',0.5);self.speed.addItem('1× speed',1.0);self.speed.setCurrentIndex(2);self.speed.currentIndexChanged.connect(lambda _:self.reset_clock());controls.addWidget(self.speed,1,0)
        self.run_button=QPushButton('Run');self.run_button.clicked.connect(self.toggle_run);controls.addWidget(self.run_button,1,1)
        reset=QPushButton('Restart meter');reset.clicked.connect(self.restart);controls.addWidget(reset,1,2);right.addLayout(controls)
        target_row=QHBoxLayout();target_row.addWidget(QLabel('Control target:'));self.control_target=QComboBox();self.control_target.addItem('Virtual meter (offline)','virtual');self.control_target.addItem('Physical Fit Meter via 3DS','3ds');target_row.addWidget(self.control_target);right.addLayout(target_row)
        actions=QGridLayout();self.control_buttons=[]
        for i,(label,operation) in enumerate([('Register Little Mac','little-mac'),('Pair with fake Wii U','pair'),('Factory reset virtual meter','reset'),('Check registration','inspect'),('Sync clock with fake Wii U','sync'),('Save snapshot','snapshot'),('Restore latest snapshot','restore')]):
            b=QPushButton(label);b.setProperty('meter_operation',operation);b.clicked.connect(lambda _=False,op=operation:self.control(op));actions.addWidget(b,i//2,i%2);self.control_buttons.append(b)
        right.addLayout(actions)
        self.control_target.currentIndexChanged.connect(self.target_changed)
        importer=QPushButton('Import custom data…');self.import_button=importer;importer.clicked.connect(self.import_custom);right.addWidget(importer)
        steps_page=QPushButton('Show steps — native firmware screen');steps_page.clicked.connect(self.show_steps);right.addWidget(steps_page)
        debug_actions=QHBoxLayout()
        self.debug_buttons={}
        for label,index in [('Virtual: new IR session → factory F1',1),('Virtual: new IR session → sensors F2',2)]:
            b=QPushButton(label);b.clicked.connect(lambda _=False,n=index:self.request_debug(n));debug_actions.addWidget(b);self.debug_buttons[index]=b;self.control_buttons.append(b)
        right.addLayout(debug_actions)
        self.hello_button=QPushButton('Hello World — offline RAM code')
        self.hello_button.setToolTip('Debugger-load original RL78 instructions into virtual RAM. This does not prove IR code loading. Restart meter to exit.')
        self.hello_button.clicked.connect(self.hello_world);right.addWidget(self.hello_button)
        self.ball_window=None
        self.ball_button=QPushButton('Ball — offline PC game');self.ball_button.clicked.connect(self.open_ball);right.addWidget(self.ball_button)

        self.device_note=QLabel('3DS bridge: not checked · IR tests start only when clicked');self.device_note.setWordWrap(True);right.addWidget(self.device_note)
        device_actions=QGridLayout()
        for i,(label,operation) in enumerate([('Connect/check 3DS','status'),('3DS: read meter (30s)','identity'),('3DS: sensor debug (30s)','sensor_debug'),('3DS: fetch logs','logs'),('3DS: send/update app','update'),('3DS: stop music','music_off')]):
            b=QPushButton(label);b.clicked.connect(lambda _=False,op=operation:self.device_control(op));device_actions.addWidget(b,i//2,i%2);self.device_buttons.append(b)
        right.addLayout(device_actions)
        self.analysis_button=QPushButton('Analyze saved 3DS IR logs (offline)');self.analysis_button.clicked.connect(self.analyze_capture);right.addWidget(self.analysis_button)
        self.analysis_job=QProcess(self)
        self.analysis_job.readyReadStandardOutput.connect(lambda:self.log.appendPlainText(bytes(self.analysis_job.readAllStandardOutput()).decode(errors='replace')))
        self.analysis_job.readyReadStandardError.connect(lambda:self.log.appendPlainText(bytes(self.analysis_job.readAllStandardError()).decode(errors='replace')))
        self.analysis_job.finished.connect(lambda code,*_: (self.analysis_button.setEnabled(True),self.log.appendPlainText('Offline capture analysis '+('completed.' if code==0 else 'failed; see log.'))))
        self.identity_note=QLabel('Virtual meter · identity not read yet · no physical device connected');self.identity_note.setWordWrap(True);right.addWidget(self.identity_note)
        self.log=QPlainTextEdit();self.log.setReadOnly(True);self.log.setMaximumBlockCount(1000);self.log.setFont(QFont('monospace',10));right.addWidget(self.log,1)
        footer=QLabel('Original firmware executes locally. Byte-level IR and selected hardware boundaries are modeled; 3DS controls use the separate bridge when explicitly selected.');footer.setWordWrap(True);outer.addWidget(footer)
        self.process=QProcess(self);self.process.readyReadStandardOutput.connect(self.stdout);self.process.readyReadStandardError.connect(self.stderr);self.process.finished.connect(self.finished)
        self.mode.currentIndexChanged.connect(lambda _:self.restart())
        self.job=QProcess(self);self.job.readyReadStandardOutput.connect(self.job_stdout);self.job.readyReadStandardError.connect(self.operation_stderr);self.job.finished.connect(self.job_finished);self.job_buffer=''
        self.device_job=QProcess(self);self.device_job.readyReadStandardOutput.connect(self.device_stdout);self.device_job.readyReadStandardError.connect(lambda:self.log.appendPlainText(bytes(self.device_job.readAllStandardError()).decode(errors='replace')));self.device_job.finished.connect(self.device_finished);self.device_buffer=''
        self.wall_clock=QElapsedTimer();self.wall_clock.start();self.clock_anchor=None;self.clock_base=0;self.tick_pending=False
        self.pacing_timer=QTimer(self);self.pacing_timer.setInterval(10);self.pacing_timer.timeout.connect(self.pump);self.pacing_timer.start()
        self.restart_pending=False;QApplication.instance().installEventFilter(self);QTimer.singleShot(0,self.start)
    def analyze_capture(self):
        if self.analysis_job.state()!=QProcess.NotRunning:return
        self.analysis_button.setEnabled(False)
        output=ROOT/'results'/('capture-analysis-'+datetime.now().strftime('%Y%m%d-%H%M%S-%f'))
        self.log.appendPlainText('Replaying saved receive bytes through the original firmware. Report: '+str(output/'report.json'))
        self.analysis_job.start(sys.executable,[str(ROOT/'capture_lab.py'),'--replay-firmware','--output',str(output)])
    def start(self):
        if self.closing:return
        self.motion.blockSignals(True);self.motion.setCurrentIndex(0);self.motion.blockSignals(False);self.step_counter_ready=False;self.saved_step_total=0
        self.pose.blockSignals(True);self.pose.setCurrentIndex(0);self.pose.blockSignals(False)
        self.payload_demo=False;self.run_button.setEnabled(True);self.buffer='';self.paused=False;self.ready=False;self.initial_render=False;self.sleeping=False;self.native_sleep=self.mode.currentData()=='normal';self.virtual_ms=0;self.clock_anchor=None;self.tick_pending=False;self.auto_run=True;self.run_button.setText('Pause');self.lcd=LCD();self.draw_lcd();self.audio.stop();self.held.clear();
        if not self.preserve_log:self.log.clear()
        self.preserve_log=False
        for button in self.buttons.values():button.setStyleSheet('')
        self.set_controls(False);self.status.setText('Starting normal firmware tasks…' if self.mode.currentData()=='normal' else 'Executing offline diagnostic handshake…')
        stamp=datetime.now().strftime('%Y%m%d-%H%M%S-%f');self.session_dir=ROOT/'results'/('gui-'+stamp)
        if self.mode.currentData()=='normal':
            self.session_dir.mkdir(parents=True,exist_ok=True)
            args=['--firmware',str(DEFAULT_FIRMWARE),'--scenario','normal','--debugger','--board-ui','--eeprom-in',str(self.image_path),'--eeprom-out',str(self.image_path),'--max-steps','1000000000000','--motion','stationary']
            from rtc_runtime import load_clock
            args+=['--clock',load_clock(self.image_path.with_suffix('.rtc.json')).isoformat(timespec='seconds')]
            profile_path=self.image_path.with_suffix('.profile.json')
            if profile_path.exists():
                profile=json.loads(profile_path.read_text())
                if 'steps' in profile:args+=['--steps',str(profile['steps'])];self.saved_step_total=profile['steps']
            self.process.start(str(ROOT/'fitmeter-lab'),args)
        else:
            self.process.start(sys.executable,['-u',str(ROOT/'bridge_replay.py'),'--debugger','--board-ui','--debug-page',self.mode.currentData(),'--eeprom-in',str(self.image_path),'--eeprom-out',str(self.image_path),'--output',str(self.session_dir)])
    def open_ball(self):
        from ball_window import BallWindow
        if self.ball_window is None:self.ball_window=BallWindow(self.state_dir/'ball',clock_path=self.image_path.with_suffix('.rtc.json'))
        self.ball_window.show();self.ball_window.raise_();self.ball_window.activateWindow()
    def hello_world(self):
        if not self.ready or self.payload_demo or self.mode.currentData()!='normal' or self.control_target.currentData()!='virtual':return
        self.payload_demo=True;self.auto_run=False;self.initial_render=False;self.sleeping=False;self.native_sleep=False;self.tick_pending=False
        self.display_note.setText('Custom RL78 RAM program · 96 × 64 LCD\nStock meter tasks are paused.\nRestart meter to return.')
        self.audio.stop();self.run_button.setText('Pause');self.run_button.setEnabled(False)
        self.log.appendPlainText('Hello World: debugger-loaded RL78 RAM program, original LCD drivers. IR code execution is NOT proven. Restart meter to exit.')
        self.paused=False;self.set_controls(False);self.send('payload hello')
    def preview_pose(self,index):
        if self.ready and self.mode.currentData()=='normal':self.send('pose auto' if index==0 else 'pose '+str(index-1))
    def change_motion(self,index):
        if not self.ready or self.mode.currentData()!='normal':return
        self.pose.blockSignals(True);self.pose.setCurrentIndex(0);self.pose.blockSignals(False)
        self.send('motion '+str(index))
        if index:
            self.send('page steps')
            if not self.auto_run:self.toggle_run()
        self.log.appendPlainText('Simulated motion: '+['stationary','walking','running'][index]+'. Counts come from the original firmware detector.')
    def save_step_total(self,total):
        if not self.step_counter_ready or total==self.saved_step_total:return
        path=self.image_path.with_suffix('.profile.json')
        profile=json.loads(path.read_text()) if path.exists() else {}
        profile.update(steps=total,steps_source='native detector; simulated accelerometer')
        temp=path.with_suffix('.tmp');temp.write_text(json.dumps(profile,indent=2)+'\n');os.replace(temp,path);self.saved_step_total=total
    def import_custom(self):
        path,_=QFileDialog.getOpenFileName(self,'Import virtual Fit Meter data',str(ROOT/'assets'),'Meter data (*.json *.png *.bin);;All files (*)')
        if not path:return
        try:
            from custom_data import load_import
            load_import(path)
        except Exception as error:self.log.appendPlainText('Import rejected: '+str(error));return
        self.import_path=path;self.control('import')
    def show_steps(self):
        if self.ready and self.mode.currentData()=='normal':
            self.send('page steps');self.log.appendPlainText('Debugger selected original step page (mode 6); registration unchanged. Use Motion input to walk/run; stationary input should not add steps.')
            if not self.auto_run:self.toggle_run()
    def sleep_display(self):
        if not self.ready:return
        if self.mode.currentData()=='normal':
            self.send('sleep');self.audio.stop()
            if not self.auto_run:self.toggle_run()
            return
        self.sleeping=True;self.audio.stop();self.draw_lcd();self.status.setText('Emulator display asleep — hold X / center to wake.');self.log.appendPlainText('Lab display sleep. Firmware continues sampling; native hold event 4 wakes display.')
        if not self.auto_run:self.toggle_run()
    def reset_clock(self):
        self.clock_anchor=None
    def pump(self):
        if self.closing or not self.auto_run or not self.ready or not self.paused or self.tick_pending:return
        wall=self.wall_clock.elapsed()
        if self.clock_anchor is None:self.clock_anchor=wall;self.clock_base=self.virtual_ms;return
        wanted=self.clock_base+(wall-self.clock_anchor)*self.speed.currentData()
        delta=int(wanted-self.virtual_ms)
        if delta>0:self.advance(min(delta,20))
    def advance(self,milliseconds=20):
        if not self.paused or self.tick_pending:return
        self.tick_pending=True;self.paused=False;self.set_controls(False);self.send('tick '+str(milliseconds))
    def draw_lcd(self,*args):
        if self.sleeping or self.native_sleep:
            self.lcd_panel.setPixmap(QPixmap());self.lcd_panel.setText('Sleeping\nHold X / center');return
        self.lcd_panel.setText('')
        pixels=self.lcd.pixels(raw=self.raw_view.isChecked());img=QImage(96,64,QImage.Format_RGB32)
        colors=[0xffdce2cb,0xffa3ad90,0xff687254,0xff293121]
        for y in range(64):
            for x in range(96):img.setPixel(x,y,colors[pixels[y*96+x]])
        self.lcd_panel.setPixmap(QPixmap.fromImage(img).scaled(288,192,Qt.KeepAspectRatio,Qt.FastTransformation))
    def toggle_run(self):
        self.auto_run=not self.auto_run;self.run_button.setText('Pause' if self.auto_run else 'Run')
        if not self.auto_run:self.audio.stop()
        self.reset_clock()
    def preview_tone(self):
        result=subprocess.run([str(ROOT/'fitmeter-lab'),'--firmware',str(DEFAULT_FIRMWARE),'--scenario','buzzer','--subcommand','24','--max-steps','2000'],capture_output=True,text=True,check=True)
        for line in result.stdout.splitlines():
            e=json.loads(line)
            if e.get('event')=='buzzer_pwm':self.handle(e)
        self.sound_note.setText('Firmware tone preview · 0.4 s host duration\nPitch uses the selected timer clock; piezo acoustics approximated')
        QTimer.singleShot(400,self.audio.stop)
    def set_controls(self,enabled):
        enabled=enabled and not self.payload_demo
        # A debugger command queues behind the in-flight tick on the same stdin.
        # Availability must not follow the 10 ms pacing/paused transitions.
        self.hello_button.setEnabled(self.ready and not self.payload_demo and self.mode.currentData()=='normal' and self.control_target.currentData()=='virtual')

        self.motion.setEnabled(self.ready and self.mode.currentData()=='normal');self.pose.setEnabled(self.ready and self.mode.currentData()=='normal')
        for button in self.step_buttons:button.setEnabled(enabled)
        for button in self.buttons.values():button.setEnabled(self.ready and not self.payload_demo)
    def send(self,line):
        if self.process.state()==QProcess.Running:self.process.write((line+'\n').encode())
    def step(self,count):
        if not self.paused:return
        self.paused=False;self.set_controls(False);self.status.setText('Executing '+str(count)+' firmware instructions…');self.send('step '+str(count))
    def button(self,name,pressed):
        if not self.ready or self.payload_demo:return
        if (self.sleeping or self.native_sleep) and name!='center' and pressed:return
        if pressed:self.held.add(name)
        else:self.held.discard(name)
        self.send('key '+name+(' down' if pressed else ' up'))
    def eventFilter(self,obj,event):
        if self.ball_window is not None and self.ball_window.isVisible() and (QApplication.activeWindow()==self.ball_window or obj is self.ball_window or (isinstance(obj,QWidget) and self.ball_window.isAncestorOf(obj))):
            return super().eventFilter(obj,event)

        if event.type() in (QEvent.KeyPress,QEvent.KeyRelease) and event.key() in self.key_names:
            if not event.isAutoRepeat():self.button(self.key_names[event.key()],event.type()==QEvent.KeyPress)
            return True
        if event.type()==QEvent.ApplicationDeactivate:
            for name in list(self.held):self.button(name,False)
        return super().eventFilter(obj,event)
    def stdout(self):
        self.buffer+=bytes(self.process.readAllStandardOutput()).decode(errors='replace')
        while '\n' in self.buffer:
            line,self.buffer=self.buffer.split('\n',1)
            try:event=json.loads(line)
            except ValueError:self.log.appendPlainText(line);continue
            self.handle(event)
    def handle(self,e):
        kind=e.get('event')
        if kind not in ('firmware_button_event','firmware_ui_event') or e.get('value'):
            self.journal.info(json.dumps(e,separators=(',',':')))
        if kind=='debugger_paused':
            self.paused=True;self.ready=True;self.set_controls(True)
            for label,key in [('PC','pc'),('AX','ax'),('BC','bc'),('DE','de'),('HL','hl'),('SP','sp'),('PSW','psw'),('P2','port2'),('P14','port14')]:self.regs[label].setText(f"{e[key]:05X}" if label=='PC' else f"{e[key]:04X}")
            self.regs['Instructions'].setText(str(e['steps']));self.status.setText(('Emulator display asleep — hold X / center to wake.' if self.sleeping or self.native_sleep else f"{'Running' if self.auto_run else 'Paused'} · firmware PC {e['pc']:05X} · original button handlers active"))
            if self.payload_demo:self.status.setText('Hello World in virtual RL78 RAM — debugger-loaded, not an IR exploit. Restart meter to exit.')
            if self.lcd_dirty:self.draw_lcd();self.lcd_dirty=False
            if self.initial_render and e['steps']<180000:QTimer.singleShot(0,lambda:self.step(10000))
            else:self.initial_render=False
            if self.snapshot and not self.saved_snapshot and self.virtual_ms>=100 and (any(self.lcd.ram) or self.native_sleep):
                self.saved_snapshot=True;QTimer.singleShot(150,lambda:self.grab().save(str(self.snapshot)))
        elif kind=='ram_payload_complete':
            self.status.setText('Hello World ran in virtual RL78 RAM. Offline debugger loader; IR execution not proven. Restart meter to exit.')
            self.log.appendPlainText('RAM program completed at PC '+hex(e['pc'])+'; LCD pixels came from native CPU/SPI execution.')
        elif kind=='lcd_bus':
            self.lcd.transfer(e['data'],bytes.fromhex(e['hex']));self.lcd_dirty=True
        elif kind=='buzzer_pwm':
            frequency=e.get('clock_hz',e.get('clock_hz_assumed',8000000))/e['period'];
            if not (self.sleeping or self.native_sleep):self.audio.tone(frequency,e['duty_ticks']/e['period'])
            self.sound_note.setText(f'Firmware PWM: {frequency:.1f} Hz (selected timer clock)')
        elif kind=='buzzer_off':self.audio.stop();self.sound_note.setText('Sound: idle · native sequencer active')
        elif kind=='normal_ui_mode':
            self.native_mode=e['value'];self.native_sleep=e['value'] in (17,18);self.draw_lcd();self.log.appendPlainText('Native normal UI mode: '+str(e['value']))
        elif kind=='normal_meter_ready':
            self.step_counter_ready=True;self.log.appendPlainText('Normal firmware tasks started without diagnostic entry. Hold X to wake.')
        elif kind=='clock_state':
            if self.payload_demo:return
            from rtc_runtime import save_clock
            save_clock(self.image_path.with_suffix('.rtc.json'),datetime(e['year'],e['month'],e['day'],e['hour'],e['minute'],e['second'],(e['virtual_ms']%1000)*1000))
        elif kind=='board_state':
            if self.payload_demo:return
            self.virtual_ms=e['virtual_ms'];self.tick_pending=False
            if self.mode.currentData()=='normal' and 'virtual_step_count' in e:
                total=e['virtual_step_count'];motion=e.get('motion_mode',0)
                self.display_note.setText('Firmware LCD · 96 × 64 grayscale\nSteps: '+str(total)+' · '+['stationary','simulated walking','simulated running'][motion]+'\nPressure and calibration remain synthetic.')
                self.save_step_total(total)
        elif kind=='firmware_button_event' and e['value']:
            self.log.appendPlainText('Native button event '+str(e['value'])+' (1 right, 2 left, 3 center release, 4 center hold).')
            if self.sleeping and e['value']==4:
                self.sleeping=False;self.draw_lcd();self.status.setText('Awake — native center-hold event received.');self.log.appendPlainText('Display woke from native center-hold event 4.')
        elif kind=='native_step_total':self.log.appendPlainText('Firmware counted '+str(e['total'])+' steps (change '+str(e['delta'])+').')
        elif kind=='sensor_refresh_state':self.log.appendPlainText('Sensor refresh '+('paused' if e['value'] else 'resumed')+' by firmware.')
        elif kind=='factory_state':self.log.appendPlainText('Native factory test state: '+str(e['value'])+' (synthetic hardware; failures are expected).')
        elif kind=='firmware_factory_complete':self.log.appendPlainText('Factory sequence ended in native STOP. Restart handshake to begin again.')
        elif kind=='factory_entry':self.log.appendPlainText('Original firmware reached factory tests D143.')
        elif kind=='button':
            self.log.appendPlainText(f"{e['name'].upper()} {'DOWN' if e['pressed'] else 'UP'} → GPIO {e['address']:05X} = {e['value']:02X}")
            self.buttons[e['name']].setStyleSheet('background:#b5d6ba;' if e['pressed'] else '')
        elif kind in ('captured_ir_transmit','injected_ir_receive'):self.log.appendPlainText(('METER → PEER  ' if kind=='captured_ir_transmit' else 'PEER → METER  ')+e['hex'])
        elif kind=='prerequisite_write':self.log.appendPlainText(f"PC {e['pc']:05X} writes [{e['address']:05X}] = {e['value']:02X}")
        elif kind=='live_sensor_entry':self.log.appendPlainText('Original firmware reached live-sensor entry D20E.')
        elif kind=='summary':self.audio.stop();self.ready=False;self.auto_run=False;self.log.appendPlainText('Stopped: '+e['stop']);self.status.setText('Execution stopped: '+e['stop']);self.set_controls(False)
    def refresh_mario_owner(self):
        sys.path.insert(0,str(ROOT.parent/'sm64-fitmeter'))
        from handoff import default_state,owner
        state=default_state();marker=owner(state);where='3DS' if marker.get('owner')=='3ds' else 'this PC'
        note=' · separate 3DS copy pending' if marker.get('remote_copy_pending') else ''
        self.mario_owner.setText('Mario meter save: '+where+note+' · manual transfers')
        self.mario_owner.setToolTip(str(state/'mario-meter.eeprom.bin'))
    def mario_handoff(self,action):
        if self.device_job.state()!=QProcess.NotRunning:return
        for b in self.device_buttons+self.control_buttons:b.setEnabled(False)
        self.control_target.setEnabled(False)
        self.device_buffer='';self.device_note.setText('Mario save: '+action+'…')
        self.device_job.start(sys.executable,['-u',str(ROOT.parent/'sm64-fitmeter/transfer_3ds.py'),action,'--json'])
    def sync_job(self,action):
        if self.device_job.state()!=QProcess.NotRunning:return
        path=None
        if action in ('analyze','import-pc','import-3ds'):
            selected,_=QFileDialog.getOpenFileName(self,'Choose the physical meter sync dump',str(self.state_dir/'3ds-captures'),'Meter sync dump (*.fmd)')
            if not selected:return
            try:
                from sync_capture import parse
                capture=parse(Path(selected).read_bytes())
                if action.startswith('import') and not capture['complete']:raise ValueError('Partial captures are for analysis; complete a full sync before importing.')
            except Exception as e:self.device_note.setText('Sync dump: '+str(e));return
            path=selected
        if action=='import-pc':
            self.auto_run=False;self.ready=False;self.audio.stop();self.send('quit')
            if self.process.state()!=QProcess.NotRunning and not self.process.waitForFinished(2000):
                self.device_note.setText('Offline emulator is still saving; retry after it stops.');return
            self.restart_after_sync_import=True
        for b in self.device_buttons+self.control_buttons:b.setEnabled(False)
        self.control_target.setEnabled(False);self.device_buffer=''
        out=self.state_dir/'3ds-captures'/('sync-'+datetime.now().strftime('%Y%m%d-%H%M%S-%f'))
        args=['-u',str(ROOT/'sync_capture.py'),action,'--output',str(out)]
        if path:args+=['--dump',path]
        if action=='import-pc':args+=['--image',str(self.image_path)]
        if self.sync_note.text().strip():args+=['--note',self.sync_note.text().strip()]
        self.device_note.setText('Physical meter: '+action+'…');self.device_job.start(sys.executable,args)
    def device_control(self,operation):
        if self.device_job.state()!=QProcess.NotRunning:return
        for b in self.device_buttons:b.setEnabled(False)
        for b in self.control_buttons:b.setEnabled(False)
        self.control_target.setEnabled(False)
        stamp=datetime.now().strftime('%Y%m%d-%H%M%S-%f');out=self.state_dir/'3ds-captures'/stamp
        self.device_buffer='';self.device_note.setText('3DS bridge: '+operation+'…')
        self.device_job.start(sys.executable,['-u',str(ROOT/'device_control.py'),operation,'--output',str(out)])
    def device_finished(self,*unused):
        for b in self.device_buttons:b.setEnabled(True)
        self.refresh_mario_owner()
        text=self.device_note.text();self.control_target.setEnabled(True);self.target_changed();self.device_note.setText(text)
        if self.restart_after_sync_import:
            self.restart_after_sync_import=False;self.preserve_log=True;self.start()
    def device_stdout(self):
        self.device_buffer+=bytes(self.device_job.readAllStandardOutput()).decode(errors='replace')
        while '\n' in self.device_buffer:
            line,self.device_buffer=self.device_buffer.split('\n',1)
            try:e=json.loads(line)
            except ValueError:self.log.appendPlainText(line);continue
            self.journal.info(json.dumps(e));kind=e.get('event')
            if kind=='sync_capture_saved':
                self.sync_last.setText(Path(e['path']).name+' · '+('COMPLETE' if e['complete'] else 'PARTIAL (research only)'))
                self.device_note.setText('Meter dump saved: '+e['path'])
            elif kind=='sync_result':
                self.device_note.setText(('Meter data: ' if e.get('ok') else 'Meter data failed: ')+e.get('message',''))
            elif kind=='handoff_result':
                self.device_note.setText(('Mario save: ' if e.get('ok') else 'Mario save transfer failed: ')+e.get('message',''))
                self.refresh_mario_owner()
            elif kind=='device_status':
                result=e['result'];online=result.get('ok') and result.get('online');self.device_note.setText('3DS bridge: '+('online · '+str(result.get('device',{}).get('app_version','')) if online else 'offline · open Fit Meter Bridge on 3DS'))
            elif kind=='device_window':
                if e.get('active'):self.device_note.setText(e.get('message','3DS operation active'))
            elif kind=='device_update':self.device_note.setText(e['message'])
            elif kind=='device_result':
                result=e['result'];plan=result.get('plan',{});self.device_note.setText('Physical result: '+plan.get('stage',('command acknowledged' if result.get('ok') else result.get('error','failed')))+' · see saved logs')
            elif kind=='device_error':self.device_note.setText(e['message'])
            self.log.appendPlainText('3DS '+json.dumps(e))
    def request_debug(self,index):
        if self.control_target.currentData()=='3ds':self.device_control('factory_debug' if index==1 else 'sensor_debug')
        else:self.mode.setCurrentIndex(index)
    def target_changed(self,*unused):
        self.hello_button.setEnabled(self.ready and not self.payload_demo and self.mode.currentData()=='normal' and self.control_target.currentData()=='virtual')

        physical=self.control_target.currentData()=='3ds'
        self.mode.setEnabled(not physical)
        for index,button in self.debug_buttons.items():button.setText(('Physical: factory debug F1' if index==1 else 'Physical: live sensors F2') if physical else ('Virtual: new IR session → factory F1' if index==1 else 'Virtual: new IR session → sensors F2'))
        for b in self.control_buttons:
            op=b.property('meter_operation')
            if op=='reset':b.setText('Factory reset physical meter' if physical else 'Factory reset virtual meter')
            elif op=='little-mac':b.setText('Register Little Mac on physical meter' if physical else 'Register Little Mac')
            elif op=='sync':b.setText('Sync physical meter clock' if physical else 'Sync clock with fake Wii U')
            b.setEnabled(not physical or b.property('meter_operation') not in ('snapshot','restore'))
        self.import_button.setEnabled(not physical)
        self.device_note.setText('Target: physical Fit Meter via 3DS. Select an action; connection alone sends no commands.' if physical else 'Target: virtual meter. Operations stay on this computer.')
    def operation_stderr(self):
        message=bytes(self.job.readAllStandardError()).decode(errors='replace')
        self.log.appendPlainText(message);self.journal.error(json.dumps({'event':'operation_error','message':message}))
    def ensure_registration_profile(self):
        from recorded_registration import load_profile,default_profile
        try:load_profile(default_profile());return True
        except (OSError,ValueError):pass
        path,_=QFileDialog.getOpenFileName(self,'Choose your saved Mii registration profile',str(Path.home()),'Captured registration (registration.json *.json)')
        if not path:return False
        try:load_profile(path)
        except (OSError,ValueError) as e:self.log.appendPlainText('Invalid registration profile: '+str(e));return False
        os.environ['FITMETER_REGISTRATION_PROFILE']=path
        config=Path(os.environ.get('XDG_CONFIG_HOME',Path.home()/'.config'))/'fitmeter-suite/config.json'
        try:values=json.loads(config.read_text())
        except (OSError,ValueError):values={}
        values['registration_profile']=path;config.parent.mkdir(parents=True,exist_ok=True);config.write_text(json.dumps(values,indent=2)+'\n')
        return True
    def control(self,operation):
        if operation=='little-mac' and not self.ensure_registration_profile():return
        if self.control_target.currentData()=='3ds':
            mapping={'pair':'pair','little-mac':'little-mac','reset':'factory_reset','sync':'sync','inspect':'identity'}
            if operation in mapping:self.device_control(mapping[operation])
            return
        if self.job.state()!=QProcess.NotRunning or self.pending_action:return
        self.pending_action=operation;self.control_result=None;self.auto_run=False;self.ready=False;self.audio.stop();self.set_controls(False)
        for b in self.control_buttons:b.setEnabled(False)
        self.mode.setEnabled(False);self.status.setText('Preparing virtual-meter '+operation+'…')
        if self.process.state()==QProcess.Running:self.send('quit')
        else:self.begin_control()
    def begin_control(self):
        operation=self.pending_action;self.pending_action=None;self.control_result=None;self.job_buffer=''
        self.control_output=self.state_dir/('operation-'+datetime.now().strftime('%Y%m%d-%H%M%S-%f'))
        self.log.appendPlainText('VIRTUAL METER OPERATION: '+operation)
        args=['-u',str(ROOT/'meter_control.py'),operation,'--image',str(self.image_path),'--output',str(self.control_output)]
        if operation=='import':args+=['--import-file',self.import_path]
        self.job.start(sys.executable,args)
    def job_stdout(self):
        self.job_buffer+=bytes(self.job.readAllStandardOutput()).decode(errors='replace')
        while '\n' in self.job_buffer:
            line,self.job_buffer=self.job_buffer.split('\n',1)
            try:e=json.loads(line)
            except ValueError:self.log.appendPlainText(line);continue
            if e.get('event')=='control_complete':
                self.control_result=e
                if 'identity' in e:
                    registered=(e.get('registration_profile') or 'fake Wii U')+' registration verified' if e['registration_identity_verified'] else 'unpaired / custom identity'
                    assets=('game text + personal Mii installed' if e.get('custom_portrait') else 'game text + sample Mii installed') if e.get('display_assets_initialized') else 'display assets missing'
                    self.identity_note.setText('Identity: '+e['identity']+' · '+registered+' · '+assets)
                self.log.appendPlainText('Verified virtual operation: '+json.dumps(e))
            elif e.get('event')=='actual_3ds_transmit':self.log.appendPlainText('FAKE WII U → METER  '+e['hex'])
            else:self.handle(e)
    def job_finished(self,code,*args):
        if self.closing:return
        self.job_stdout()
        success=code==0 and self.control_result and self.control_result.get('passed')
        self.log.appendPlainText('Virtual operation '+('completed.' if success else 'failed; see log.'))
        for b in self.control_buttons:b.setEnabled(True)
        self.mode.setEnabled(True);self.mode.blockSignals(True);self.mode.setCurrentIndex(0);self.mode.blockSignals(False)
        self.preserve_log=True;self.start();self.target_changed()
    def stderr(self):self.log.appendPlainText(bytes(self.process.readAllStandardError()).decode(errors='replace'))
    def restart(self):
        self.ready=False;self.auto_run=False;self.audio.stop();self.set_controls(False)
        if self.process.state()==QProcess.Running:self.restart_pending=True;self.send('quit')
        else:self.start()
    def finished(self,*args):
        if self.closing:return
        self.paused=False;self.ready=False;self.audio.stop();self.set_controls(False)
        if self.pending_action:QTimer.singleShot(0,self.begin_control)
        elif self.restart_pending:self.restart_pending=False;QTimer.singleShot(0,self.start)
    def closeEvent(self,event):
        QApplication.instance().removeEventFilter(self)
        if self.ball_window is not None:
            ball=self.ball_window;self.ball_window=None;ball.close()

        self.closing=True;self.pacing_timer.stop()
        if self.analysis_job.state()!=QProcess.NotRunning:self.analysis_job.terminate();self.analysis_job.waitForFinished(1500)
        if self.device_job.state()==QProcess.Running:self.device_job.terminate();self.device_job.waitForFinished(1500)
        self.restart_pending=False;self.pending_action=None;self.auto_run=False;self.audio.close();
        if self.job.state()==QProcess.Running:self.job.terminate();self.job.waitForFinished(1500)
        self.send('quit')
        if not self.process.waitForFinished(1500):self.process.terminate();self.process.waitForFinished(1000)
        self.journal.removeHandler(self.journal_handler);self.journal_handler.close()
        event.accept()
def main():
    p=argparse.ArgumentParser();p.add_argument('--snapshot',type=Path);p.add_argument('--state-dir',type=Path);a=p.parse_args()
    app=QApplication(sys.argv);app.setApplicationName('fit-meter-firmware-emulator');app.setDesktopFileName('fit-meter-firmware-emulator');window=Window(a.snapshot,a.state_dir);window.show();sys.exit(app.exec_())
if __name__=='__main__':main()
