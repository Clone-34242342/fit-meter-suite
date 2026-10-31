#!/usr/bin/env python3
"""Execute a bounded, offline firmware regression suite and save reproducible evidence.
All device state seeds and hardware substitutions are explicit. No sockets or 3DS control.
"""
import argparse,hashlib,json,subprocess
from pathlib import Path
ROOT=Path(__file__).resolve().parent
DEFAULT_FIRMWARE=Path(__import__("os").environ.get("FITMETER_FIRMWARE", 'Fit Meter (World).bin'))
FIRMWARE_SHA256='8d8f0301acec2d6fdd254f5bb23d8830e70710709cb8217e6f075388c0e897b6'
def crc(data):
    value=0
    for byte in data:
        value^=byte
        for _ in range(8):value=((value<<1)^(7 if value&128 else 0))&255
    return value
def frame(cid,payload,control=False,credit=1):
    body=payload if control else credit.to_bytes(2,'big')+payload
    if len(body)>63:raise ValueError('Suite only uses short IRC frames')
    data=bytes([0xa5,cid,(128 if control else 0)|len(body)])+body
    return data+bytes([crc(data)])
def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--firmware',type=Path,default=DEFAULT_FIRMWARE)
    parser.add_argument('--binary',type=Path,default=ROOT/'fitmeter-lab')
    parser.add_argument('--output',type=Path,default=ROOT/'results')
    args=parser.parse_args();digest=hashlib.sha256(args.firmware.read_bytes()).hexdigest()
    if digest!=FIRMWARE_SHA256:raise SystemExit('Firmware hash mismatch: scenario addresses are valid only for the documented image.')
    args.output.mkdir(parents=True,exist_ok=True);checks=[]
    rom=args.firmware.read_bytes();types={rom[a]:rom[a+1] for a in range(0x3158,0x3168,2)}
    tables={role:{str(state):{f'{packet:02X}':f'{int.from_bytes(rom[base+state*16+index*2:base+state*16+index*2+2],"little"):04X}' for packet,index in types.items()} for state in range(4)} for role,base in [('role_1_and_3',0x31ba),('role_2',0x316a)]}
    (args.output/'dispatch-tables.json').write_text(json.dumps(tables,indent=2)+'\n')
    def run(name,scenario,frames=(),extra=(),trace=False,steps=12000):
        cmd=[str(args.binary.resolve()),'--firmware',str(args.firmware.resolve()),'--scenario',scenario,'--max-steps',str(steps),*map(str,extra)]
        for packet in frames:
            cmd+=['--rx-timeout'] if packet is None else ['--rx',packet.hex()]
        if trace:cmd+=['--trace',str(args.output/(name+'.instructions.jsonl')),'--instructions']
        result=subprocess.run(cmd,capture_output=True,text=True,timeout=20,check=True)
        if result.stderr:raise RuntimeError(result.stderr)
        events=[json.loads(line) for line in result.stdout.splitlines()]
        summary=events[-1];assert summary['event']=='summary'
        (args.output/(name+'.events.jsonl')).write_text(result.stdout)
        return events,summary
    def check(name,condition,detail):
        checks.append({'check':name,'passed':bool(condition),'detail':detail})
        if not condition:raise AssertionError(name+': '+str(detail))
    def tx(events):return [e['hex'] for e in events if e['event']=='captured_ir_transmit']
    accept=frame(0x11,b'\x02',True)
    events,s=run('wiiu-accept','connection',[accept],trace=True)
    check('Wii U accept emits firmware-built F3',s['connected']==1 and s['role']==1 and tx(events)==[frame(0x11,b'\xf3',credit=0).hex()],s)
    events,s=run('peer-id-accept','connection',[frame(0x22,b'\x02',True)],trace=True)
    check('Alternate advertised ID selects role 3',s['connected']==1 and s['role']==3 and tx(events)==[frame(0x22,b'\xf3',credit=0).hex()],s)
    offer=frame(0,b'\x01\x04\x04\x33',True)
    events,s=run('peer-offer','connection',[offer],trace=True)
    check('Peer offer selects role 2 and app state 4',s['connected']==1 and s['role']==2 and s['app_state']==4 and tx(events)==[frame(0x33,b'\x02',True).hex()],s)
    events,s=run('foreign-session-id','connection',[frame(0x44,b'\x02',True)])
    check('Unknown connection ID rejected',not s['connected'] and not tx(events),s)
    events,s=run('missing-header','connection',[bytes([0x02])])
    check('Bare accept without A5 header rejected',not s['connected'] and not tx(events),s)
    events,s=run('extra-wiiu-control-wrapper','connection',[bytes([1,0,5])+accept])
    check('Wii U control request wrapper is not a meter IRC frame',not s['connected'] and not tx(events),s)
    rejected=0
    for index in range(len(accept)):
        for bit in range(8):
            broken=bytearray(accept);broken[index]^=1<<bit
            _,s=run(f'bitflip-{index}-{bit}','connection',[broken])
            rejected+=not s['connected'] and not s['tx_count']
    check('All 40 single-bit corruptions of accept rejected',rejected==40,{'rejected':rejected})
    accepted=0
    for cid in range(1,256):
        _,s=run(f'cid-{cid:02x}','connection',[frame(cid,b'\x02',True)],extra=['--write',f'ff212:{cid:x}'])
        accepted+=s['connected']==1 and s['role']==1 and s['connection_id']==cid
    check('All 255 nonzero current Wii U IDs accepted',accepted==255,{'accepted':accepted,'identity_storage_present':False})
    # Reproduce the prior candidate debug sequence without altering dispatch state.
    events,s=run('peer-ff-request-rejected','session',[offer,frame(0x33,b'\xf4\xff\0\0'),frame(0x33,b'\xf1\x58')],trace=True)
    check('Peer FF request fails before data payload',s['stop']=='session_return' and s['session_status']==0xe4 and s['rx_consumed']==2 and not any(e['event']=='live_sensor_entry' for e in events),s)
    events,s=run('peer-ready-advances','session',[offer,frame(0x33,b'\xf3',credit=255)],trace=True)
    check('Peer ready makes meter request identity',frame(0x33,b'\xf4\0\0\0',credit=0).hex() in tx(events),s)
    # Role 3 is the responder to the meter's own alternate advertisement.
    # This is distinct from role 2 (meter accepting an offer from our side).
    role3_cid=0x23
    role3_connect=[None,frame(role3_cid,b'\x02',True)]
    request=frame(role3_cid,b'\xf4\xff\0\0')
    final=frame(role3_cid,b'\xf1\x58')
    events,s=run('role3-debug-unseeded','session',role3_connect+[request,final],extra=['--watch-prerequisites'],trace=True)
    writes=[(e['pc'],e['address'],e['value']) for e in events if e['event']=='prerequisite_write']
    check('Unseeded role 3 establishes debug prerequisites from protocol',s['stop']=='live_sensor_entry' and s['role']==3 and s['payload_first']==0xf2 and (0xca3b,0xffc4b,3) in writes and (0xc06b,0xffc52,0xff) in writes and (0xc0ee,0xffc4d,3) in writes,s)
    check('Role 3 exchange emits initial ready, continue and final ACK',tx(events)==[frame(0,b'\x01\x03\x04\x12',True).hex(),frame(0,b'\x01\x04\x04\x23',True).hex(),frame(role3_cid,b'\xf3',credit=0).hex(),frame(role3_cid,b'\xf2',credit=0).hex(),frame(role3_cid,b'\xf3',credit=0).hex()],tx(events))
    check('Debug exchange does not enter factory or storage-write routines',not any(e['event'] in ('factory_entry','storage_write_entry') for e in events),s)
    for name,packets in [('without-request',role3_connect+[final]),('without-final',role3_connect+[request]),('wrong-command',role3_connect+[frame(role3_cid,b'\xf4\xfe\0\0'),final])]:
        events,s=run('role3-'+name,'session',packets,extra=['--watch-prerequisites'],trace=True)
        check('Role 3 '+name+' does not enter live sensors',s['stop']!='live_sensor_entry',s)
    for name,which in [('request-crc',0),('data-crc',1)]:
        packets=[request,final];bad=bytearray(packets[which]);bad[-1]^=1;packets[which]=bytes(bad)
        events,s=run('role3-bad-'+name,'session',role3_connect+packets,trace=True)
        check('Role 3 bad '+name+' rejected',s['stop']!='live_sensor_entry',s)
    events,s=run('role3-unmasked-selector','session',role3_connect+[request,frame(role3_cid,b'\xf1\xf2')],trace=True)
    check('Unmasked F2 decodes to 58 and executes STOP',s['stop']=='cpu_trap' and s['payload_first']==0x58 and s['pc']==0xd13d,s)
    for selector,stop in [(0xf0,'storage_write_entry'),(0xf1,'factory_entry')]:
        events,s=run(f'role3-selector-{selector:02x}','session',role3_connect+[request,frame(role3_cid,bytes([0xf1,selector^0xaa]))],trace=True)
        check(f'Unseeded selector {selector:02X} reaches {stop}',s['stop']==stop,s)
    events,s=run('role3-storage-98-ff','session',role3_connect+[request,final],extra=['--storage-98','255','--watch-prerequisites'],trace=True)
    check('Storage record 98 equal FF does not block role 3 debug',s['stop']=='live_sensor_entry' and s['role']==3,s)
    # Conditional execution only: these are explicit internal state fixtures.
    data=frame(0x33,b'\xf1\x58')
    events,s=run('seeded-debug-live-sensor','seeded-debug-session',[data],trace=True)
    check('Given debug prerequisites: framed 58 decoded to F2, acknowledged, dispatched',s['stop']=='live_sensor_entry' and s['payload_first']==0xf2 and s['session_status']==0xda and tx(events)==[frame(0x33,b'\xf3',credit=0).hex()],s)
    for role in (1,3):
        events,s=run(f'seeded-debug-role-{role}','seeded-debug-session',[data],extra=['--write',f'ffc4b:{role}'],trace=True)
        if role==3:check('Same debug prerequisites work for role 3',s['stop']=='live_sensor_entry',s)
        else:check('Role 1 does not use the peer debug handler',s['stop']!='live_sensor_entry',s)
    events,s=run('seeded-debug-no-command','seeded-debug-session',[data],extra=['--write','ffc52:fe'],trace=True)
    check('Missing FF command prerequisite does not enter debug',s['stop']!='live_sensor_entry',s)
    events,s=run('seeded-debug-no-state','seeded-debug-session',[data],extra=['--write','ffc4d:0'],trace=True)
    check('Missing write-state prerequisite does not enter debug',s['stop']!='live_sensor_entry',s)
    bad=bytearray(data);bad[-1]^=1
    events,s=run('seeded-debug-bad-crc','seeded-debug-session',[bad],trace=True)
    check('Bad CRC cannot take seeded debug path',s['stop']!='live_sensor_entry',s)
    for subcommand,expected in [(0xf0,'storage_write_entry'),(0xf1,'factory_entry'),(0xf2,'live_sensor_entry'),(0,'cpu_trap')]:
        events,s=run(f'dispatch-{subcommand:02x}','debug-dispatch',extra=['--subcommand',hex(subcommand)],trace=True)
        if subcommand==0:check('Unknown diagnostic selector executes STOP',s['stop']=='cpu_trap' and s['pc']==0xd13d,s)
        else:check(f'Diagnostic selector {subcommand:02X} routes to {expected}',s['stop']==expected,s)
    _,boot=run('reset-boot','boot',steps=20000000)
    check('Reset boot executes and reaches unmodeled timer wait',boot['stop']=='step_limit' and boot['pc'] in (0xe20,0xe23),boot)
    _,timer_boot=run('reset-boot-synthetic-timer','boot-timer',steps=20000000)
    check('Original timer ISR completes first boot delay under synthetic events',timer_boot['timer_interrupts']==32 and timer_boot['timer_wait_completions']>=1 and timer_boot['stop']=='timer_event_budget',timer_boot)
    report={'firmware_sha256':digest,'physical_hardware_used':False,'checks':checks,'passed':len(checks),'limitations':['Byte-level IR hooks replace original pulse timing and interrupts.','Focused scenarios start at function entries or caller boundary with explicit RAM seeds.','Role-3 protocol reachability is demonstrated at the byte boundary; physical IR remains unverified.','Reset boot stalls awaiting a timer interrupt; this is not a complete Fit Meter board emulator.','This protocol suite does not enable the optional debugger LCD/PWM model. Sensors and real IR waveforms remain incomplete.']}
    (args.output/'report.json').write_text(json.dumps(report,indent=2)+'\n')
    print(json.dumps({'passed':len(checks),'output':str(args.output),'firmware_sha256':digest}))
if __name__=='__main__':main()
