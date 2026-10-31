#!/usr/bin/env python3
"""Replay a saved hardware receive timeline through the actual 3DS protocol core.
A missing F3 must remain a failed connection. This does not invent optical events
or validate hardware timing: it tests how software handles the recorded evidence.
"""
import argparse,ctypes as C,hashlib,json,subprocess,tempfile
from pathlib import Path
from bridge_replay import ROOT,Frame,Session,TX,RX

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--target',type=int,choices=[3,4],default=4,help='Advertisement target used by the saved test')
    p.add_argument('--capture',type=Path,default=ROOT/'fixtures/hardware-v1.20.json')
    p.add_argument('--protocol-source',type=Path,default=((ROOT.parent/'fitmeter-ir-bridge/3ds/source/protocol.c') if (ROOT.parent/'fitmeter-ir-bridge/3ds/source/protocol.c').exists() else ROOT/'fixtures/protocol.c'))
    p.add_argument('--output',type=Path,default=ROOT/'results/hardware-failure-replay.json');a=p.parse_args()
    capture=json.loads(a.capture.read_text())['plan'];arrivals=[e for e in capture['trace'] if e['direction']=='RX'];expected=[e['hex'] for e in capture['trace'] if e['direction']=='TX'];clock=0;cursor=0;backing=None;sent=[];errors=[]
    with tempfile.TemporaryDirectory(prefix='fitmeter-recorded-replay-') as td:
        so=Path(td)/'protocol.so';subprocess.run(['cc','-O2','-shared','-fPIC',str(a.protocol_source),'-o',str(so)],check=True);lib=C.CDLL(str(so))
        lib.fm_decode.argtypes=[C.POINTER(C.c_uint8),C.c_size_t,C.POINTER(Frame)];lib.fm_decode.restype=C.c_int
        lib.fm_connect_target.argtypes=[C.POINTER(Session),C.c_uint8];lib.fm_connect_target.restype=C.c_int
        @TX
        def transmit(_io,data,n):sent.append(C.string_at(data,n).hex());return 0
        @RX
        def receive(_io,out,timeout):
            nonlocal clock,cursor,backing
            try:
                if clock>=capture['elapsed_ms']:return -2
                deadline=min(clock+timeout,capture['elapsed_ms'])
                if cursor<len(arrivals) and arrivals[cursor]['at_ms']<=deadline:
                    event=arrivals[cursor];cursor+=1;clock=max(clock,event['at_ms']);data=bytes.fromhex(event['hex']);backing=(C.c_uint8*len(data)).from_buffer_copy(data)
                    if lib.fm_decode(backing,len(data),out)!=len(data):raise ValueError('Invalid saved RX frame')
                    return 0
                clock=deadline;return -2 if clock>=capture['elapsed_ms'] else -1
            except Exception as error:errors.append(str(error));return -2
        session=Session();session.tx=transmit;session.rx=receive;result=lib.fm_connect_target(C.byref(session),a.target)
    report={'target':a.target,'capture':str(a.capture),'protocol_sha256':hashlib.sha256(a.protocol_source.read_bytes()).hexdigest(),'expected_connection':'failure','connection_result':result,'recorded_tx':expected,'replayed_tx':sent,'exact_tx_match':sent==expected,'virtual_elapsed_ms':clock,'errors':errors,'physical_IR_simulated':False,'passed':result!=0 and sent==expected and not errors}
    a.output.parent.mkdir(parents=True,exist_ok=True);a.output.write_text(json.dumps(report,indent=2)+'\n');print(json.dumps(report))
    if not report['passed']:raise SystemExit(1)
if __name__=='__main__':main()
