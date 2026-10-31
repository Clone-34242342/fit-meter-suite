#!/usr/bin/env python3
"""Offline UART receive-enable study using captured packets and the original ROM.
This is a bit-level hypothesis model, not measured optical timing or a packet
repair algorithm. Source frames come from another saved recording.
"""
import argparse,json,tempfile
from pathlib import Path
from capture_lab import ROOT,DIAGNOSTICS,read_events,transactions,donors,normalize,packet,run_firmware
SAMPLES=16

def uart_receive(source,start_sample):
    # Ideal 115200 8N1 line after IrDA decoding. A newly enabled UART may
    # acquire low as start; framing errors are retained rather than repaired.
    bits=[bit for b in source for bit in [0]+[(b>>i)&1 for i in range(8)]+[1]]
    out=bytearray();errors=[];t=start_sample
    while t+152<len(bits)*SAMPLES:
        if bits[t//SAMPLES]:t+=1;continue
        out.append(sum(bits[(t+24+i*SAMPLES)//SAMPLES]<<i for i in range(8)))
        if not bits[(t+152)//SAMPLES]:errors.append(len(out)-1)
        t+=160
    return bytes(out),errors

def study(output):
    capture=DIAGNOSTICS/'v1.56-review-20261030-193615/events.jsonl'
    session=transactions(read_events(capture))[1]
    bad=session['damaged'][0];actual=bytes.fromhex(bad['hex']);cid=19
    refs=donors(DIAGNOSTICS.glob('*/events.jsonl'))[tuple(bad['request'])]
    found=None
    for ref in refs:
        source=normalize(bytes.fromhex(ref['hex']),cid)
        if len(source)!=len(actual)+3:continue
        for sample in range(0,50*SAMPLES):
            decoded,errors=uart_receive(source,sample)
            if decoded==actual:found=(ref,source,sample,decoded,errors);break
        if found:break
    if found is None:raise ValueError('No exact UART-start match found; do not claim this hypothesis reproduces the capture')
    ref,source,sample,decoded,errors=found
    output.mkdir(parents=True,exist_ok=True)
    image=ROOT.parent/'fitmeter-ir-bridge/diagnostics/timing-clock-audit-20261030/before-v1.56.eeprom.bin'
    # Replay complete arrival history with either byte-level modeled result.
    index=session['arrivals'].index(bad)
    damaged=[dict(x) for x in session['arrivals']];damaged[index]['hex']=decoded.hex()
    # Positive control stops after the target packet so ACK count cannot be
    # confused by the later recorded retry (which early reception would avoid).
    early=[dict(x) for x in session['arrivals'][:index+1]]
    intact,early_errors=uart_receive(source,0)
    if intact!=source or early_errors:raise ValueError('Early-enable control decoder lost data')
    early[-1]['hex']=intact.hex()
    raw=run_firmware(damaged,image,output/'late-start-native.jsonl')
    control=run_firmware(early,image,output/'early-start-native.jsonl')
    prefix=run_firmware(damaged[:index+1],image,output/'late-start-prefix-native.jsonl')
    additional=len(control['tx'])>len(prefix['tx']) and bytes.fromhex(control['tx'][-1])[-2]==0xf3
    report={'hypothesis':'UART starts mid-character','capture':str(capture),'source':ref['source'],'source_frame_hex':source.hex(),'captured_damaged_hex':actual.hex(),'modeled_damaged_hex':decoded.hex(),'exact_all_bytes_match':decoded==actual,'source_length':len(source),'received_length':len(actual),'enable_after_start_bits':sample/SAMPLES,'baud_assumption':115200,'enable_after_start_us':sample/SAMPLES*1000000/115200,'modeled_framing_error_byte_indices':errors,'native_late_return':raw['summary']['bc'],'native_rejection_pcs':raw['rejection_pcs'],'early_enable_adds_ack':additional,'early_control_return':control['summary']['bc'],'physical_timing_measured':False,'physical_fix_proven':False,'assumptions':['Ideal 8N1 line after IrDA decoding; no optical pulses, analog envelope, oscillator drift, or FIFO-overrun model.','UART may acquire low immediately when enabled and retains framing-error bytes.','Enable phase found by searching saved data, not measured on the console.','Original-ROM replay starts at focused session entry with recorded CID and a saved EEPROM.'],'fix_direction':'Enable and settle RX before the reply starts; avoid restart/reset windows. A parser cannot recover the missing bytes. IRU serializes TX/RX and its TX worker delays completion, so app-only rearming after completion may be too late.'}
    (output/'report.json').write_text(json.dumps(report,indent=2)+'\n')
    return report

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--output',type=Path,default=ROOT/'results/uart-turnaround');a=p.parse_args();r=study(a.output)
    print(json.dumps({k:r[k] for k in ('exact_all_bytes_match','source_length','received_length','enable_after_start_bits','enable_after_start_us','native_late_return','native_rejection_pcs','early_enable_adds_ack','physical_fix_proven')}))
if __name__=='__main__':main()
