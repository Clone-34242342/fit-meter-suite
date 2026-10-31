#!/usr/bin/env python3
"""Inspect binary IRC captures or Fit Meter Lab's timestamped frames.log. No dependencies."""
import argparse, json, re
from pathlib import Path
from analyze_firmware import crc8

def frames(data):
    pos=0
    while pos<len(data):
        start=data.find(b'\xa5',pos)
        if start<0: break
        if len(data)-start<3: yield {'offset':start,'error':'truncated header'}; break
        flag=data[start+2]; h=4 if flag&64 else 3
        if len(data)-start<h: yield {'offset':start,'error':'truncated large header'}; break
        n=((flag&63)<<8)|data[start+3] if h==4 else flag&63
        end=start+h+n
        if end>=len(data): yield {'offset':start,'error':'truncated frame','body_length':n}; break
        body=data[start+h:end]; control=bool(flag&128)
        row={'offset':start,'cid':f'{data[start+1]:02x}','control':control,'crc_ok':crc8(data[start:end])==data[end],'body_length':n}
        if control: row['payload']=body.hex(' ')
        elif len(body)>=3:
            row.update(response=int.from_bytes(body[:2],'big'),ircu=f'{body[2]:02x}',payload=body[3:].hex(' '))
        else: row['error']='short data body'
        yield row
        pos=end+1 if row['crc_ok'] else start+1

def main():
    ap=argparse.ArgumentParser(); ap.add_argument('capture',type=Path); a=ap.parse_args()
    if a.capture.suffix=='.log':
        for line in a.capture.read_text().splitlines():
            m=re.fullmatch(r'(\d+) (RX|TX) ([0-9a-fA-F]+)',line)
            if not m: continue
            for row in frames(bytes.fromhex(m[3])):
                row.update(timestamp_ms=int(m[1]),direction=m[2]); print(json.dumps(row))
    else:
        for row in frames(a.capture.read_bytes()): print(json.dumps(row))
if __name__=='__main__': main()
