#!/usr/bin/env python3
"""Explicit save handoff to bridge >=1.68; never overwrites the normal PTM save."""
from pathlib import Path
from datetime import datetime
import argparse,json,struct,sys,zlib,os,fcntl
ROOT=Path(__file__).resolve().parent;sys.path.insert(0,str(ROOT.parent/'fitmeter-ir-bridge/computer'))
from bridge_client import rpc

def checked(op,api,**kw):
 r=rpc(op,api=api,**kw)
 if not r.get('ok'):raise RuntimeError(f'{op}: '+r.get('error','failed'))
 return r

def main():
 p=argparse.ArgumentParser();p.add_argument('action',choices=['send','receive','system']);p.add_argument('--api',default='http://127.0.0.1:33334');p.add_argument('--state-dir',type=Path,default=Path.home()/'.local/share/sm64-fitmeter');a=p.parse_args();a.state_dir.mkdir(parents=True,exist_ok=True)
 lock=(a.state_dir/'launcher.lock').open('w')
 try:fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
 except BlockingIOError:raise SystemExit('Close the Mario game before transferring its save.')
 status=checked('status',a.api)['device'];version=tuple(int(x) for x in status.get('app_version','0.0').split('.'))
 if version<(1,68):raise SystemExit('Install the included Fit Meter bridge 1.68 first.')
 checked('emulator_mode',a.api,enabled=False)
 if a.action=='system':checked('emulator_source',a.api,source='system',steps=0);print('Normal 3DS Activity Log profile selected.');return
 image=a.state_dir/'mario-meter.eeprom.bin';state=a.state_dir/'activity.json';stamp=datetime.now().strftime('%Y%m%d-%H%M%S');backup=a.state_dir/'backups';backup.mkdir(exist_ok=True)
 metadata=json.loads(state.read_text()) if state.exists() else {};steps=int(metadata.get('steps',0)) if metadata.get('day')==datetime.now().date().isoformat() else 0
 checked('emulator_source',a.api,source='game',steps=steps,pressure_pa=(metadata.get('last_telemetry') or {}).get('pressure_pa',101325),temperature_tenths_c=(metadata.get('last_telemetry') or {}).get('temperature_tenths_c',150))
 def download():
  info=bytes.fromhex(checked('emulator_save_info',a.api)['hex']);size,crc=struct.unpack('!II',info)
  if size!=65536:raise ValueError('Unexpected EEPROM size')
  data=b''.join(bytes.fromhex(checked('emulator_save_read',a.api,offset=o)['hex']) for o in range(0,size,4096))
  if len(data)!=size or zlib.crc32(data)!=crc:raise ValueError('Remote save readback CRC mismatch')
  return data
 if a.action=='send':
  data=image.read_bytes()
  if len(data)!=65536:raise ValueError('Expected 64 KiB Mario save')
  try:old=download()
  except RuntimeError as e:
   if 'emulator_save_info:' not in str(e):raise
  else:(backup/(stamp+'-3ds-before-send.eeprom.bin')).write_bytes(old)
  checked('game_save_begin',a.api,size=len(data),crc32=zlib.crc32(data))
  for offset in range(0,len(data),4096):checked('firmware_chunk',a.api,hex=data[offset:offset+4096].hex())
  checked('firmware_commit',a.api)
  if download()!=data:raise ValueError('Uploaded Mario save does not match readback')
  checked('emulator_mode',a.api,enabled=True)
  print('Mario save verified on the 3DS. Hold B to wake/connect to Wii Fit U; no automatic IR test was started.')
 else:
  data=download()
  if image.exists():(backup/(stamp+'-pc-before-receive.eeprom.bin')).write_bytes(image.read_bytes())
  part=image.with_suffix('.part');part.write_bytes(data);os.replace(part,image)
  print('Downloaded the 3DS Mario profile, including Wii U registration/settings changes. Normal PTM save untouched.')
if __name__=='__main__':main()
