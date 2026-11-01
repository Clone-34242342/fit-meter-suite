#!/usr/bin/env python3
"""Run the actual 3DS protocol core against original Fit Meter firmware, offline.
The emulator's byte-driver boundary is connected to callbacks in the unmodified C
protocol core. This tests logical exchange, not physical IR or 3DS system services.
"""
import argparse,ctypes as C,hashlib,json,subprocess,tempfile,sys,threading,os
from pathlib import Path
from collections import deque
from replay import ROOT,DEFAULT_FIRMWARE,FIRMWARE_SHA256
class Frame(C.Structure):
    _fields_=[('cid',C.c_uint8),('control',C.c_uint8),('response',C.c_uint16),('payload',C.POINTER(C.c_uint8)),('size',C.c_size_t)]
class HandshakeProbe(C.Structure):
    _fields_=[('cid',C.c_uint8),('initial_ack_received',C.c_uint8),('identity_probe_sent',C.c_uint8),('identity_bytes',C.c_uint8),('identity_result',C.c_int)]
TX=C.CFUNCTYPE(C.c_int,C.c_void_p,C.POINTER(C.c_uint8),C.c_size_t)
RX=C.CFUNCTYPE(C.c_int,C.c_void_p,C.POINTER(Frame),C.c_uint)
class Session(C.Structure):
    _fields_=[('io',C.c_void_p),('tx',TX),('rx',RX),('cid',C.c_uint8),('last',C.c_uint8*4101),('last_size',C.c_size_t)]
def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--firmware',type=Path,default=DEFAULT_FIRMWARE)
    p.add_argument('--binary',type=Path,default=ROOT/'fitmeter-lab')
    p.add_argument('--protocol-source',type=Path,default=((ROOT.parent/'fitmeter-ir-bridge/3ds/source/protocol.c') if (ROOT.parent/'fitmeter-ir-bridge/3ds/source/protocol.c').exists() else ROOT/'fixtures/protocol.c'))
    p.add_argument('--transport-fault',choices=['none','drop-first-acceptance','drop-initial-ack'],default='none',help='Explicit offline optical-loss counterexample; no hardware is simulated')
    p.add_argument('--reply-lag-windows',type=int,choices=[0,1],default=0,help='Offline fault fixture: delay each peer acceptance by one native receive window')
    p.add_argument('--uart-core',action='store_true',help='Route original ROM TX and peer RX through production direct UART C core with modeled hardware calls')
    p.add_argument('--debugger',action='store_true')
    p.add_argument('--board-ui',action='store_true')
    p.add_argument('--stream-events',action='store_true')
    p.add_argument('--debug-page',choices=['sensor','factory'],default='sensor')
    p.add_argument('--mode',choices=['handshake','handshake-probe','debug','identity','pairing','steps','wipe','registration','setup','recorded-setup','sync','import','activity','calories','altitude','tags','sync-dump'],default='debug')
    p.add_argument('--registration-manifest',type=Path)
    p.add_argument('--import-manifest',type=Path)
    p.add_argument('--eeprom-in',type=Path)
    p.add_argument('--eeprom-out',type=Path)
    p.add_argument('--output',type=Path,default=ROOT/'results/actual-3ds-core')
    a=p.parse_args()
    if a.transport_fault!='none' and (a.mode not in ('handshake','handshake-probe') or a.reply_lag_windows):p.error('Packet-loss fixtures require handshake-only mode without late-window fault')
    if a.reply_lag_windows and a.mode!='debug':p.error('Late-reply fixture is limited to debug handshake testing')
    a.output.mkdir(parents=True,exist_ok=True)
    if hashlib.sha256(a.firmware.read_bytes()).hexdigest()!=FIRMWARE_SHA256:raise SystemExit('Unsupported firmware hash')
    with tempfile.TemporaryDirectory(prefix='fitmeter-protocol-replay-') as td:
        wire=None
        if a.uart_core:
            from uart_model import ProductionUART
            wire=ProductionUART(ROOT.parent/'fitmeter-ir-bridge/3ds/source/ir_uart.c',td)
        libpath=Path(os.environ['FITMETER_PROTOCOL_LIBRARY']) if os.environ.get('FITMETER_PROTOCOL_LIBRARY') else Path(td)/'protocol.so'
        if not os.environ.get('FITMETER_PROTOCOL_LIBRARY'):subprocess.run(['cc','-shared','-fPIC','-O2',str(a.protocol_source.resolve()),str(ROOT.parent/'fitmeter-ir-bridge/3ds/source/sync_dump.c'),'-o',str(libpath)],check=True)
        lib=C.CDLL(str(libpath));lib.fm_decode.argtypes=[C.POINTER(C.c_uint8),C.c_size_t,C.POINTER(Frame)];lib.fm_decode.restype=C.c_int
        lib.fm_connect_target.argtypes=[C.POINTER(Session),C.c_uint8];lib.fm_connect_target.restype=C.c_int
        lib.fm_write_raw.argtypes=[C.POINTER(Session),C.c_uint8,C.c_uint16,C.POINTER(C.c_uint8),C.c_size_t];lib.fm_write_raw.restype=C.c_int
        emulator_args=[str(a.binary.resolve()),'--firmware',str(a.firmware.resolve()),'--scenario','session','--interactive','--watch-prerequisites','--trace',str(a.output/'instructions.jsonl'),'--instructions']
        if a.board_ui:emulator_args+=['--board-ui']
        if a.debugger:
            emulator_args.remove('--instructions');emulator_args+=['--debugger','--max-steps','1000000000000' if a.board_ui else '100000000']
        if a.mode in ('wipe','registration','setup','recorded-setup'):
            emulator_args.remove('--instructions');emulator_args+=['--finish-session','--max-steps','50000000' if a.mode in ('setup','recorded-setup') else '3000000']
        if a.mode in ('import','activity','altitude','tags'):emulator_args+=['--max-steps','3000000']
        if a.mode=='import' and a.eeprom_in:
            flag=a.eeprom_in.read_bytes()[0xfc53]
            emulator_args+=['--write',f'ff7f4:{0 if flag==0 else 255:x}'] # Post-boot D5 portrait selector, as loaded by native 54D6.
        if a.mode=='sync-dump':
            if '--instructions' in emulator_args:emulator_args.remove('--instructions')
            emulator_args+=['--max-steps','10000000']
        if a.mode in ('setup','recorded-setup','sync','import'):
            trace_index=emulator_args.index('--trace');del emulator_args[trace_index:trace_index+2]
        if a.eeprom_in:emulator_args+=['--eeprom-in',str(a.eeprom_in.resolve())]
        if a.eeprom_out:emulator_args+=['--eeprom-out',str(a.eeprom_out.resolve())]
        process=subprocess.Popen(emulator_args,stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True,bufsize=1)
        events=deque(maxlen=10000) if a.board_ui and a.debugger else [];reached_debug_entry=False;delayed=[];pending=0;lost_acceptance=False;lost_ack=False;probe_started=False;probe_rx_blocks=0;observed_cid=0;backing=None;failure=[];finished=False
        def send_line(line):process.stdin.write(line+'\n');process.stdin.flush()
        def next_event():
            nonlocal finished,reached_debug_entry
            line=process.stdout.readline()
            if not line:finished=True;return None
            event=json.loads(line);events.append(event)
            if event.get('event') in ('live_sensor_entry','factory_entry'):reached_debug_entry=True
            if a.debugger or a.stream_events:print(json.dumps(event),flush=True)
            if event['event']=='summary':finished=True
            return event
        @TX
        def transmit(_io,data,size):
            nonlocal pending,lost_acceptance,probe_started
            try:
                packet=C.string_at(data,size);event={'event':'actual_3ds_transmit','hex':packet.hex()};events.append(event)
                if a.stream_events:print(json.dumps(event),flush=True)
                if a.mode=='handshake-probe' and len(packet)==10 and packet[5:9]==bytes.fromhex('f4000000'):
                    probe_started=True;events.append({'event':'readonly_identity_probe_after_missing_ack','offered_cid':observed_cid,'physical_timeout_calibrated':False})
                if a.transport_fault=='drop-first-acceptance' and not lost_acceptance and len(packet)==5 and packet[2:4]==b'\x81\x02':
                    lost_acceptance=True;events.append({'event':'modeled_optical_acceptance_loss','hex':packet.hex()});return 0
                if a.reply_lag_windows:delayed.append([packet.hex(),a.reply_lag_windows])
                else:
                    if wire:packet=wire.receive(packet)
                    send_line(packet.hex());pending+=1
                return 0
            except Exception as error:failure.append(str(error));return -1
        def supply_receive():
            nonlocal pending
            if delayed:
                packet,waits=delayed[0]
                if waits:
                    delayed[0][1]-=1;send_line('timeout')
                    event={'event':'modeled_receive_window_expired','held_packet':packet};events.append(event)
                    if a.stream_events:print(json.dumps(event),flush=True)
                else:delayed.pop(0);send_line(packet)
            elif pending:pending-=1
            else:send_line('timeout')
        @RX
        def receive(_io,out,_timeout):
            nonlocal pending,backing,lost_ack,probe_rx_blocks,observed_cid
            try:
                if a.mode=='handshake-probe' and not probe_started and (lost_acceptance or lost_ack):
                    probe_rx_blocks+=1
                    return -1 if probe_rx_blocks==1 else -2
                while not finished:
                    event=next_event()
                    if event is None:break
                    if event['event']=='ir_receive_wait':
                        supply_receive()
                    elif event['event']=='captured_ir_transmit':
                        packet=bytes.fromhex(event['hex'])
                        if wire:wire.send(packet)
                        if len(packet)==8 and packet[:6]==bytes.fromhex('a50084010304'):observed_cid=packet[6]
                        if a.transport_fault=='drop-initial-ack' and not lost_ack and len(packet)==7 and packet[2]==3 and packet[5]==0xf3:
                            lost_ack=True;events.append({'event':'modeled_initial_ack_receive_loss','hex':packet.hex()})
                            if a.mode=='handshake-probe':probe_rx_blocks=1;return -1
                            continue
                        backing=(C.c_uint8*len(packet)).from_buffer_copy(packet)
                        if lib.fm_decode(backing,len(packet),out)!=len(packet):raise RuntimeError('Firmware emitted a frame rejected by actual 3DS parser')
                        return 0
                return -2
            except Exception as error:failure.append(str(error));return -2
        session=Session();session.tx=transmit;session.rx=receive
        try:
            probe_info=HandshakeProbe();probe_identity=(C.c_uint8*9)()
            if a.mode=='handshake-probe':
                lib.fm_connect_identity_probe.argtypes=[C.POINTER(Session),C.c_uint,C.POINTER(C.c_uint8),C.POINTER(HandshakeProbe)];lib.fm_connect_identity_probe.restype=C.c_int
                connected=lib.fm_connect_identity_probe(C.byref(session),100,probe_identity,C.byref(probe_info))
            else:connected=lib.fm_connect_target(C.byref(session),4 if a.mode=='debug' else 3)
            result=-1;operations=[]
            lib.fm_read.argtypes=[C.POINTER(Session),C.c_uint8,C.c_uint16,C.POINTER(C.c_uint8),C.c_size_t,C.POINTER(C.c_size_t)];lib.fm_read.restype=C.c_int
            lib.fm_close.argtypes=[C.POINTER(Session)];lib.fm_close.restype=C.c_int
            def read(cmd,capacity,arg=0):
                out=(C.c_uint8*capacity)();size=C.c_size_t()
                r=lib.fm_read(C.byref(session),cmd,arg,out,capacity,C.byref(size))
                operations.append({'operation':'read','cmd':cmd,'result':r,'hex':bytes(out[:size.value]).hex()});return r
            def write(cmd,data,bank=0):
                buf=(C.c_uint8*len(data)).from_buffer_copy(data);r=lib.fm_write_raw(C.byref(session),cmd,bank,buf,len(data));operations.append({'operation':'write','cmd':cmd,'bank':bank,'result':r,'hex':data.hex()});return r
            if connected==0:
                if a.mode in ('handshake','handshake-probe'):result=0
                elif a.mode=='debug':result=write(0xff,b'\xf1' if a.debug_page=='factory' else b'\xf2')
                elif a.mode=='identity':result=read(0,9)
                elif a.mode=='pairing':
                    result=read(0,9)
                    if not result:result=write(0x80,bytes.fromhex('112233445566778800'))
                    if not result:result=read(0,9)
                    if not result:result=write(0x80,bytes.fromhex('1122334455667788ff'))
                    if not result:result=read(0,9)
                elif a.mode=='import':
                    from custom_data import load_import
                    data=load_import(a.import_manifest)
                    result=0
                    for bank in data['banks']:
                        result=write(bank['command'],bytes.fromhex(bank['hex']),bank['bank'])
                        if result:break
                elif a.mode=='sync':
                    from datetime import datetime
                    from zoneinfo import ZoneInfo
                    now=datetime.now(ZoneInfo('America/New_York'))
                    clock_payload=bytes([0,now.year-2000,now.month,now.day,now.hour,now.minute])
                    result=write(0x81,clock_payload)
                    if not result:result=read(1,16)
                    if not result and operations[-1]['hex']!=clock_payload.hex():raise RuntimeError('Clock readback mismatch')
                elif a.mode=='steps':result=read(6,64,64)
                elif a.mode=='activity':result=read(2,10080,10080)
                elif a.mode=='altitude':result=read(3,10080,10080)
                elif a.mode=='tags':result=read(4,10080,10080)
                elif a.mode=='calories':result=read(5,64,64)
                elif a.mode=='sync-dump':
                    class SyncRecord(C.Structure):
                        _fields_=[('command',C.c_uint8),('argument',C.c_uint16),('size',C.c_uint32),('offset',C.c_uint32),('result',C.c_int)]
                    class SyncDump(C.Structure):
                        _fields_=[('records',SyncRecord*7),('data',C.c_uint8*30495),('complete',C.c_int),('close_result',C.c_int)]
                    dump=SyncDump();lib.fm_sync_collect.argtypes=[C.POINTER(Session),C.POINTER(SyncDump),C.c_void_p];lib.fm_sync_collect.restype=C.c_int
                    result=lib.fm_sync_collect(C.byref(session),C.byref(dump),None)
                    for record in dump.records:
                        operations.append({'operation':'read','cmd':record.command,'arg':record.argument,'result':record.result,'hex':bytes(dump.data[record.offset:record.offset+record.size]).hex()})
                elif a.mode=='wipe':result=write(0xf0,b'\x00')
                elif a.mode=='recorded-setup':
                    from recorded_registration import load_profile
                    profile=load_profile(a.registration_manifest)
                    result=0
                    for bank in profile['writes']:
                        result=write(bank['command'],bytes.fromhex(bank['hex']),bank['bank'])
                        if result:break
                elif a.mode in ('registration','setup'):
                    result=write(0x80,bytes.fromhex('112233445566778800'))
                    if a.mode=='setup' and not result:
                        from game_assets import extract
                        assets=extract()
                        for asset in assets['banks']:
                            result=write(asset['command'],bytes.fromhex(asset['hex']),asset['bank'])
                            if result:break
                        if not result:
                            from datetime import datetime
                            from zoneinfo import ZoneInfo
                            now=datetime.now(ZoneInfo('America/New_York'))
                            result=write(0x81,bytes([0,now.year-2000,now.month,now.day,now.hour,now.minute]))
                        if not result:result=write(0x85,bytes.fromhex('74011c000001010000000000000001'))
                if a.mode!='debug' and not result:lib.fm_close(C.byref(session))
            if a.debugger:
                def forward_commands():
                    for line in sys.stdin:
                        try:send_line(line.strip())
                        except (BrokenPipeError,ValueError):break
                threading.Thread(target=forward_commands,daemon=True).start()
            # Continue firmware through its ACK, status return and diagnostic dispatcher.
            while not finished:
                event=next_event()
                if event is None:break
                if event['event']=='ir_receive_wait':
                    supply_receive()
            process.stdin.close();process.wait(timeout=5)
            stderr=process.stderr.read()
            if stderr:failure.append(stderr)
        finally:
            if process.poll() is None:process.kill();process.wait()
        (a.output/'events.jsonl').write_text(''.join(json.dumps(e)+'\n' for e in events))
        summary=next((e for e in reversed(events) if e['event']=='summary'),{})
        report={'readonly_probe_attempted':probe_started,'readonly_probe_verified':probe_started and connected==0 and probe_info.identity_bytes==9 and probe_info.identity_result==0 and not failure,'initial_ack_received':bool(probe_info.initial_ack_received) if a.mode=='handshake-probe' else None,'identity_probe_result':probe_info.identity_result if probe_started else None,'identity_probe_hex':bytes(probe_identity).hex() if probe_started and probe_info.identity_bytes else None,'offered_connection_id':observed_cid,'transport_fault':a.transport_fault,'modeled_acceptance_lost':lost_acceptance,'modeled_initial_ack_lost':lost_ack,'reply_lag_windows':a.reply_lag_windows,'mode':a.mode,'operations':operations,'firmware_sha256':FIRMWARE_SHA256,'actual_3ds_protocol_sha256':hashlib.sha256(a.protocol_source.read_bytes()).hexdigest(),'connect_result':connected,'write_result':result,'selected_connection_id':session.cid,'firmware_summary':summary,'callback_errors':failure,'physical_hardware_used':False,'debug_RAM_seeded':False,'passed':connected==0 and result==0 and (summary.get('stop')==('factory_entry' if a.debug_page=='factory' else 'live_sensor_entry') and summary.get('role')==3 if a.mode=='debug' else summary.get('stop')=='erase_completed_reinitialization' if a.mode=='wipe' else summary.get('stop')=='sync_finalization_wait' if a.mode in ('registration','setup','recorded-setup') else summary.get('stop')=='session_return' and summary.get('session_status')==0xaa) and not failure}
        if a.debugger and connected==0 and result==0 and reached_debug_entry:report['passed']=True
        if wire:report['uart_model']=wire.summary()
        (a.output/'report.json').write_text(json.dumps(report,indent=2)+'\n');print(json.dumps(report))
        if not report['passed']:raise SystemExit(1)
if __name__=='__main__':main()
