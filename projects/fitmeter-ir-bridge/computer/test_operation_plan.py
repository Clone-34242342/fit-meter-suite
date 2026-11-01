import ctypes as C,subprocess,tempfile,unittest,struct,sys
from unittest.mock import patch
from pathlib import Path
from operation_plan import prepare
from bridge_host import encode_request,decode_plan
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT.parent/'fitmeter-rl78-lab'))
class Tests(unittest.TestCase):
 def test_validated_buffer_has_no_factory_or_reset_commands(self):
  with tempfile.TemporaryDirectory() as td:
   td=Path(td);src=td/'check.c';src.write_text('#include "'+str(ROOT/'3ds/source/operation_plan.h')+'"\nint check(const unsigned char*p,unsigned n){return fm_operation_validate(p,n);}\n');so=td/'check.so'
   subprocess.run(['cc','-shared','-fPIC','-Wall','-Wextra','-Werror',str(src),'-o',str(so)],check=True);lib=C.CDLL(str(so));lib.check.argtypes=[C.c_void_p,C.c_uint]
   # This tests the plan encoder/validator, not extraction from a private game
   # or personal profile. Keep it runnable on a fresh public source checkout.
   banks=[{'command':0x82,'bank':i,'hex':'00'} for i in range(52)]
   banks += [{'command':0x83,'bank':i,'hex':bytes(400).hex()} for i in range(8)]
   banks += [{'command':0x84,'bank':0,'hex':bytes(102).hex()}]
   profile=banks+[{'command':cmd,'bank':0,'hex':bytes(n).hex()} for cmd,n in ((0x80,9),(0x81,6),(0x85,15))]
   for operation in ['pair','little-mac','sync']:
    with patch('game_assets.extract',return_value={'banks':banks}),patch('recorded_registration.load_profile',return_value={'writes':profile}):
     data=prepare(operation)
    self.assertEqual(lib.check(data,len(data)),1,operation)
    self.assertEqual(lib.check(data[:-1],len(data)-1),0)
    broken=bytearray(data);broken[8]=0xff;self.assertEqual(lib.check(bytes(broken),len(broken)),0)
    broken[8]=0xf0;self.assertEqual(lib.check(bytes(broken),len(broken)),0)
   self.assertEqual(encode_request({'op':'operation_run','timeout_ms':60000,'crc32':123}),(27,struct.pack('!II',60000,123)))
   self.assertFalse(decode_plan(struct.pack('!BBHII',11,0,0,10,0))['ok']);self.assertFalse(decode_plan(struct.pack('!BBHII',12,0,0,10,0))['ok'])
if __name__=='__main__':unittest.main()
