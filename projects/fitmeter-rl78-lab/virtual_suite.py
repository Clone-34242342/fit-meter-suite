#!/usr/bin/env python3
"""Persistent virtual-meter experiments using original firmware and 3DS C protocol.
Only local synthetic EEPROM files are created. No physical console is contacted.
"""
import argparse,hashlib,json,subprocess,sys
from pathlib import Path
from replay import ROOT,DEFAULT_FIRMWARE

def image_diff(before,after):
    old=Path(before).read_bytes();new=Path(after).read_bytes();assert len(old)==len(new)==65536
    ranges=[];start=None
    for i,(a,b) in enumerate(zip(old,new)):
        if a!=b and start is None:start=i
        if a==b and start is not None:ranges.append({'start':start,'end_exclusive':i,'bytes':i-start});start=None
    if start is not None:ranges.append({'start':start,'end_exclusive':len(old),'bytes':len(old)-start})
    return {'before_sha256':hashlib.sha256(old).hexdigest(),'after_sha256':hashlib.sha256(new).hexdigest(),'changed_bytes':sum(r['bytes'] for r in ranges),'changed_ranges':ranges}

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--firmware',type=Path,default=DEFAULT_FIRMWARE)
    p.add_argument('--binary',type=Path,default=ROOT/'fitmeter-lab')
    p.add_argument('--output',type=Path,default=ROOT/'results/virtual-meter')
    a=p.parse_args();a.output.mkdir(parents=True,exist_ok=True);checks=[];runs={}
    def check(name,condition):
        checks.append({'check':name,'passed':bool(condition)})
        if not condition:raise AssertionError(name)
    def run(name,mode,source,target):
        args=[sys.executable,str(ROOT/'bridge_replay.py'),'--firmware',str(a.firmware.resolve()),'--binary',str(a.binary.resolve()),'--mode',mode,'--eeprom-in',str(source),'--eeprom-out',str(target),'--output',str(a.output/name)]
        result=subprocess.run(args,capture_output=True,text=True,timeout=60,check=True)
        report=json.loads(result.stdout);runs[name]=report;check(name+' protocol completed',report['passed'])
        diff=image_diff(source,target);(a.output/name/'storage-diff.json').write_text(json.dumps(diff,indent=2)+'\n');return report
    blank=a.output/'blank.eeprom.bin';blank.write_bytes(bytes([255])*65536)
    dirty=a.output/'dirty.eeprom.bin';data=bytearray([0xa5])*65536;data[32509]=0;dirty.write_bytes(data)
    identity=run('blank-identity','identity',blank,a.output/'blank-readback.eeprom.bin')
    check('Erased identity is nine FF bytes',identity['operations'][0]['hex']=='ff'*9)
    registered=a.output/'registered.eeprom.bin';run('registration','registration',dirty,registered)
    readback=run('registered-identity','identity',registered,a.output/'registered-readback.eeprom.bin')
    check('Identity persists across a separate emulator run after firmware finalization',readback['operations'][0]['hex']=='112233445566778800')
    check('Identity read does not change EEPROM',image_diff(registered,a.output/'registered-readback.eeprom.bin')['changed_bytes']==0)
    run('debug-with-native-storage','debug',registered,a.output/'debug-readback.eeprom.bin')
    check('Live-sensor entry does not change EEPROM before sensor routine starts',image_diff(registered,a.output/'debug-readback.eeprom.bin')['changed_bytes']==0)
    steps=run('step-transport','steps',registered,a.output/'step-readback.eeprom.bin')
    check('Step command transport returns a 64-byte payload',len(bytes.fromhex(steps['operations'][0]['hex']))==64)
    check('Step command does not change virtual EEPROM',image_diff(registered,a.output/'step-readback.eeprom.bin')['changed_bytes']==0)
    wiped=a.output/'wiped.eeprom.bin';run('erase','wipe',dirty,wiped)
    erased=wiped.read_bytes();original=dirty.read_bytes()
    check('Firmware erase fills 0000..FF7F with FF',erased[:0xff80]==bytes([255])*0xff80)
    check('Firmware erase preserves final 128-byte page FF80..FFFF',erased[0xff80:]==original[0xff80:])
    restored=a.output/'restored.eeprom.bin';restored.write_bytes(registered.read_bytes())
    check('Snapshot restoration is byte-exact',restored.read_bytes()==registered.read_bytes())
    report={'checks':checks,'passed':len(checks),'synthetic_data_only':True,'physical_hardware_used':False,'storage_model':'64 KiB transactional SPI backing at firmware 570F; original record and page-management code executes','context_seeds':{'session_task_pending':'F5C8=1','timer_ready':'F5DD=1','sync_UI_mode':'F479=13, for post-session registration/erase tests'},'step_history_semantically_validated':False,'limitations':['Step transport currently returns bytes from incomplete synthetic state; no real step count or complete history decoding is claimed.','This storage suite does not enable the optional debugger LCD/PWM model. Sensor, real-time SPI and optical IR timing remain incomplete.','Erase experiment uses explicit UI context 13; its accessibility from every physical meter screen is not established.','Snapshot restore copies a virtual image on the computer, not a firmware restore command.']}
    (a.output/'report.json').write_text(json.dumps(report,indent=2)+'\n');print(json.dumps({'passed':len(checks),'output':str(a.output),'real_hardware_used':False}))
if __name__=='__main__':main()
