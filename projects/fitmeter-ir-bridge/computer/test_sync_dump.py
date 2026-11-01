"""Production C read-only collector/archive and original-ROM import round trips."""
import ctypes as C,json,os,shutil,struct,subprocess,sys,tempfile,unittest,zlib
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];LAB=ROOT.parent/'fitmeter-rl78-lab';SRC=ROOT/'3ds/source';sys.path.insert(0,str(LAB))
import sync_capture as capture
from replay import DEFAULT_FIRMWARE
from bridge_replay import Frame,Session,TX,RX
class Record(C.Structure):
 _fields_=[('command',C.c_uint8),('argument',C.c_uint16),('size',C.c_uint32),('offset',C.c_uint32),('result',C.c_int)]
class Dump(C.Structure):
 _fields_=[('records',Record*7),('data',C.c_uint8*30495),('complete',C.c_int),('close_result',C.c_int)]
class ArchiveTests(unittest.TestCase):
 @classmethod
 def setUpClass(cls):
  cls.tmp=tempfile.TemporaryDirectory();p=Path(cls.tmp.name);cls.libpath=p/'sync.so'
  subprocess.run(['cc','-O2','-shared','-fPIC',str(SRC/'protocol.c'),str(SRC/'sync_dump.c'),'-o',str(cls.libpath)],check=True,capture_output=True)
  cls.lib=C.CDLL(str(cls.libpath));cls.lib.fm_sync_init.argtypes=[C.POINTER(Dump)];cls.lib.fm_sync_collect.argtypes=[C.POINTER(Session),C.POINTER(Dump),C.c_void_p]
  cls.lib.fm_sync_archive.argtypes=[C.c_char_p,C.c_uint64,C.POINTER(Dump),C.c_void_p,C.c_uint32,C.c_uint32,C.POINTER(C.c_uint)]
  cls.lib.fm_sync_list.argtypes=[C.c_char_p,C.c_uint,C.c_void_p,C.c_size_t];cls.lib.fm_sync_read_file.argtypes=[C.c_char_p,C.c_uint,C.c_uint,C.c_void_p,C.c_size_t]
 @classmethod
 def tearDownClass(cls):cls.tmp.cleanup()
 def make_dump(self):
  d=Dump();self.lib.fm_sync_init(C.byref(d))
  for r,n in zip(d.records,capture.LENGTHS):
   r.size=n;r.result=0
   for i in range(n):d.data[r.offset+i]=(r.command+i)%251
  d.complete=1;d.close_result=0;return d
 def test_timestamped_archive_preserves_bytes_and_never_overwrites(self):
  with tempfile.TemporaryDirectory() as td:
   d=self.make_dump();ids=[]
   for _ in range(2):
    ident=C.c_uint();self.assertEqual(self.lib.fm_sync_archive(os.fsencode(td),4002400000000,C.byref(d),None,0,0,C.byref(ident)),0);ids.append(ident.value)
   self.assertEqual(ids,[1,2]);files=sorted(Path(td).glob('*.fmd'));self.assertEqual(len(files),2)
   a=capture.parse(files[0].read_bytes());self.assertTrue(a['complete']);self.assertEqual(len(bytes.fromhex(a['records'][2]['hex'])),10080)
   out=C.create_string_buffer(8192);n=self.lib.fm_sync_list(os.fsencode(td),0,out,len(out));catalog=json.loads(out.raw[:n]);self.assertEqual([d['id'] for d in catalog['dumps']],[1,2])
   n=self.lib.fm_sync_read_file(os.fsencode(td),1,0,out,4096);self.assertEqual(out.raw[:n],files[0].read_bytes()[:4096])
   broken=bytearray(files[0].read_bytes());broken[-1]^=1
   with self.assertRaisesRegex(ValueError,'CRC'):capture.parse(broken)
   self.assertEqual(self.lib.fm_sync_read_file(os.fsencode(td),1000000,0,out,4096),-1)
 def test_failed_exchange_is_archived_but_cannot_be_imported(self):
  session=Session();session.cid=18;sent=[]
  @TX
  def tx(io,data,size):sent.append(bytes(data[:size]));return -1
  @RX
  def rx(io,frame,timeout):return -1
  session.tx=tx;session.rx=rx;d=Dump()
  self.assertEqual(self.lib.fm_sync_collect(C.byref(session),C.byref(d),None),-1);self.assertFalse(d.complete)
  self.assertEqual(d.records[0].size,0);self.assertEqual(d.records[1].result,-999)
  with tempfile.TemporaryDirectory() as td:
   ident=C.c_uint();self.assertEqual(self.lib.fm_sync_archive(os.fsencode(td),4002400000000,C.byref(d),None,0,0,C.byref(ident)),0)
   parsed=capture.parse(next(Path(td).glob('*.fmd')).read_bytes());self.assertFalse(parsed['complete'])
   with self.assertRaisesRegex(ValueError,'partial'):capture.build_image(parsed,b'\xff'*65536)
 def test_identity_trailer_does_not_overwrite_registration_flag(self):
  template=bytearray(b'\xff'*65536)
  template[0x7efc]=0xff;template[0x7efd]=0x55
  # Only the identity field changes; reuse valid native anchors for each ring.
  records=[]
  for cmd,n in enumerate(capture.LENGTHS):
   if cmd==0:data=bytes.fromhex('112233445566778800')
   elif cmd==1:data=bytes([0,26,10,31,16,10])
   else:
    width=1 if cmd<5 else 2
    native=bytearray(b'\xff'*n)
    anchor=[253 if width==1 else 65533,26,10,31,16,10,0]
    for j,v in enumerate(anchor):native[j*width:(j+1)*width]=v.to_bytes(width,'little')
    data=bytes(native[::-1])
   records.append({'cmd':cmd,'hex':data.hex()})
  image=capture.build_image({'complete':True,'records':records},bytes(template))
  self.assertEqual(image[0x7ef4:0x7efc],bytes.fromhex('1122334455667788'))
  self.assertEqual(image[0x7efc],0xff)
  self.assertEqual(image[0x7efd],0)
 def test_manifest_rejects_forged_success_and_truncation(self):
  with self.assertRaises(ValueError):capture.parse(b'FMD1')
  body=struct.pack('!BBHIi',0,0,0,0,0)*7
  file=struct.pack('!4sIQIIII',b'FMD1',0,0,7,0,0,zlib.crc32(body))+body
  with self.assertRaises(ValueError):capture.parse(file)

@unittest.skipUnless(DEFAULT_FIRMWARE.exists(),'Original firmware required')
class NativeSyncRoundTrip(unittest.TestCase):
 def test_production_collector_and_import_restore_native_records(self):
  from unittest.mock import patch
  from datetime import datetime
  sys.path.insert(0,str(LAB.parent/'sm64-fitmeter'))
  from bridge import Firmware
  with tempfile.TemporaryDirectory() as td:
   p=Path(td);source=p/'source.bin'
   subprocess.run([sys.executable,str(LAB/'bridge_replay.py'),'--mode','pairing','--eeprom-in',str(LAB.parent/'sm64-fitmeter/assets/initial-meter.eeprom.bin'),'--eeprom-out',str(source),'--output',str(p/'pair')],check=True,capture_output=True,timeout=20)
   with (p/'events').open('w') as events:
    f=Firmware(source,events)
    try:
     f.configure(False,True)
     for steps,met,pressure in [(123,350,101325),(321,800,100100),(456,100,101325)]:
      f.command(f'game {steps} {met} 1 {pressure} 220')
      for _ in range(7):f.command('tick 10000')
     f.command('checkpoint')
    finally:f.close()
   before=source.read_bytes();out=p/'collect'
   subprocess.run([sys.executable,str(LAB/'bridge_replay.py'),'--mode','sync-dump','--eeprom-in',str(source),'--output',str(out)],check=True,capture_output=True,timeout=30)
   report=json.loads((out/'report.json').read_text());self.assertTrue(report['passed']);self.assertEqual(report['firmware_summary']['eeprom_writes'],0)
   self.assertEqual([r['cmd'] for r in report['operations']],list(range(7)))
   dump=capture.parse(capture.pack_report(report));image=p/'target.bin';image.write_bytes(capture.build_image(dump,before));self.assertTrue(capture.verify_image(dump,image,p/'verify')['passed'])
   # Import keeps non-exportable profile/resources/portraits; only the known
   # identity + five history regions are changed. No raw-EEPROM clone claim.
   changed=set(range(0x7ef4,0x7efc))|{0x7efd}
   for cmd,start in capture.REGIONS.items():changed.update(range(start,start+capture.LENGTHS[cmd]))
   after=image.read_bytes();self.assertTrue(all(a==b for i,(a,b) in enumerate(zip(before,after)) if i not in changed))
   fmd=p/'snapshot.fmd';fmd.write_bytes(capture.pack_report(report));image.with_suffix('.profile.json').write_text('{"steps":9999}')
   result=capture.import_pc(fmd,image);self.assertTrue(result['passed']);self.assertNotIn('steps',json.loads(image.with_suffix('.profile.json').read_text()));self.assertTrue(Path(result['backup']).exists())
   # A fresh process derives today's total from this EEPROM, not an old seed.
   with (p/'cold-events').open('w') as events:
    f=Firmware(image,events)
    try:
     f.command('tick 200');self.assertEqual(f.restored_state['steps'],456)
    finally:f.close()
   # Exercise the actual remote-import controller against SD/RPC semantics.
   class Remote:
    def __init__(self):self.game=before;self.system=b'S'*65536;self.active=True;self.source='system';self.calls=[];self.fail=None;self.installed=False;self.corrupt=False
    def __call__(self,op,**kw):
     self.calls.append(op)
     if op==self.fail:raise RuntimeError('Injected RPC failure')
     if op=='status':return {'device':{'app_version':'1.74','music_mode':False,'uart_active':False}}
     if op=='emulator_status':return {'device':{'game_profile':self.source=='game','active':self.active,'game_save_state':'ready','ir_realtime':False}}
     if op=='emulator_mode':self.active=kw['enabled'];return {'ok':True}
     if op=='emulator_source':self.source=kw['source'];return {'ok':True}
     if op=='emulator_save_info':return {'hex':struct.pack('!II',len(self.game),zlib.crc32(self.game)).hex()}
     if op=='emulator_save_read':
      data=self.game[kw['offset']:kw['offset']+4096]
      if self.corrupt and self.installed and kw['offset']==0:data=bytes([data[0]^1])+data[1:]
      return {'hex':data.hex()}
     if op=='game_save_begin':self.buffer=bytearray();self.expected=kw['crc32'];return {'ok':True}
     if op=='firmware_chunk':self.buffer+=bytes.fromhex(kw['hex']);return {'ok':True}
     if op=='firmware_commit':
      assert len(self.buffer)==65536 and zlib.crc32(self.buffer)==self.expected
      self.game=bytes(self.buffer);self.installed=True;return {'ok':True}
     raise AssertionError(op)
   local=p/'local-mario';local.mkdir()
   remote=Remote()
   with patch.object(capture,'client',return_value=remote),patch('handoff.default_state',return_value=local):
    imported=capture.import_3ds(fmd,p/'remote-import','fake-api')
   self.assertTrue(imported['import_verified']);self.assertTrue(remote.active);self.assertEqual(remote.source,'game');self.assertEqual(remote.system,b'S'*65536)
   self.assertTrue((p/'remote-import/3ds-before-sync-import.eeprom.bin').exists())
   remote=Remote();remote.fail='emulator_save_read'
   with patch.object(capture,'client',return_value=remote),self.assertRaises(RuntimeError):capture.import_3ds(fmd,p/'failed-import','fake-api')
   self.assertEqual(remote.game,before);self.assertEqual(remote.source,'system');self.assertTrue(remote.active);self.assertNotIn('game_save_begin',remote.calls)
   remote=Remote();remote.corrupt=True
   with patch.object(capture,'client',return_value=remote),self.assertRaises(ValueError):capture.import_3ds(fmd,p/'corrupt-readback','fake-api')
   self.assertTrue(remote.installed);self.assertFalse(remote.active,'Never resume an import whose readback could not be verified')
   self.assertEqual(source.read_bytes(),before)
if __name__=='__main__':unittest.main()
