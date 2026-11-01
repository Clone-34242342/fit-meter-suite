import fcntl,json,sys,tempfile,unittest,struct,zlib
from datetime import datetime
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from handoff import transfer,owner,prepare_local_play
class Device:
 def __init__(self,game=None):
  self.game=game;self.system=b'S'*65536;self.source='system';self.active=False;self.ir=False;self.music=False;self.calls=[];self.fail=None;self.corrupt=False;self.steps=0
 def __call__(self,op,**kw):
  self.calls.append((op,kw));r={'ok':True}
  if op==self.fail:return {'ok':False,'error':'Injected read failure'}
  if op=='status':r['device']={'app_version':'1.69','music_mode':self.music}
  elif op=='emulator_status':r['device']={'ir_realtime':self.ir,'active':self.active,'game_save_state':'missing' if self.game is None else 'ready','game_profile':self.source=='game','native_counter_valid':self.source=='game','native_steps':self.steps,'counter_day':datetime.now().date().isoformat()}
  elif op=='emulator_mode':self.active=kw['enabled']
  elif op=='emulator_source':
   assert not self.active;self.source=kw['source']
   # Selecting a profile does not mutate the stopped native RAM counter.
  elif op=='emulator_save_info':
   assert not self.active and self.source=='game';assert self.game is not None
   r['hex']=struct.pack('!II',len(self.game),zlib.crc32(self.game)).hex()
  elif op=='emulator_save_read':
   assert not self.active and self.source=='game'
   b=self.game[kw['offset']:kw['offset']+4096]
   if self.corrupt and kw['offset']==4096:b=bytes([b[0]^1])+b[1:]
   r['hex']=b.hex()
  elif op=='game_save_begin':
   assert self.source=='game';self.buffer=bytearray();self.size=kw['size'];self.crc=kw['crc32']
  elif op=='firmware_chunk':self.buffer.extend(bytes.fromhex(kw['hex']))
  elif op=='firmware_commit':
   assert len(self.buffer)==self.size and zlib.crc32(self.buffer)==self.crc;self.game=bytes(self.buffer)
  else:raise AssertionError(op)
  return r
class HandoffTests(unittest.TestCase):
 def setUp(self):
  self.t=tempfile.TemporaryDirectory();self.state=Path(self.t.name);self.image=self.state/'mario-meter.eeprom.bin';self.image.write_bytes(b'M'*65536)
  (self.state/'activity.json').write_text(json.dumps({'day':datetime.now().date().isoformat(),'steps':123}))
 def tearDown(self):self.t.cleanup()
 def test_first_send_and_return_preserve_remote_changes_and_counter(self):
  d=Device();transfer(self.state,'send',rpc=d);self.assertEqual(d.game,self.image.read_bytes());self.assertEqual(owner(self.state)['owner'],'3ds')
  d.game=b'W'+d.game[1:];d.steps=777
  self.assertFalse(transfer(self.state,'send',rpc=d)['changed']);self.assertEqual(d.game[0],ord('W'))
  transfer(self.state,'receive',rpc=d);self.assertEqual(self.image.read_bytes(),d.game);self.assertEqual(owner(self.state)['owner'],'pc');self.assertEqual(d.source,'system');self.assertEqual(d.system,b'S'*65536)
  self.assertEqual(json.loads((self.state/'activity.json').read_text())['steps'],777)
  self.assertTrue(list((self.state/'backups').glob('*pc-before-receive.eeprom.bin')))
 def test_existing_remote_save_is_backed_up_before_send(self):
  d=Device(b'R'*65536);transfer(self.state,'send',rpc=d)
  self.assertEqual(next((self.state/'backups').glob('*3ds-before-send.eeprom.bin')).read_bytes(),b'R'*65536)
 def test_read_failure_is_never_treated_as_missing(self):
  for fail in ('emulator_save_info','emulator_save_read'):
   d=Device(b'R'*65536);d.fail=fail
   with self.assertRaisesRegex(RuntimeError,'Injected read failure'):transfer(self.state,'send',rpc=d)
   self.assertFalse(any(op=='game_save_begin' for op,kw in d.calls));self.assertEqual(d.game,b'R'*65536)
 def test_crc_corruption_does_not_replace_pc(self):
  d=Device(b'R'*65536);d.corrupt=True
  with self.assertRaisesRegex(RuntimeError,'integrity'):transfer(self.state,'receive',rpc=d)
  self.assertEqual(self.image.read_bytes(),b'M'*65536)
 def test_conflicting_pc_changes_are_not_overwritten(self):
  d=Device();transfer(self.state,'send',rpc=d);self.image.write_bytes(b'P'*65536)
  with self.assertRaisesRegex(RuntimeError,'Both PC and 3DS'):transfer(self.state,'receive',rpc=d)
  self.assertEqual(self.image.read_bytes(),b'P'*65536)
 def test_live_game_and_ir_are_rejected(self):
  d=Device();lock=(self.state/'launcher.lock').open('a');fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
  try:
   with self.assertRaisesRegex(RuntimeError,'Close Mario'):transfer(self.state,'send',rpc=d)
   self.assertEqual(d.calls,[])
  finally:lock.close()
  d.ir=True
  with self.assertRaisesRegex(RuntimeError,'infrared exchange'):transfer(self.state,'send',rpc=d)
  self.assertFalse(any(op=='emulator_mode' for op,kw in d.calls))
 def test_pc_owned_launch_does_not_need_network(self):
  def no_network(*a,**k):raise AssertionError('Should not contact 3DS')
  self.assertFalse(transfer(self.state,'return-if-needed',rpc=no_network)['changed'])
 def test_offline_launch_never_contacts_3ds_and_preserves_both_copies(self):
  d=Device();transfer(self.state,'send',rpc=d);d.game=b'W'+d.game[1:];before_calls=len(d.calls)
  baseline=self.image.read_bytes();result=prepare_local_play(self.state)
  self.assertTrue(result['changed']);self.assertEqual(len(d.calls),before_calls)
  self.assertEqual(self.image.read_bytes(),baseline);self.assertEqual(d.game[0],ord('W'))
  self.assertEqual(owner(self.state)['owner'],'pc');self.assertTrue(owner(self.state)['remote_copy_pending'])
  self.assertEqual(next((self.state/'backups').glob('*before-offline-play-mario-meter.eeprom.bin')).read_bytes(),baseline)
  self.assertFalse(prepare_local_play(self.state)['changed'])
 def test_manual_receive_after_offline_play_backs_up_local_changes(self):
  d=Device();transfer(self.state,'send',rpc=d);prepare_local_play(self.state)
  self.image.write_bytes(b'P'*65536);d.game=b'W'*65536
  transfer(self.state,'receive',rpc=d)
  self.assertEqual(self.image.read_bytes(),d.game)
  self.assertEqual(next((self.state/'backups').glob('*pc-before-receive.eeprom.bin')).read_bytes(),b'P'*65536)
 def test_manual_send_after_offline_play_backs_up_remote_changes(self):
  d=Device();transfer(self.state,'send',rpc=d);prepare_local_play(self.state)
  self.image.write_bytes(b'P'*65536);d.game=b'W'*65536
  transfer(self.state,'send',rpc=d)
  self.assertEqual(d.game,b'P'*65536)
  self.assertEqual(next((self.state/'backups').glob('*3ds-before-send.eeprom.bin')).read_bytes(),b'W'*65536)
 def test_automatic_return_gets_same_save_as_explicit_receive(self):
  d=Device();transfer(self.state,'send',rpc=d);d.game=b'A'+d.game[1:]
  transfer(self.state,'return-if-needed',rpc=d);self.assertEqual(self.image.read_bytes(),d.game)
 def test_explicit_in_game_copy_uses_checkpointed_state_and_keeps_backup(self):
  from menu_transfer import perform,parse_request
  from bridge import GameState
  import io
  class Firmware:
   restored_state={'steps':42}
   def __init__(self,*args):self.commands=[];self.closed=False
   def command(self,line):self.commands.append(line)
   def close(self):self.closed=True
  d=Device(b'R'*65536);transfer(self.state,'send',rpc=d)
  self.image.write_bytes(b'P'*65536);d.game=b'W'*65536;d.steps=42
  original=Firmware();calls=[]
  def move(*args,**kw):calls.append(kw);return transfer(*args,**kw,rpc=d)
  log=io.StringIO();portrait_calls=[]
  f,g,r=perform(self.state,'receive',original,GameState({'steps':9999}),log,Firmware,lambda path:portrait_calls.append(path) or {'event':'portrait-test'},move)
  self.assertTrue(r['ok']);self.assertTrue(original.closed);self.assertEqual(original.commands,['checkpoint'])
  self.assertEqual(g.steps,42);self.assertEqual(self.image.read_bytes(),b'W'*65536)
  self.assertEqual(len(portrait_calls),1);self.assertTrue(calls[0]['_launcher_lock_held']);self.assertTrue(calls[0]['_explicit_replace'])
  self.assertIsNone(parse_request(b'FMT1 0 receive'));self.assertIsNone(parse_request(b'FMT1 3 wipe'))
  self.assertEqual(parse_request(b'FMT1 4 send'),(4,'send'))
 def test_failed_menu_transfer_restarts_local_firmware_without_replacing_save(self):
  from menu_transfer import perform
  from bridge import GameState
  import io
  class Firmware:
   restored_state={'steps':123}
   def __init__(self,*a):pass
   def command(self,line):pass
   def close(self):pass
  def fail(*a,**kw):raise RuntimeError('3DS disconnected')
  old=self.image.read_bytes();f,g,r=perform(self.state,'send',Firmware(),GameState({'steps':123}),io.StringIO(),Firmware,lambda p:None,fail)
  self.assertFalse(r['ok']);self.assertIn('disconnected',r['message']);self.assertEqual(self.image.read_bytes(),old);self.assertEqual(g.steps,123)
if __name__=='__main__':unittest.main()
