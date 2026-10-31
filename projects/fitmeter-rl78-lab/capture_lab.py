#!/usr/bin/env python3
"""Analyze saved IR bytes and replay a damaged transaction through original ROM.
No sockets, physical IR, EEPROM writes to the user's live state, or packet repair
on hardware. A donor-frame replay is an explicit software-only positive control.
"""
import argparse,hashlib,json,subprocess
from pathlib import Path
from replay import ROOT,DEFAULT_FIRMWARE,FIRMWARE_SHA256,crc
DIAGNOSTICS=ROOT.parent/'fitmeter-ir-bridge/diagnostics'

def read_events(path):
    result=[]
    for line in Path(path).read_bytes().splitlines():
        try:e=json.loads(line)
        except (ValueError,UnicodeDecodeError):continue
        if isinstance(e,dict):result.append(e)
    return result

def packet(data):
    if len(data)<4 or data[0]!=0xa5:return None
    header=4 if data[2]&0x40 else 3
    if len(data)<header+1:return None
    size=((data[2]&63)<<8|data[3]) if header==4 else data[2]&63
    if len(data)!=header+size+1 or crc(data[:-1])!=data[-1]:return None
    control=bool(data[2]&128)
    return {'cid':data[1],'control':control,'payload':data[header:-1] if control else data[header+2:-1]}

def transactions(events):
    sessions=[];session=None;key=None
    for e in events:
        if e.get('event')=='ir_clock_mode' and e.get('realtime'):
            session={'start':e,'events':[],'arrivals':[],'damaged':[],'writes':[]};sessions.append(session);key=None
        if session is None:continue
        session['events'].append(e)
        if e.get('event')=='injected_ir_receive':
            raw=bytes.fromhex(e['hex']);p=packet(raw)
            entry={'hex':raw.hex(),'wall_ms':e.get('wall_ms'),'request':key,'valid':p is not None}
            if p and not p['control'] and p['payload'][:1]==b'\xf4' and len(p['payload'])>=4:
                key=(p['payload'][1],int.from_bytes(p['payload'][2:4],'big'));entry['request']=key;session['writes'].append(key)
            session['arrivals'].append(entry)
            if not p:session['damaged'].append(entry)
        if e.get('event')=='session_return':session['return']=e;session=None
    return sessions

def donors(paths):
    result={}
    for path in paths:
        for session in transactions(read_events(path)):
            for e in session['arrivals']:
                p=packet(bytes.fromhex(e['hex']))
                if p and not p['control'] and p['payload'][:1] in (b'\xf1',b'\xf0') and e['request']:
                    result.setdefault(tuple(e['request']),[]).append({'source':str(path),'hex':e['hex']})
    return result

def normalize(raw,cid):
    if packet(raw):
        raw=bytearray(raw);raw[1]=cid;raw[-1]=crc(raw[:-1]);return bytes(raw)
    return raw

def run_firmware(arrivals,image,output):
    if hashlib.sha256(DEFAULT_FIRMWARE.read_bytes()).hexdigest()!=FIRMWARE_SHA256:raise ValueError('Unexpected firmware hash')
    if not 1<=len(arrivals)<=64:raise ValueError('Replay queue must contain1..64 receive deliveries')
    cid=next(packet(bytes.fromhex(x['hex']))['cid'] for x in arrivals if packet(bytes.fromhex(x['hex'])) and packet(bytes.fromhex(x['hex']))['control'])
    args=[str(ROOT/'fitmeter-lab'),'--firmware',str(DEFAULT_FIRMWARE),'--scenario','session','--eeprom-in',str(image),'--max-steps','2000000','--write',f'ff212:{(cid-1)&255:x}']
    for e in arrivals:args+=['--rx',normalize(bytes.fromhex(e['hex']),cid).hex()]
    r=subprocess.run(args,capture_output=True,text=True,check=True,timeout=20)
    if r.stderr:raise RuntimeError(r.stderr)
    output.write_text(r.stdout);events=[json.loads(l) for l in r.stdout.splitlines()]
    tx=[e['hex'] for e in events if e['event']=='captured_ir_transmit']
    return {'summary':events[-1],'tx':tx,'events':str(output),'firmware_sha256':FIRMWARE_SHA256,'rejection_pcs':[e['address'] for e in events if e['event']=='native_protocol_rejection'],'seed':'focused session entry; seed previous CID so native increment selects recorded CID','time_model':'ordered byte deliveries; optical timing not emulated'}

def analyze(path,output,replay=False):
    output.mkdir(parents=True,exist_ok=True);sessions=transactions(read_events(path));pool=donors(DIAGNOSTICS.glob('*/events.jsonl')) if replay else {}
    report={'capture':str(path),'physical_IR_simulated':False,'sessions':[]}
    for i,s in enumerate(sessions):
        chunks=[e for e in s['events'] if e.get('event')=='iru_rx_chunk']
        item={'number':i+1,'start':s['start'],'return':s.get('return'),'receive_deliveries':len(s['arrivals']),'write_requests':[{'command':k[0],'bank':k[1]} for k in s['writes']],'damaged':s['damaged'],'driver_chunks_with_age_over_1s':[e for e in chunks if e.get('arm_age_us',0)>1000000]}
        if replay and s['damaged']:
            bad=s['damaged'][0];end=s['arrivals'].index(bad)+1;prefix=s['arrivals'][:end]
            # A short fragment of a legitimate split packet needs a streaming
            # reassembler. Replay only captures whose earlier deliveries are
            # complete valid frames, preserving the first observed corruption.
            if any(not e['valid'] for e in prefix[:-1]):item['replay_skipped']='earlier split delivery requires stream reassembly'
            else:
                image=ROOT.parent/'fitmeter-ir-bridge/diagnostics/timing-clock-audit-20261030/before-v1.56.eeprom.bin'
                actual=run_firmware(prefix,image,output/f'session-{i+1}-damaged.jsonl');item['damaged_replay']=actual
                item['raw_capture_replay']=run_firmware(s['arrivals'],image,output/f'session-{i+1}-full-capture.jsonl')
                refs=pool.get(tuple(bad['request'] or ()),[])
                if refs:
                    # Match the likely size/segment; never pretend this frame
                    # was received on hardware or repair the real capture.
                    ref=min(refs,key=lambda r:abs(len(bytes.fromhex(r['hex']))-len(bytes.fromhex(bad['hex']))))
                    corrected=[dict(e) for e in prefix];corrected[-1]['hex']=ref['hex']
                    control=run_firmware(corrected,image,output/f'session-{i+1}-donor-control.jsonl');item['donor_control']=control;item['donor']=ref
                    item['additional_ack_in_control']=len(control['tx'])>len(actual['tx']) and any(bytes.fromhex(h)[-2]==0xf3 for h in control['tx'][len(actual['tx']):])
        report['sessions'].append(item)
    (output/'report.json').write_text(json.dumps(report,indent=2)+'\n')
    return report

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--capture',type=Path);p.add_argument('--output',type=Path,default=ROOT/'results/capture-analysis');p.add_argument('--replay-firmware',action='store_true');a=p.parse_args()
    path=a.capture
    if path is None:
        choices=sorted(DIAGNOSTICS.glob('*/events.jsonl'),key=lambda p:p.stat().st_mtime,reverse=True)
        path=next((p for p in choices if any(s['damaged'] for s in transactions(read_events(p)))),None)
        if path is None:raise SystemExit('No saved capture containing damaged RX deliveries')
    result=analyze(path,a.output,a.replay_firmware)
    concise={'event':'capture_analysis','capture':str(path),'report':str(a.output/'report.json'),'sessions':[{'number':s['number'],'rx':s['receive_deliveries'],'damaged':len(s['damaged']),'result':s.get('return',{}).get('value'),'donor_control_adds_ack':s.get('additional_ack_in_control')} for s in result['sessions']]}
    print(json.dumps(concise))
if __name__=='__main__':main()
