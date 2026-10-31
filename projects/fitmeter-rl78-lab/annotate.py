#!/usr/bin/env python3
"""Render a JSONL instruction trace with an existing GNU objdump listing."""
import argparse,json,re
from pathlib import Path
p=argparse.ArgumentParser(description=__doc__)
p.add_argument('--listing',type=Path,required=True)
p.add_argument('--trace',type=Path,required=True)
p.add_argument('--output',type=Path,required=True)
a=p.parse_args();listing={}
for line in a.listing.read_text().splitlines():
    match=re.match(r'\s*([0-9a-f]+):\s*(.*)',line)
    if match:listing[int(match[1],16)]=match[2]
with a.output.open('w') as out:
    for line in a.trace.read_text().splitlines():
        event=json.loads(line)
        if event['event']=='step':
            out.write(f"{event['step']:7d} PC={event['pc']:05X} AX={event['ax']:04X} BC={event['bc']:04X} DE={event['de']:04X} HL={event['hl']:04X} SP={event['sp']:04X} PSW={event['psw']:02X}  {listing.get(event['pc'],'[not in listing]')}\n")
        elif event['event']=='write':
            out.write(f"        WRITE [{event['address']:05X}] <- {event['value']:02X} at PC={event['pc']:05X}\n")
