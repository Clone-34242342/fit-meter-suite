#!/usr/bin/env python3
"""Reproduce byte-level findings and selected disassembly from a local RL78 dump."""
import argparse, hashlib, json, re, struct, subprocess
from pathlib import Path

def crc8(data):
    c=0
    for x in data:
        c ^= x
        for _ in range(8): c=((c<<1) ^ (7 if c&128 else 0)) & 255
    return c

def main():
    ap=argparse.ArgumentParser(); ap.add_argument('firmware',type=Path)
    ap.add_argument('--objdump',type=Path,required=True); ap.add_argument('--out',type=Path,required=True)
    a=ap.parse_args(); b=a.firmware.read_bytes(); a.out.mkdir(parents=True,exist_ok=True)
    assert len(b)==65536, 'Expected 64 KiB dump'
    vectors={f'0x{i:02x}':f'0x{struct.unpack_from("<H",b,i)[0]:04x}' for i in range(0,128,2) if b[i:i+2]!=b'\xff\xff'}
    table=bytes(crc8(bytes([i])) for i in range(256)); crc_offset=b.find(table)
    strings=[{'offset':f'0x{m.start():04x}','text':m.group().decode('ascii')} for m in re.finditer(rb'[\x20-\x7e]{5,}',b)]
    text=subprocess.check_output([str(a.objdump.resolve()),'-D','-b','binary','-m','rl78','--start-address=0xce','--stop-address=0xf5ac',str(a.firmware)],text=True)
    (a.out/'linear-disassembly.s').write_text(text)
    rows=[]; calls=[]
    for line in text.splitlines():
        m=re.match(r'\s*([0-9a-f]+):\s+((?:[0-9a-f]{2}\s+)+)\s*(.*)',line)
        if not m: continue
        address=int(m[1],16); asm=m[3]; rows.append((address,line,asm))
        target=re.search(r'\bcall\s+[^\s]*0x([0-9a-f]+)',asm)
        if target: calls.append((address,int(target[1],16)))
    (a.out/'direct-calls.tsv').write_text('caller\tcallee\n'+''.join(f'0x{x:04x}\t0x{y:04x}\n' for x,y in calls))
    # Linear decoding also visits data. These are candidates, not a complete call graph.
    xrefs=[]
    for s in strings:
        target=int(s['offset'],16)
        for address,line,asm in rows:
            if re.search(r'#0x'+f'{target:x}'+r'\b',asm): xrefs.append({'address':f'0x{address:04x}','string':s['offset'],'text':s['text']})
    focused={
      'startup':(0x446,0x4c1),'crc8':(0x6797,0x67cd),
      'sync_and_factory_entry':(0x67cd,0x6840),'command_dispatch':(0xc063,0xc0f7),
      'diagnostic_receive':(0xc408,0xc4b9),'connection':(0xc836,0xcafa),
      'factory_entry':(0xd0f9,0xd143),'factory_test_loop':(0xd143,0xd20e),
      'sensors':(0xd20e,0xd30c),'factory_dispatch':(0xd587,0xd60a),
      'line_test':(0xd62b,0xd6c0),'button_scan':(0x1203,0x1394),
      'button_factory_events':(0xd4be,0xd587),'extra_write_ids':(0xcda8,0xcea4)}
    for name,(start,end) in focused.items():
        (a.out/f'{name}.s').write_text('\n'.join(line for addr,line,_ in rows if start<=addr<end)+'\n')
    report={'size':len(b),'sha256':hashlib.sha256(b).hexdigest(),'md5':hashlib.md5(b).hexdigest(),
      'last_non_ff':hex(max(i for i,x in enumerate(b) if x!=255)), 'vectors':vectors,
      'option_bytes':b[0xc0:0xc4].hex(' '),'security_id':b[0xc4:0xce].hex(' '),
      'crc8_table':hex(crc_offset),'strings':strings,'string_xrefs':xrefs,
      'ircu_type_map':{hex(b[i]):b[i+1] for i in range(0x3158,0x3168,2)},
      'method':'GNU binutils RL78 linear disassembly; data also decodes as instructions; focused slices manually reviewed'}
    (a.out/'inventory.json').write_text(json.dumps(report,indent=2)+'\n')
    print(json.dumps({k:report[k] for k in ('size','sha256','last_non_ff','crc8_table')},indent=2))
if __name__=='__main__': main()
