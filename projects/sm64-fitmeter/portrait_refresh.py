"""Ensure Mario's eight portrait banks at every game launch via native command 83.
Registration, Mii identity metadata and activity records are not replaced.
"""
import hashlib,json,os,shutil,subprocess,sys,tempfile
from datetime import datetime
from pathlib import Path
ROOT=Path(__file__).resolve().parent
BANK_RECORDS=(0,1,6,7,4,5,2,3)
def refresh(image):
 image=Path(image);before=image.read_bytes()
 # Sprite PNGs are the source of truth. A starter save can be replaced/imported
 # independently; comparing only to that save could bless an old Mii portrait.
 sys.path.insert(0,str(ROOT.parent/'fitmeter-rl78-lab'))
 from custom_data import portrait
 expected=bytearray(3200)
 for bank,record in enumerate(BANK_RECORDS):
  expected[record*400:(record+1)*400]=portrait(ROOT/f'assets/mario-portrait/frame-{bank}.png')
 if len(before)!=65536:raise ValueError('Expected 64 KiB virtual meter image')
 flag=0 if before[0xfc53]==0 else 255
 active=0 if flag==255 else 0x48dc
 target=0x48dc if flag==255 else 0
 if before[active:active+3200]==expected:return {'event':'mario_portrait_refresh','changed':False,'active_bank_offset':active}
 with tempfile.TemporaryDirectory(prefix='mario-portrait-refresh-') as td:
  folder=Path(td);frames=[]
  for bank,record in enumerate(BANK_RECORDS):
   path=folder/f'bank-{bank}.bin';path.write_bytes(expected[record*400:(record+1)*400]);frames.append(path.name)
  manifest=folder/'import.json';manifest.write_text(json.dumps({'format':'fitmeter-custom-v1','mii_frames':frames}))
  stage=folder/'updated.eeprom.bin';selected=folder/'selected.eeprom.bin'
  lab=ROOT.parent/'fitmeter-rl78-lab'
  p=subprocess.run([sys.executable,str(lab/'bridge_replay.py'),'--mode','import','--import-manifest',str(manifest),'--eeprom-in',str(image),'--eeprom-out',str(stage),'--output',str(folder/'native')],text=True,capture_output=True,timeout=30)
  if p.returncode:raise RuntimeError('Mario portrait refresh failed; save kept: '+(p.stderr or p.stdout)[-1200:])
  from replay import DEFAULT_FIRMWARE
  p=subprocess.run([str(lab/'fitmeter-lab'),'--firmware',str(DEFAULT_FIRMWARE),'--scenario','portrait-select','--subcommand',str(255 if flag==0 else 0),'--eeprom-in',str(stage),'--eeprom-out',str(selected)],capture_output=True,text=True,timeout=10)
  if p.returncode:raise RuntimeError('Mario portrait activation failed; original save kept')
  after=selected.read_bytes();allowed=set(range(target,target+3200))|{0xfc53}
  if len(after)!=65536 or after[target:target+3200]!=expected or after[0xfc53]!=(255 if flag==0 else 0) or any(a!=b for i,(a,b) in enumerate(zip(before,after)) if i not in allowed):raise RuntimeError('Portrait validation: target='+hex(target)+' matches='+str(after[target:target+3200]==expected)+' selector='+hex(after[0xfc53])+' extra='+str([hex(i) for i,(a,b) in enumerate(zip(before,after)) if a!=b and i not in allowed][:12]))
  backup=image.parent/'snapshots'/('before-mario-portrait-'+datetime.now().strftime('%Y%m%d-%H%M%S-%f')+'.eeprom.bin')
  backup.parent.mkdir(exist_ok=True);backup.write_bytes(before)
  part=image.with_suffix('.portrait.tmp');part.write_bytes(after);os.replace(part,image)
 return {'event':'mario_portrait_refresh','changed':True,'backup':str(backup),'native_command':'83 + native record D5 activation','banks':8,'active_bank_offset':target,'portrait_sha256':hashlib.sha256(expected).hexdigest()}
