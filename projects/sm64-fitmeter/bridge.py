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
from button_input import ButtonInput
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
        tiptoe=anim in (0x92,0xca) # SM64 TIPTOE / START_TIPTOE animations
        grounded=not action&((1<<11)|(1<<13)|(1<<28))
        recent=now-getattr(self,'last_step',-99)<(3.0 if tiptoe else .85)
        activity=(2 if speed>=24 else 1) if recent and speed>=.1 and grounded and not paused else 0
        if self.last and count>self.last['count'] and pid==self.last['pid']:
            self.last_step=now
            if grounded and not paused:activity=2 if speed>=24 else 1
        if paused:activity=0
        kind='resting' if not activity else 'light' if tiptoe else 'running' if activity==2 else 'walking'
        met100={'resting':100,'light':180,'walking':350,'running':800}[kind]
        pa,temp,height=environment(level,area,y,burning)
        self.last={'pid':pid,'seq':seq,'count':count,'level':level,'area':area,'action':action,'animation':anim,'speed':speed,'position':[x,y,z],'paused':bool(paused),'activity':activity,'activity_kind':kind,'estimated_met100':met100,'pressure_pa':pa,'temperature_tenths_c':temp,'height_m':height,'level_base_height_m':BASE_ALTITUDE_M.get(level,0),'local_height_m':y*.01,'buttons':buttons}
        return True
    def sample(self,dt,wall=None):
        wall=datetime.now(ZONE) if wall is None else wall;day=wall.date().isoformat();minute=wall.strftime('%Y-%m-%dT%H:%M')
        if self.day!=day:self.day=day;self.steps=0
        if self.minute!=minute:self.minute=minute
        active=self.last if self.last and time.monotonic()-self.last_seen<1 else None
        activity=active['activity'] if active and not active['paused'] else 0
        met=active.get('estimated_met100',(100,350,800)[activity]) if active and activity else 100 # Explicit game estimate; native firmware selects the saved tag.
        self.samples.append([dt,met]);self.met_sum+=met*dt;self.seconds+=dt
        while self.seconds>60 and self.samples:
            excess=min(self.seconds-60,self.samples[0][0]);self.samples[0][0]-=excess;self.seconds-=excess;self.met_sum-=excess*self.samples[0][1]
            if self.samples[0][0]<=1e-8:self.samples.popleft()
        return activity,round(self.met_sum/max(.001,self.seconds)) if self.seconds else 100,active
    def save(self):return {'day':self.day,'steps':self.steps,'last_telemetry':self.last,'units_per_meter':100,'altitude_provenance':'chosen course base elevation + local Y/100; standard atmosphere pressure','activity_provenance':'animation footfalls; estimated tiptoe 1.8 / walking 3.5 / running 8.0 MET; native minute classifier'}
def read_options(state):
    defaults={'sleep_mode':True,'fast_updates':False,'temperature_unit':'celsius','height_unit':'metres'}
    try:
        values=(Path(state)/'meter-options.txt').read_text().split()
        if len(values) not in (2,4) or any(v not in ('0','1') for v in values):raise ValueError('Invalid meter options')
        values+=['0']*(4-len(values))
        return {'sleep_mode':values[0]=='1','fast_updates':values[1]=='1','temperature_unit':'fahrenheit' if values[2]=='1' else 'celsius','height_unit':'feet' if values[3]=='1' else 'metres'}
    except (OSError,ValueError):return defaults
class Firmware:
    def __init__(self,image,events,keep_awake=False):
        self.lcd=LCD();self.events=events;self.q=queue.Queue();self.virtual_ms=0;self.last_pixels=bytearray(96*64);self.ui_mode=18;self.sequencer_idle=False;self.tone_events=deque();self.audio_cursor=0;self.audio_frequency=0;self.audio_duty=.5;self.audio_phase=0;self.clock_snapshot=None;self.restored_state=None;self.configured_policy=(not keep_awake,False,None,None);self.altitude_samples=deque()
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
            if e.get('event')=='native_altitude_initial':
                self.altitude_samples.append((e['virtual_ms'],e['value']*.01))
                while self.altitude_samples and self.altitude_samples[0][0]<e['virtual_ms']-60000:self.altitude_samples.popleft()
            if e.get('event')=='clock_state':self.clock_snapshot=e
            if e.get('event')=='eeprom_startup_restore':self.restored_state=e
            if e.get('event')=='normal_ui_mode':self.ui_mode=e['value']
            if e.get('event')=='native_task_state':self.sequencer_idle=bool(e['sequencer_idle'])
            if e.get('event')=='buzzer_pwm':self.tone_events.append((e['virtual_ms'],e['clock_hz']/e['period'],e['duty_ticks']/e['period']))
            if e.get('event')=='buzzer_off':self.tone_events.append((e['virtual_ms'],0,.5))
            if 'virtual_ms' in e:self.virtual_ms=max(self.virtual_ms,e['virtual_ms'])
            # Preserve writes, measured inputs, minute-history values and failures; omit button polling spam.
            if e.get('event') in ('digital_button_input','normal_ui_mode','button','native_button_sample','game_native_minute_energy','game_native_calories','eeprom_startup_restore','buzzer_pwm','buzzer_off','native_record_write','game_sensor_input','game_native_minute_met','game_native_minute_inputs','game_native_minute_altitude','native_pressure','native_altitude_initial','native_altitude_display','native_temperature_display','native_step_total','summary','eeprom_checkpoint','host_keep_display_awake','host_fast_sensor_updates','host_fast_sensor_poll','host_display_units','host_corrected_feet'):
                self.events.write(json.dumps(e)+'\n')
            if e.get('event')=='debugger_paused':
                pixels=self.lcd.pixels()
                if self.ui_mode in (17,18) or not self.lcd.enabled:self.last_pixels=bytearray(96*64)
                elif self.sequencer_idle and any(pixels):self.last_pixels=pixels
                return
    def configure(self,sleep_mode=True,fast_updates=False,temperature_unit='celsius',height_unit='metres'):
        if temperature_unit not in ('celsius','fahrenheit') or height_unit not in ('metres','feet'):raise ValueError('Invalid display units')
        policy=(bool(sleep_mode),bool(fast_updates),temperature_unit,height_unit)
        if policy==self.configured_policy:return
        if policy[:2]!=self.configured_policy[:2]:
            self.command('display sleep '+('on' if sleep_mode else 'off'))
            self.command('sensor timing '+('fast' if fast_updates else 'accurate'))
        for i,name,unit in [(2,'temperature',temperature_unit),(3,'height',height_unit)]:
            if policy[i]!=self.configured_policy[i]:
                kind='metric' if unit in ('celsius','metres') else 'us'
                data=(ROOT/'assets/units'/(name+'-'+kind+'.bin')).read_bytes()
                if len(data)!=60:raise ValueError('Missing or invalid display-unit artwork')
                self.command('units '+unit+' '+data.hex())
        if not sleep_mode and self.ui_mode in (17,18):
            for c in ['key center down','tick 1400','key center up','tick 100']:self.command(c)
        if bool(fast_updates)!=self.configured_policy[1]:self.altitude_samples.clear()
        self.configured_policy=policy
        self.events.write(json.dumps({'event':'runtime_options','sleep_mode':sleep_mode,'update_timing':'fast' if fast_updates else 'accurate','temperature_unit':temperature_unit,'height_unit':height_unit,'virtual_ms':self.virtual_ms})+'\n')
    def display_pixels(self):
        if self.configured_policy[1] and self.ui_mode==11 and self.lcd.enabled:
            from live_graph import preview
            return preview(self.last_pixels,self.altitude_samples,self.virtual_ms)
        return self.last_pixels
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
    from portrait_refresh import refresh
    events.write(json.dumps(refresh(image))+'\n')
    fw=Firmware(image,events);sock=socket.socket(socket.AF_INET,socket.SOCK_DGRAM);sock.bind(('127.0.0.1',a.port));sock.setblocking(False)
    running=True
    def stop(*_):
        nonlocal running
        running=False
    signal.signal(signal.SIGINT,stop);signal.signal(signal.SIGTERM,stop)
    def atomic(path,data):
        temp=path.with_suffix(path.suffix+'.tmp');temp.write_bytes(data);os.replace(temp,path)
    start=time.monotonic();last=start;checkpoint=start;buttons=0;connected=False;last_log=0;button_queue=ButtonInput();last_received_buttons=0;peer=None;audio_sequence=0;options_checked=0;transfer_results={};tick_budget=0.0
    try:
        fw.command('tick 200');fw.command('key center down');fw.command('tick 100');fw.command('key center up');fw.command('tick 100');fw.command('key center down');fw.command('tick 1400');fw.command('key center up');fw.command('tick 200');fw.command('page steps');fw.command('tick 100')
        if fw.restored_state:gs.steps=max(gs.steps,int(fw.restored_state.get('steps',0)))
        fw.command('input digital on')
        fw.audio_pcm() # Discard startup's wake tones; retain correct subsequent tone state.
        print(json.dumps({'ready':True,'port':a.port,'eeprom':str(image),'lcd':str(lcdfile)}),flush=True)
        while running and (not a.duration or time.monotonic()-start<a.duration):
            now=time.monotonic();dt=min(.5,max(0,now-last));last=now
            if now-options_checked>=.25:
                fw.configure(**read_options(a.state_dir));options_checked=now
            while True:
                try:data,sender=sock.recvfrom(2048)
                except BlockingIOError:break
                # Explicit local game-menu control only. No startup/exit sync.
                if data.startswith(b'FMT1 '):
                    from menu_transfer import parse_request,perform
                    request=parse_request(data)
                    if request:
                        ident,action=request
                        key=(sender,ident)
                        if key in transfer_results:
                            sock.sendto(transfer_results[key],sender);continue
                        def reply(phase,message):
                            packet=f'FMS1 {ident} {phase} {message}'.encode('utf-8')[:1000]
                            sock.sendto(packet,sender)
                            if phase!='busy':transfer_results[key]=packet
                        reply('busy','Transferring save. Keep Fit Meter Bridge open on the 3DS...')
                        fw,gs,result=perform(a.state_dir,action,fw,gs,events,Firmware,refresh)
                        reply('ok' if result['ok'] else 'error',result['message'])
                        now=last=time.monotonic();dt=0;buttons=last_received_buttons=0;button_queue.clear()
                        while True:
                            try:sock.recvfrom(2048)
                            except BlockingIOError:break
                        if len(transfer_results)>128:transfer_results.pop(next(iter(transfer_results)))
                    continue
                try:
                    if gs.update(data.decode('ascii'),now):
                        connected=True;peer=sender
                        received_buttons=gs.last['buttons']
                        if button_queue.push(received_buttons):events.write(json.dumps({'event':'meter_input_received','buttons':received_buttons,'frame_sequence':gs.seq,'coalesced_edges':button_queue.coalesced,'virtual_ms':fw.virtual_ms})+'\n')
                        last_received_buttons=received_buttons
                        if now-last_log>=1:telemetry.write(json.dumps({'time':datetime.now(ZONE).isoformat(),**gs.save()})+'\n');last_log=now
                except (ValueError,UnicodeError):continue
            activity,met,active=gs.sample(dt);sample=gs.last or {};pa=sample.get('pressure_pa',101325);temp=sample.get('temperature_tenths_c',220)
            newbuttons=button_queue.poll(fw.virtual_ms,active=active is not None)
            if newbuttons!=buttons:events.write(json.dumps({'event':'meter_input_applied','buttons':newbuttons,'requested_buttons':button_queue.received,'queued_edges':len(button_queue.transitions),'virtual_ms':fw.virtual_ms})+'\n')
            for bit,key in [(1,'left'),(2,'center'),(4,'right')]:
                if (newbuttons^buttons)&bit:fw.command(f'key {key} '+('down' if newbuttons&bit else 'up'))
            buttons=newbuttons
            instant_met=active.get('estimated_met100',100) if active and activity else 100
            fw.command(f'game {gs.steps} {met} {activity} {pa} {temp} {instant_met}')
            tick_budget+=dt*1000;tick_ms=min(500,int(tick_budget));tick_budget-=tick_ms
            if tick_ms:fw.command('tick '+str(tick_ms))
            pcm=fw.audio_pcm()
            if peer and pcm:
                for offset in range(0,len(pcm),32000):
                    chunk=pcm[offset:offset+32000];audio_sequence=(audio_sequence+1)&0xffffffff
                    sock.sendto(struct.pack('<4sII',b'FMA1',audio_sequence,len(chunk)//2)+chunk,peer)
            # 16-byte header followed by genuine 96×64 two-bit intensity values (one byte/pixel).
            pixels=fw.display_pixels();atomic(lcdfile,struct.pack('<4sIII',b'FML1',int(now*1000)&0xffffffff,gs.steps,1 if connected else 0)+pixels)
            if now-checkpoint>=10:
                fw.command('checkpoint');atomic(statefile,json.dumps(gs.save(),indent=2).encode());checkpoint=now
            time.sleep(max(0,1/60-(time.monotonic()-now)))
    finally:
        fw.command('checkpoint');fw.close();atomic(statefile,json.dumps(gs.save(),indent=2).encode());sock.close();events.close();telemetry.close()
if __name__=='__main__':main()
