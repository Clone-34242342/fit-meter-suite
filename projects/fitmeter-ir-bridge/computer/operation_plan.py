"""Encode a validated profile for local 3DS execution; upload never transmits IR."""
import struct,zlib,sys
from pathlib import Path
from datetime import datetime
from zoneinfo import ZoneInfo
from bridge_client import rpc
LAB=Path(__file__).resolve().parents[2]/'fitmeter-rl78-lab'
def prepare(operation):
    sys.path.insert(0,str(LAB))
    now=datetime.now(ZoneInfo('America/New_York'));clock=bytes([0,now.year-2000,now.month,now.day,now.hour,now.minute])
    if operation=='sync':kind=3;writes=[{'command':0x81,'bank':0,'hex':clock.hex()}]
    elif operation=='little-mac':
        from recorded_registration import load_profile
        kind=2;writes=[dict(w) for w in load_profile()['writes']]
        for w in writes:
            if w['command']==0x81:w['hex']=clock.hex()
    elif operation=='pair':
        from game_assets import extract
        kind=1;assets=extract();writes=[{'command':0x81,'bank':0,'hex':clock.hex()},*assets['banks'],{'command':0x85,'bank':0,'hex':'74011c000001010000000000000001'},{'command':0x80,'bank':0,'hex':'1122334455667788ff'}]
    else:raise ValueError('Unsupported physical operation')
    body=b'FMOP'+bytes([kind,len(writes),0,0])
    for w in writes:
        data=bytes.fromhex(w['hex']);body+=struct.pack('!BHH',w['command'],w['bank'],len(data))+data
    if len(body)>65536:raise ValueError('Operation exceeds 3DS buffer')
    return body

def upload(body,api='http://127.0.0.1:33334'):
    crc=zlib.crc32(body)
    try:
        r=rpc('operation_begin',api=api,size=len(body),crc32=crc)
        if not r.get('ok'):raise RuntimeError(r)
        for offset in range(0,len(body),4096):
            r=rpc('operation_chunk',api=api,hex=body[offset:offset+4096].hex())
            if not r.get('ok'):raise RuntimeError(r)
        r=rpc('operation_commit',api=api)
        if not r.get('ok'):raise RuntimeError(r)
        return crc
    except Exception:
        try:rpc('operation_cancel',api=api)
        except Exception:pass
        raise
