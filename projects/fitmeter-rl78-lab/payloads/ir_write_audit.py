"""Bounded offline IR reachability investigation; this is not a code loader."""
import sys,json,subprocess
from pathlib import Path
import argparse,hashlib
lab=Path(__file__).resolve().parents[1];sys.path.insert(0,str(lab))
from replay import frame,crc
from replay import DEFAULT_FIRMWARE,FIRMWARE_SHA256
parser=argparse.ArgumentParser(description='Offline original-firmware diagnostic payload length audit. Never accesses a network or real hardware.')
parser.add_argument('--firmware',type=Path,default=DEFAULT_FIRMWARE)
parser.add_argument('--output',type=Path,required=True)
args=parser.parse_args();fw=args.firmware;out=args.output
if hashlib.sha256(fw.read_bytes()).hexdigest()!=FIRMWARE_SHA256:raise SystemExit('Unsupported firmware hash')
out.mkdir(parents=True,exist_ok=True)
def packet(body):
 body=b'\x00\x01'+body;n=len(body)
 hdr=bytes([0xa5,0x23,n]) if n<=63 else bytes([0xa5,0x23,0x40|(n>>8),n&255])
 d=hdr+body;return d+bytes([crc(d)])
results=[]
for n,bad_crc in [(n,False) for n in [1,16,60,64,128,256,300,320,321,322,384,480,512]]+[(64,True)]:
 trace=out/(f'length-{n}'+('-bad-crc' if bad_crc else '')+'.jsonl');payload=b'\x58'+b'\xaa'*(n-1)
 encoded=bytearray(packet(b'\xf1'+payload))
 if bad_crc:encoded[-1]^=1
 args=[str(lab/'fitmeter-lab'),'--firmware',str(fw),'--scenario','session','--max-steps','300000','--rx-timeout','--rx',frame(0x23,b'\x02',True).hex(),'--rx',frame(0x23,b'\xf4\xff\x00\x00').hex(),'--rx',encoded.hex(),'--trace',str(trace)]
 try:
  r=subprocess.run(args,capture_output=True,text=True,timeout=10,check=True);events=[json.loads(l) for l in r.stdout.splitlines()];writes=[]
  for l in trace.open():
   e=json.loads(l)
   if e.get('event')=='write' and 0xc46a<=e.get('pc',0)<=0xf590:writes.append(e)
  # All writes in the memcpy implementation (identified by executing PC).
  copied=[e for e in writes if 0xf55a<=e['pc']<0xf593]
  row={'length':n,'bad_crc':bad_crc,'summary':events[-1],'copy_writes':len(copied),'copy_min':min((e['address']for e in copied),default=None),'copy_max':max((e['address']for e in copied),default=None),'receive_limits':[e['value']for e in events if e['event']=='modeled_ir_receive_wait_ms']}
 except Exception as e:row={'length':n,'error':str(e)}
 results.append(row);print(json.dumps({k:v for k,v in row.items() if k!='summary'}),flush=True)
assert all(r.get('copy_writes')==r['length'] for r in results if not r.get('bad_crc')), 'Valid length copy mismatch'
assert results[-1].get('copy_writes')==0, 'Bad CRC unexpectedly reached diagnostic copy'
(out/'length-audit.json').write_text(json.dumps(results,indent=2)+'\n')
