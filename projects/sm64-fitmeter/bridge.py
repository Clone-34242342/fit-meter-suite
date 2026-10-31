#!/usr/bin/env python3
"""Local SM64 telemetry → original Fit Meter firmware → actual LCD pixels.
No IR transmission. Uses its own virtual EEPROM, never the user's live meter save.
"""
import argparse,json,os,queue,shutil,signal,socket,struct,subprocess,sys,threading,time,math
from collections import deque
from pathlib import Path
from datetime import datetime
from zoneinfo import ZoneInfo
ROOT=Path(__file__).resolve().parent;LAB=ROOT.parent/'fitmeter-rl78-lab';sys.path.insert(0,str(LAB))
from replay import DEFAULT_FIRMWARE
from peripherals import LCD,pwm_pcm
ZONE=ZoneInfo('America/New_York')
# ROM level IDs: 1 SM64 unit = 1 cm. These are explicit fictional ambient estimates.
TEMPERATURE_PROFILES=json.loads((ROOT/'temperature_profiles.json').read_text())['areas']
TEMPERATURE={(p['level'],p['area']):(p['base_f']-32)*5/9 for p in TEMPERATURE_PROFILES}
# Fictional world-space bases, metres at each stage's Y=0; not Nintendo canon.
# Include the separate final Bowser arena so entering the fight keeps its base.
BASE_ALTITUDE_M={15:1500,21:2500,31:2000,34:2500}
def environment(level,area,y,burning=False):
    local_height=y*.01
    height=max(-500,min(9000,BASE_ALTITUDE_M.get(level,0)+local_height))
    pa=round(101325*max(.05,1-height/44330)**5.255)
    ambient=TEMPERATURE.get((level,area),22)-(max(local_height,0)*.0065)
    if burning:ambient=120 # actual sensor saturates, not an imaginary unlimited barometer
    return max(30000,min(110000,pa)),max(-400,min(850,round(ambient*10))),height
class GameState:
    def __init__(self,state=None):
        self.day='';self.steps=0;self.minute='';self.met_sum=0.;self.seconds=0.;self.last_seen=0.;self.pid=0;self.last_count=0;self.seq=-1;self.last=None;self.samples=deque()
        if state:
            self.day=state.get('day','');self.steps=state.get('steps',0)
    def update(self,line,now=None):
        now=time.monotonic() if now is None else now
        a=line.split()
        if len(a)!=16 or a[0]!='FM1':raise ValueError('bad telemetry')
        pid,seq,count,level,area,action,flags,anim=map(int,a[1:9]);speed,x,y,z=map(float,a[9:13]);paused,burning,buttons=map(int,a[13:16])
        if not all(math.isfinite(v) for v in (speed,x,y,z)):raise ValueError('nonfinite telemetry')
        if pid==self.pid and seq<=self.seq:return False
        if pid==self.pid and count>=self.last_count and self.last_seen and now-self.last_seen<5:self.steps+=min(count-self.last_count,100)
        self.pid=pid;self.seq=seq;self.last_count=count;self.last_seen=now
        # Animation step cadence is authoritative; moving/falling/sliding flags alone never add steps.
        activity=0 if paused else (2 if speed>=24 else 1) if now-getattr(self,'last_step',-99)<.85 else 0
        if self.last and count>self.last['count'] and pid==self.last['pid']:
            self.last_step=now;activity=2 if speed>=24 else 1
        if paused:activity=0
        pa,temp,height=environment(level,area,y,burning)
        self.last={'pid':pid,'seq':seq,'count':count,'level':level,'area':area,'action':action,'animation':anim,'speed':speed,'position':[x,y,z],'paused':bool(paused),'activity':activity,'pressure_pa':pa,'temperature_tenths_c':temp,'height_m':height,'level_base_height_m':BASE_ALTITUDE_M.get(level,0),'local_height_m':y*.01,'buttons':buttons}
        return True
    def sample(self,dt,wall=None):
        wall=datetime.now(ZONE) if wall is None else wall;day=wall.date().isoformat();minute=wall.strftime('%Y-%m-%dT%H:%M')
        if self.day!=day:self.day=day;self.steps=0
        if self.minute!=minute:self.minute=minute
        active=self.last if self.last and time.monotonic()-self.last_seen<1 else None
        activity=active['activity'] if active and not active['paused'] else 0
        met=(100,350,800)[activity] # assumed Mario walking/running energy cost, not human metabolic measurement
        self.samples.append([dt,met]);self.met_sum+=met*dt;self.seconds+=dt
        while self.seconds>60 and self.samples:
            excess=min(self.seconds-60,self.samples[0][0]);self.samples[0][0]-=excess;self.seconds-=excess;self.met_sum-=excess*self.samples[0][1]
            if self.samples[0][0]<=1e-8:self.samples.popleft()
        return activity,round(self.met_sum/max(.001,self.seconds)) if self.seconds else 100,active
    def save(self):return {'day':self.day,'steps':self.steps,'last_telemetry':self.last,'units_per_meter':100,'altitude_provenance':'chosen course base elevation + local Y/100; standard atmosphere pressure','activity_provenance':'animation footfalls; assumed walking 3.5 MET / running 8.0 MET'}
class Firmware:
    def __init__(self,image,events,keep_awake=True):
        self.lcd=LCD();self.events=events;self.q=queue.Queue();self.virtual_ms=0;self.last_pixels=bytearray(96*64);self.ui_mode=18;self.sequencer_idle=False;self.tone_events=deque();self.audio_cursor=0;self.audio_frequency=0;self.audio_duty=.5;self.audio_phase=0
        args=[str(LAB/'fitmeter-lab'),'--firmware',str(DEFAULT_FIRMWARE),'--scenario','normal','--debugger','--board-ui','--clock',datetime.now(ZONE).strftime('%Y-%m-%dT%H:%M:%S'),'--eeprom-in',str(image),'--eeprom-out',str(image),'--max-steps','1000000000000']
        if keep_awake:args.append('--keep-display-awake')
        self.p=subprocess.Popen(args,stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=events,text=True,bufsize=1)
        def read():
            for line in self.p.stdout:
                try:self.q.put(json.loads(line))
                except ValueError:pass
            self.q.put(None)
        threading.Thread(target=read,daemon=True).start();self.drain()
    def drain(self):
        while True:
            e=self.q.get(timeout=15)
            if e is None:raise RuntimeError('Firmware stopped unexpectedly')
            if e.get('event')=='lcd_bus':
                self.lcd.transfer(e['data'],bytes.fromhex(e['hex']))
            if e.get('event')=='normal_ui_mode':self.ui_mode=e['value']
            if e.get('event')=='native_task_state':self.sequencer_idle=bool(e['sequencer_idle'])
            if e.get('event')=='buzzer_pwm':self.tone_events.append((e['virtual_ms'],e['clock_hz']/e['period'],e['duty_ticks']/e['period']))
            if e.get('event')=='buzzer_off':self.tone_events.append((e['virtual_ms'],0,.5))
            if 'virtual_ms' in e:self.virtual_ms=max(self.virtual_ms,e['virtual_ms'])
            # Preserve writes, measured inputs, minute-history values and failures; omit button polling spam.
            if e.get('event') in ('buzzer_pwm','buzzer_off','native_record_write','game_sensor_input','game_native_minute_met','native_pressure','native_altitude_display','native_step_total','summary','eeprom_checkpoint'):
                self.events.write(json.dumps(e)+'\n')
            if e.get('event')=='debugger_paused':
                pixels=self.lcd.pixels()
                if self.ui_mode not in (17,18) and self.sequencer_idle and self.lcd.enabled and any(pixels):self.last_pixels=pixels
                return
    def audio_pcm(self):
        end=self.virtual_ms;cursor=self.audio_cursor;out=bytearray()
        while self.tone_events and self.tone_events[0][0]<=end:
            when,freq,duty=self.tone_events.popleft();when=max(cursor,when)
            pcm,self.audio_phase=pwm_pcm(self.audio_frequency,self.audio_duty,round((when-cursor)*32),rate=32000,phase=self.audio_phase)
            out.extend(pcm);cursor=when;self.audio_frequency=freq;self.audio_duty=duty
        pcm,self.audio_phase=pwm_pcm(self.audio_frequency,self.audio_duty,round(max(0,end-cursor)*32),rate=32000,phase=self.audio_phase)
        out.extend(pcm);self.audio_cursor=end;return bytes(out)
    def command(self,line):self.p.stdin.write(line+'\n');self.p.stdin.flush();self.drain()
    def close(self):
        if self.p.poll() is None:
            self.p.stdin.write('quit\n');self.p.stdin.flush();self.p.wait(timeout=10)
        self.p.stdin.close();self.p.stdout.close()
def main():
    ap=argparse.ArgumentParser();ap.add_argument('--state-dir',type=Path,default=Path.home()/'.local/share/sm64-fitmeter');ap.add_argument('--port',type=int,default=33338);ap.add_argument('--duration',type=float,default=0);a=ap.parse_args()
    a.state_dir.mkdir(parents=True,exist_ok=True);image=a.state_dir/'mario-meter.eeprom.bin';statefile=a.state_dir/'activity.json';lcdfile=a.state_dir/'lcd.bin'
    import fcntl
    lock=(a.state_dir/'bridge.lock').open('w');fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
    if not image.exists():shutil.copy2(ROOT/'assets/initial-meter.eeprom.bin',image)
    try:saved=json.loads(statefile.read_text())
    except (OSError,ValueError):saved=None
    gs=GameState(saved);gs.sample(0)
    logs=a.state_dir/'logs';logs.mkdir(exist_ok=True);stamp=datetime.now(ZONE).strftime('%Y%m%d-%H%M%S-%f');events=(logs/(stamp+'-firmware.jsonl')).open('w',buffering=1);telemetry=(logs/(stamp+'-mario.jsonl')).open('w',buffering=1)
    from display_units import repair_temperature_units
    repair=repair_temperature_units(image)
    if repair:events.write(json.dumps(repair)+'\n')
    fw=Firmware(image,events);sock=socket.socket(socket.AF_INET,socket.SOCK_DGRAM);sock.bind(('127.0.0.1',a.port));sock.setblocking(False)
    running=True
    def stop(*_):
        nonlocal running
        running=False
    signal.signal(signal.SIGINT,stop);signal.signal(signal.SIGTERM,stop)
    def atomic(path,data):
        temp=path.with_suffix(path.suffix+'.tmp');temp.write_bytes(data);os.replace(temp,path)
    start=time.monotonic();last=start;checkpoint=start;buttons=0;connected=False;last_log=0;button_queue=deque();last_received_buttons=0;peer=None;audio_sequence=0
    try:
        fw.command('tick 200');fw.command('key center down');fw.command('tick 100');fw.command('key center up');fw.command('tick 100');fw.command('key center down');fw.command('tick 1400');fw.command('key center up');fw.command('tick 200');fw.command('page steps');fw.command('tick 100')
        fw.audio_pcm() # Discard startup's wake tones; retain correct subsequent tone state.
        print(json.dumps({'ready':True,'port':a.port,'eeprom':str(image),'lcd':str(lcdfile)}),flush=True)
        while running and (not a.duration or time.monotonic()-start<a.duration):
            now=time.monotonic();dt=min(.5,max(0,now-last));last=now
            while True:
                try:data,sender=sock.recvfrom(2048)
                except BlockingIOError:break
                try:
                    if gs.update(data.decode('ascii'),now):
                        connected=True;peer=sender
                        received_buttons=gs.last['buttons']
                        if received_buttons!=last_received_buttons:
                            button_queue.append(received_buttons);last_received_buttons=received_buttons
                        if now-last_log>=1:telemetry.write(json.dumps({'time':datetime.now(ZONE).isoformat(),**gs.save()})+'\n');last_log=now
                except (ValueError,UnicodeError):continue
            activity,met,active=gs.sample(dt);sample=gs.last or {};pa=sample.get('pressure_pa',101325);temp=sample.get('temperature_tenths_c',220)
            newbuttons=(button_queue.popleft() if button_queue else sample.get('buttons',0)) if active else 0
            if not active:button_queue.clear()
            for bit,key in [(1,'left'),(2,'center'),(4,'right')]:
                if (newbuttons^buttons)&bit:fw.command(f'key {key} '+('down' if newbuttons&bit else 'up'))
            buttons=newbuttons
            fw.command(f'game {gs.steps} {met} {activity} {pa} {temp}');fw.command('tick '+str(max(1,min(500,round(dt*1000)))))
            pcm=fw.audio_pcm()
            if peer and pcm:
                for offset in range(0,len(pcm),32000):
                    chunk=pcm[offset:offset+32000];audio_sequence=(audio_sequence+1)&0xffffffff
                    sock.sendto(struct.pack('<4sII',b'FMA1',audio_sequence,len(chunk)//2)+chunk,peer)
            # 16-byte header followed by genuine 96×64 two-bit intensity values (one byte/pixel).
            pixels=fw.last_pixels;atomic(lcdfile,struct.pack('<4sIII',b'FML1',int(now*1000)&0xffffffff,gs.steps,1 if connected else 0)+pixels)
            if now-checkpoint>=10:
                fw.command('checkpoint');atomic(statefile,json.dumps(gs.save(),indent=2).encode());checkpoint=now
            time.sleep(max(0,.1-(time.monotonic()-now)))
    finally:
        fw.command('checkpoint');fw.close();atomic(statefile,json.dumps(gs.save(),indent=2).encode());sock.close();events.close();telemetry.close()
if __name__=='__main__':main()
