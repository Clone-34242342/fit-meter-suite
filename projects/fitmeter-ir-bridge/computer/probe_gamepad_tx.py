#!/usr/bin/env python3
"""Explicit 3DS→GamePad optical test. Run only after the GamePad setup is ready.
Advertises as a meter once, records the GamePad's response, then stops reception.
No identity, registration, reset or debug payload is sent.
"""
import argparse,json
from pathlib import Path
from bridge_client import rpc
from analyze_recordings import crc

def advertisement(cid):
    if not 1<=cid<=255:raise ValueError('Nonzero public connection ID required')
    p=bytes([0xa5,0,0x84,1,3,4,cid]);return p+bytes([crc(p)])

def accepted(data,cid):
    return any(data[i:i+4]==bytes([0xa5,cid,0x81,2]) and crc(data[i:i+4])==data[i+4] for i in range(max(0,len(data)-4)))

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--output',type=Path,required=True);p.add_argument('--cid',type=lambda s:int(s,0),default=0x5a);a=p.parse_args();a.output.mkdir(parents=True,exist_ok=False)
    before=rpc('status');(a.output/'before.json').write_text(json.dumps(before,indent=2)+'\n')
    if not before.get('online') or before['device'].get('music_mode'):raise RuntimeError('Bridge must be online with music mode off')
    listing=rpc('recordings')
    if not listing.get('ok') or listing['recordings']['recording']:raise RuntimeError('Local recording is active; do not interrupt it')
    packet=advertisement(a.cid)
    try:r=rpc('txrx',hex=packet.hex(),timeout_ms=1500,max_bytes=4096,idle_ms=4)
    finally:rpc('stop')
    (a.output/'result.json').write_text(json.dumps(r,indent=2)+'\n')
    data=bytes.fromhex(r.get('hex',''));good=bool(r.get('ok')) and accepted(data,a.cid)
    report={'advertisement_hex':packet.hex(),'raw_reply_hex':data.hex(),'gamepad_accepted_advertisement':good,'outbound_optical_reception_confirmed':good,'full_sync_performed':False,'interpretation':'GamePad returned the matching CRC-valid acceptance; outbound 3DS IR worked for this packet.' if good else 'No matching acceptance captured; GamePad readiness, emission and reception remain possible causes.'}
    (a.output/'analysis.json').write_text(json.dumps(report,indent=2)+'\n')
    for op in ['log','status']:(a.output/(op+'.json')).write_text(json.dumps(rpc(op),indent=2)+'\n')
    print(json.dumps(report,indent=2))
if __name__=='__main__':main()
