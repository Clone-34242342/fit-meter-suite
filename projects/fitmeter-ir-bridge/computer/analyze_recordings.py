#!/usr/bin/env python3
"""CRC-check every downloaded passive recording, keeping unframed bytes explicit."""
import argparse,json,collections
from pathlib import Path
from collect_recordings import decode
NAMES={0:'identity',1:'clock',2:'MET/activity history',3:'altitude history',4:'activity tags',5:'calories',6:'steps',0x80:'set identity',0x81:'set clock',0x82:'set localization',0x83:'set Mii icon',0x84:'set Mii info',0x85:'set personal data',0xf0:'reset'}
def crc(data):
    c=0
    for b in data:
        c^=b
        for _ in range(8):c=((c<<1)^(7 if c&128 else 0))&255
    return c

def analyze(data):
    decoded=decode(data);raw=bytearray();times=[]
    for c in decoded['chunks']:
        b=bytes.fromhex(c['hex']);raw.extend(b);times.extend([c['at_us']]*len(b))
    frames=[];i=0;unframed=0
    while i<len(raw):
        if raw[i]!=0xa5 or len(raw)-i<3:i+=1;unframed+=1;continue
        control=bool(raw[i+2]&128);h=4 if raw[i+2]&64 else 3
        if len(raw)-i<h:i+=1;unframed+=1;continue
        body=raw[i+2]&63
        if h==4:body=(body<<8)|raw[i+3]
        size=h+body+1
        if body>4096 or body<(1 if control else 3) or i+size>len(raw) or crc(raw[i:i+size-1])!=raw[i+size-1]:i+=1;unframed+=1;continue
        p=raw[i+h:i+h+body];credit=None if control else int.from_bytes(p[:2],'big');p=p if control else p[2:]
        label=('accept connection' if p[0]==2 else 'close connection' if p[0]==15 else 'advertisement' if p[0]==1 else 'other control') if control else {0xf0:'segmented data',0xf1:'final data',0xf2:'acknowledge/continue',0xf3:'final acknowledgement',0xf4:'command',0xf5:'retransmit request'}.get(p[0],'unknown data')
        f={'at_us':times[i],'end_collection_us':times[i+size-1],'cid':raw[i+1],'control':control,'reply_wire_bytes':credit,'payload':p.hex(),'hex':raw[i:i+size].hex(),'kind':label}
        if not control and len(p)==4 and p[0]==0xf4:f.update(command=p[1],command_name=NAMES.get(p[1],'unknown'),argument=int.from_bytes(p[2:],'big'),origin='GamePad/master command')
        frames.append(f);i+=size
    commands=[{k:f[k] for k in ['at_us','command','command_name','argument','reply_wire_bytes']} for f in frames if 'command' in f]
    counts=dict(collections.Counter(f['kind'] for f in frames))
    return {'complete_file':decoded['complete'],'duration_s':None if decoded['duration_us'] is None else decoded['duration_us']/1e6,'raw_bytes':len(raw),'dropped_bytes':decoded['dropped_bytes'],'unframed_bytes':unframed,'valid_frames':len(frames),'counts':counts,'commands':commands,'frames':frames,'sync_success':'Not inferable from this one-sided passive capture alone'}

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('directory',type=Path);a=p.parse_args();reports=[]
    for path in sorted(a.directory.glob('capture-*.fmr')):
        report={'capture_id':int(path.stem.rsplit('-',1)[1]),**analyze(path.read_bytes())};reports.append(report)
        print(json.dumps({k:v for k,v in report.items() if k not in ('frames','commands','sync_success')}))
    out={'recordings':reports,'totals':{'files':len(reports),'raw_bytes':sum(r['raw_bytes'] for r in reports),'valid_frames':sum(r['valid_frames'] for r in reports),'unframed_bytes':sum(r['unframed_bytes'] for r in reports)}}
    (a.directory/'all-recordings-analysis.json').write_text(json.dumps(out,indent=2)+'\n')
if __name__=='__main__':main()
