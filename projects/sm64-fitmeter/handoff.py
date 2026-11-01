"""Ownership-aware Mario EEPROM handoff. Never targets the normal PTM save.
Integrity/readback checks are NOT network authentication; see SECURITY.md.
"""
import json,hashlib,zlib,struct,fcntl,os,shutil
from pathlib import Path
from datetime import datetime
DEFAULT_API='http://127.0.0.1:33334'
def owner(state):
 try:return json.loads((Path(state)/'handoff.json').read_text())
 except (OSError,ValueError):return {'owner':'pc'}
def default_state():
 try:
  cfg=Path(os.environ.get('XDG_CONFIG_HOME',Path.home()/'.config'))/'fitmeter-suite/config.json'
  return Path(json.loads(cfg.read_text()).get('mario_state',str(Path.home()/'.local/share/sm64-fitmeter')))
 except (OSError,ValueError):return Path.home()/'.local/share/sm64-fitmeter'
def prepare_local_play(state):
 """Start from the local copy, offline. Explicit transfers choose their direction.
 Called with the launcher's lock held. Preserve the last shared baseline before
 local play diverges, without probing or modifying the remote console.
 """
 state=Path(state);marker=owner(state)
 if marker.get('owner')!='3ds':return {'changed':False,'message':'Using the local Mario meter save.'}
 stamp=datetime.now().strftime('%Y%m%d-%H%M%S-%f');backups=state/'backups';backups.mkdir(exist_ok=True)
 for name in ('mario-meter.eeprom.bin','activity.json','handoff.json'):
  source=state/name
  if source.exists():shutil.copy2(source,backups/(stamp+'-before-offline-play-'+name))
 image=state/'mario-meter.eeprom.bin'
 marker.update(owner='pc',remote_copy_pending=True,launch_policy='offline-local',
               remote_base_sha256=marker.get('pc_sha256'),
               pc_sha256=hashlib.sha256(image.read_bytes()).hexdigest() if image.exists() else None,
               time=datetime.now().isoformat())
 part=state/'handoff.tmp';part.write_text(json.dumps(marker,indent=2)+'\n');os.replace(part,state/'handoff.json')
 result={'owner':'pc','changed':True,'message':'Using the local Mario meter save offline. Use Retrieve Mario save from 3DS when you want its newer data.','remote_copy_pending':True}
 logs=state/'logs';logs.mkdir(exist_ok=True)
 with (logs/'handoff.jsonl').open('a') as f:f.write(json.dumps({**result,'time':datetime.now().isoformat()})+'\n')
 return result
def transfer(state,action,api=DEFAULT_API,rpc=None,*,_launcher_lock_held=False,_explicit_replace=False):
 if action not in ('send','receive','return-if-needed','system'):raise ValueError('Unknown handoff action')
 state=Path(state);state.mkdir(parents=True,exist_ok=True);marker=owner(state)
 if action=='return-if-needed' and marker.get('owner')!='3ds':return {'owner':'pc','changed':False,'message':'Mario meter is already on this PC.'}
 if rpc is None:
  import sys
  sys.path.insert(0,str(Path(__file__).resolve().parent.parent/'fitmeter-ir-bridge/computer'))
  from bridge_client import rpc
  if api==DEFAULT_API:
   from music_runtime import ensure_host
   ensure_host()
 def call(op,**kw):
  result=rpc(op,api=api,**kw)
  if not result.get('ok'):raise RuntimeError(op+': '+result.get('error','3DS command failed')+'; open Fit Meter Bridge on the 3DS and try again.')
  return result
 # Only the companion, after checkpointing/stopping its firmware, uses the
 # launcher's already-held lock. External tools still require the game closed.
 lock=None
 if not _launcher_lock_held:
  lock=(state/'launcher.lock').open('a')
  try:fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
  except BlockingIOError:lock.close();raise RuntimeError('Close Mario 64 before moving its meter save.')
 try:
  status=call('status').get('device',{});version=tuple(int(v) for v in status.get('app_version','0.0').split('.'))
  if version<(1,68):raise RuntimeError('Update the 3DS to the included Fit Meter Bridge 1.68 or newer first.')
  emu=call('emulator_status').get('device',{})
  if emu.get('ir_realtime'):raise RuntimeError('A Wii U infrared exchange is active. Let it finish before moving the save.')
  if status.get('music_mode'):raise RuntimeError('Stop 3DS music before moving its meter save.')
  image=state/'mario-meter.eeprom.bin';before=image.read_bytes() if image.exists() else None
  returning=action in ('receive','return-if-needed')
  if returning and not _explicit_replace and marker.get('owner')=='3ds' and before is not None and hashlib.sha256(before).hexdigest()!=marker.get('pc_sha256'):
   raise RuntimeError('Both PC and 3DS may contain changes. The PC save was kept; resolve the two copies before receiving.')
  if action=='send' and not _explicit_replace and marker.get('owner')=='3ds':
   return {'owner':'3ds','changed':False,'message':'Mario meter is already on the 3DS; its newer data was not overwritten.'}
  if action=='send' and (before is None or len(before)!=65536):raise RuntimeError('Play Mario once to create its meter save before sending it.')
  call('emulator_mode',enabled=False) # Stop/checkpoint before reading SD data.
  if action=='system':
   call('emulator_source',source='system',steps=0);return {'owner':marker.get('owner','pc'),'changed':False,'message':'Normal 3DS Activity Log source selected.'}
  try:metadata=json.loads((state/'activity.json').read_text())
  except (OSError,ValueError):metadata={}
  today=datetime.now().date().isoformat();steps=int(metadata.get('steps',0)) if metadata.get('day')==today else 0
  sample=metadata.get('last_telemetry') or {}
  call('emulator_source',source='game',steps=steps,pressure_pa=sample.get('pressure_pa',101325),temperature_tenths_c=sample.get('temperature_tenths_c',150))
  remote_status=call('emulator_status').get('device',{})
  def download():
   info=bytes.fromhex(call('emulator_save_info')['hex']);size,crc=struct.unpack('!II',info)
   if size!=65536:raise RuntimeError('3DS returned an unexpected meter save size.')
   data=b''.join(bytes.fromhex(call('emulator_save_read',offset=o)['hex']) for o in range(0,size,4096))
   if len(data)!=size or zlib.crc32(data)!=crc:raise RuntimeError('3DS save readback failed its integrity check; PC save was not changed.')
   return data
  stamp=datetime.now().strftime('%Y%m%d-%H%M%S-%f');backups=state/'backups';backups.mkdir(exist_ok=True)
  if action=='send':
   if remote_status.get('game_save_state')=='missing':
    remote=None # Explicit 1.69 metadata confirms that there is no file to back up.
   else:
    remote=download() # Read failures stop here; never infer "missing" from an I/O error.
   if remote is not None:(backups/(stamp+'-3ds-before-send.eeprom.bin')).write_bytes(remote)
   call('game_save_begin',size=len(before),crc32=zlib.crc32(before))
   for offset in range(0,len(before),4096):call('firmware_chunk',hex=before[offset:offset+4096].hex())
   call('firmware_commit')
   if download()!=before:raise RuntimeError('Uploaded Mario save differs on readback; the handoff was not committed.')
   marker={'owner':'3ds','pc_sha256':hashlib.sha256(before).hexdigest(),'api':api,'time':datetime.now().isoformat()}
   # Commit ownership before starting, so a disconnect cannot silently revert to an old PC copy.
   part=state/'handoff.tmp';part.write_text(json.dumps(marker,indent=2)+'\n');os.replace(part,state/'handoff.json')
   try:
    call('emulator_mode',enabled=True)
    message='Mario save stored on the 3DS. Mario always launches offline; use Retrieve Mario save from 3DS to bring its changes back.'
   except RuntimeError as error:
    message='Mario save was stored and verified on the 3DS, but emulation could not start. Put the 64 KiB firmware at /3ds/fitmeterbridge/Fit Meter (World).bin, then press X on the 3DS. '+str(error)
  elif returning:
   remote=download()
   if before is not None:(backups/(stamp+'-pc-before-receive.eeprom.bin')).write_bytes(before)
   # Returning a live Mario session also returns its RAM counter when 1.69 can
   # identify the source and date. Unknown/old firmware metadata never seeds PTM.
   if remote_status.get('native_counter_valid') and remote_status.get('game_profile'):
    count=remote_status.get('native_steps');day=remote_status.get('counter_day')
    if type(count)==int and 0<=count<=99999999 and day==today:
     metadata.update(day=day,steps=count,source='Returned Mario meter session on 3DS')
   if (state/'activity.json').exists():shutil_path=backups/(stamp+'-pc-before-receive.activity.json');shutil_path.write_bytes((state/'activity.json').read_bytes())
   part=image.with_suffix('.part');part.write_bytes(remote);os.replace(part,image)
   part=state/'activity.json.part';part.write_text(json.dumps(metadata,indent=2)+'\n');os.replace(part,state/'activity.json')
   marker={'owner':'pc','pc_sha256':hashlib.sha256(remote).hexdigest(),'api':api,'time':datetime.now().isoformat()}
   part=state/'handoff.tmp';part.write_text(json.dumps(marker,indent=2)+'\n');os.replace(part,state/'handoff.json')
   call('emulator_source',source='system',steps=0)
   message='Updated Mario meter returned to PC; registration/history changes are preserved.'
  else:raise ValueError('Unknown handoff action')
  logs=state/'logs';logs.mkdir(exist_ok=True)
  result={'owner':marker['owner'],'changed':True,'message':message,'time':datetime.now().isoformat(),'normal_ptm_save_replaced':False}
  with (logs/'handoff.jsonl').open('a') as f:f.write(json.dumps(result)+'\n')
  return result
 finally:
  if lock is not None:fcntl.flock(lock,fcntl.LOCK_UN);lock.close()
