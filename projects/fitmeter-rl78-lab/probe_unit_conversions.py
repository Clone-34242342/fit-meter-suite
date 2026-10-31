#!/usr/bin/env python3
"""Execute the original display routines on synthetic, temporary EEPROM images.
No hardware, user save, ROM patch, or guessed replacement conversion is used.
"""
import argparse, hashlib, json, subprocess, tempfile
from pathlib import Path
from replay import ROOT, DEFAULT_FIRMWARE, FIRMWARE_SHA256

def probe(binary, firmware, folder, kind, value, preference):
    rom=firmware.read_bytes()
    record=0x9e if kind=='temperature' else 0xa0
    offset=int.from_bytes(rom[0x20d8+record*4:0x20da+record*4], 'little')
    image=folder/'synthetic.eeprom.bin'
    data=bytearray(b'\xff'*65536);data[offset]=preference;image.write_bytes(data)
    p=subprocess.run([str(binary.resolve()),'--firmware',str(firmware.resolve()),
        '--scenario',kind+'-display','--subcommand',str(value&65535),
        '--eeprom-in',str(image),'--debugger','--max-steps','200000'],
        capture_output=True,text=True,check=True,timeout=5)
    events=[json.loads(l) for l in p.stdout.splitlines()]
    assert events[-1]['stop']=='returned',events[-1]
    assert events[-1]['eeprom_writes']==0
    if kind=='temperature':
        result=next(e for e in events if e['event']=='temperature_conversion')
        digits=next(e for e in events if e['event']=='temperature_digits')
        rendered=sum(d*10**(3-i) for i,d in enumerate(digits['digits']))*(-1 if digits['negative'] else 1)
        assert rendered==result['output_tenths'],(result,digits)
        result={**result,'input_tenths_c':value,'digit_readback_tenths':rendered}
    else:
        result=next(e for e in events if e['event']=='altitude_conversion' and not e['clamped'])
        result={**result,'input_m':value,'clamped_display':next(e['value'] for e in events if e['event']=='altitude_conversion' and e['clamped'])}
    assert result['preference']==preference
    return result

def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--binary',type=Path,default=ROOT/'fitmeter-lab')
    ap.add_argument('--firmware',type=Path,default=DEFAULT_FIRMWARE)
    ap.add_argument('--output',type=Path,default=ROOT/'results/unit-conversions.json')
    ap.add_argument('--full',action='store_true',help='Every Celsius tenth in modeled sensor range, -40..85 C')
    a=ap.parse_args();assert hashlib.sha256(a.firmware.read_bytes()).hexdigest()==FIRMWARE_SHA256
    checks=[];temps=range(-400,851) if a.full else [-400,-178,-102,-1,0,1,130,137,200,250,370,850]
    max_error=0;examples=[]
    with tempfile.TemporaryDirectory(prefix='fitmeter-unit-probe-') as td:
        folder=Path(td)
        for value in temps:
            for pref in (0,1):
                result=probe(a.binary,a.firmware,folder,'temperature',value,pref)
                # Signed division truncates toward zero, before adding 32 F.
                expected=(abs(value*9)//5)*(1 if value>=0 else -1)+320 if pref==0 else value
                assert result['output_tenths']==expected,result
                if pref==0:max_error=max(max_error,abs(expected/10-(value*.18+32)))
                if value in (-400,-178,-102,-1,0,1,137,200,250,370,850):examples.append(result)
        for value in (-10000,-3334,-1000,-1,0,1,100,300,1000,3333,3334,10000):
            for pref in (0,1):
                result=probe(a.binary,a.firmware,folder,'altitude',value,pref)
                expected=value*3 if pref==0 else value
                assert result['value']==expected,result
                assert result['clamped_display']==max(-9999,min(9999,expected)),result
                checks.append(result)
    result={'passed':True,'firmware_sha256':FIRMWARE_SHA256,'physical_hardware_used':False,
        'temperature_inputs':len(temps),'temperature_executions':len(temps)*2,
        'max_conversion_error_f':round(max_error,8),'temperature_examples':examples,
        'altitude_executions':len(checks),'altitude_examples':checks,
        'feet_scale_error_percent':(3*.3048-1)*100,
        'limits':'Post-sensor display routines, not ambient accuracy, underwater use, or Wii U graph conversion.'}
    a.output.parent.mkdir(parents=True,exist_ok=True);a.output.write_text(json.dumps(result,indent=2)+'\n')
    print(json.dumps({k:v for k,v in result.items() if not k.endswith('_examples')}))
if __name__=='__main__':main()
