"""Explicit in-game local control. No network calls unless a menu request arrives."""
import json,os
from pathlib import Path
from datetime import datetime

def parse_request(data):
 try:
  magic,ident,action=data.decode('ascii').split()
  if magic!='FMT1' or action not in ('send','receive') or not ident.isdecimal():return None
  number=int(ident)
  if not 0<number<=0xffffffff:return None
  return number,action
 except (ValueError,UnicodeError):return None

def perform(state,action,firmware,game_state,events,firmware_factory,refresh,transfer_fn=None):
 from handoff import transfer
 from bridge import GameState
 state=Path(state);image=state/'mario-meter.eeprom.bin'
 firmware.command('checkpoint');firmware.close()
 part=state/'activity.json.tmp';part.write_text(json.dumps(game_state.save(),indent=2)+'\n');os.replace(part,state/'activity.json')
 try:
  result=(transfer_fn or transfer)(state,action,_launcher_lock_held=True,_explicit_replace=True)
  # Native command 83 changes ONLY portraits; history/profile survive reception.
  if action=='receive':events.write(json.dumps(refresh(image))+'\n')
  result={'ok':True,**result}
 except Exception as error:result={'ok':False,'message':str(error)}
 new_firmware=firmware_factory(image,events)
 new_firmware.command('tick 500');new_firmware.command('input digital on')
 # EEPROM is authoritative after either direction. Never max() a received
 # counter against old PC steps, which would undo the explicitly chosen copy.
 restored=new_firmware.restored_state
 if restored is None:raise RuntimeError('Transferred save could not be restored; see firmware log')
 game_state=GameState({'day':datetime.now().date().isoformat(),'steps':restored['steps']})
 events.write(json.dumps({'event':'manual_3ds_transfer','action':action,**result})+'\n');events.flush()
 return new_firmware,game_state,result
