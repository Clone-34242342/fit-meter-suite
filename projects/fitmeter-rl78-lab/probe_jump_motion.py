#!/usr/bin/env python3
"""Synthetic jump-like raw-sensor sensitivity probe, NOT physical jump validation.
Uses original ROM detector without game counter/MET overrides. Writes only copies.
"""
from pathlib import Path
import argparse,subprocess,json,math,sys,hashlib
from replay import DEFAULT_FIRMWARE,ROOT
p=argparse.ArgumentParser();p.add_argument('--binary',type=Path,required=True);p.add_argument('--image',type=Path,required=True);p.add_argument('--output',type=Path,required=True);a=p.parse_args();a.output.mkdir(parents=True,exist_ok=True)
DURATION=30000
# 8192 is the existing harness's synthetic resting-gravity raw value.
# Pulse timing/amplitude below are deliberately assumptions for sensitivity tests.
def jump(t,start):
 d=t-start
 if 0<=d<120:return 14500
 if 120<=d<520:return 0
 if 520<=d<584:return 24000
 return 8192
fixtures={'stationary':lambda t:8192,'walking_positive_control':lambda t:8192+round(6000*math.sin(t*math.tau/500)),'isolated_jump_like':lambda t:jump(t,4000),'repeated_jump_like':lambda t:jump((t-4000)%1200,0) if 4000<=t<22000 else 8192,'slow_jump_like':lambda t:jump((t-4000)%3000,0) if 4000<=t<22000 else 8192}
report={'physical_behavior_verified':False,'synthetic_inputs':True,'game_override_used':False,'firmware_sha256':hashlib.sha256(DEFAULT_FIRMWARE.read_bytes()).hexdigest(),'fixtures':[]}
for name,fn in fixtures.items():
 csv=a.output/(name+'.csv')
 csv.write_text('# ms,x_raw,y_raw,z_raw; synthetic sensitivity input, not measured human motion\n'+''.join(f'{t},0,0,{fn(t)}\n' for t in range(0,DURATION+1,8)))
 run=subprocess.run([str(a.binary.resolve()),'--firmware',str(DEFAULT_FIRMWARE),'--scenario','normal','--debugger','--board-ui','--eeprom-in',str(a.image.resolve()),'--accel-trace',str(csv.resolve()),'--max-steps','100000000'],input='tick 1000\n'*30+'quit\n',capture_output=True,text=True,check=True,timeout=30)
 (a.output/(name+'.jsonl')).write_text(run.stdout)
 es=[json.loads(l) for l in run.stdout.splitlines()];states=[e for e in es if e['event']=='board_state'];changes=[e for e in es if e['event']=='native_step_total']
 assert es[-1]['stop']=='debugger_closed';assert not any(e.get('event')=='game_sensor_input' for e in es)
 assert all(0xad00<=e['writer_pc']<0xae9a for e in changes)
 entry={'name':name,'native_steps':states[-1]['virtual_step_count'],'samples':states[-1]['sensor_samples'],'duration_ms':states[-1]['virtual_ms'],'counter_writers':sorted({hex(e['writer_pc']) for e in changes})}
 report['fixtures'].append(entry);print(json.dumps(entry),flush=True)
assert report['fixtures'][0]['native_steps']==0
assert abs(report['fixtures'][1]['native_steps']-60)<=3
(a.output/'report.json').write_text(json.dumps(report,indent=2)+'\n')
