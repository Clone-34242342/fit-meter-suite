import ctypes as C,subprocess,tempfile,unittest,struct
from pathlib import Path
from operation_plan import prepare
from bridge_host import encode_request,decode_plan
ROOT=Path(__file__).resolve().parents[1]
class Tests(unittest.TestCase):
 def test_validated_buffer_has_no_factory_or_reset_commands(self):
  with tempfile.TemporaryDirectory() as td:
   td=Path(td);src=td/'check.c';src.write_text('#include "'+str(ROOT/'3ds/source/operation_plan.h')+'"\nint check(const unsigned char*p,unsigned n){return fm_operation_validate(p,n);}\n');so=td/'check.so'
   subprocess.run(['cc','-shared','-fPIC','-Wall','-Wextra','-Werror',str(src),'-o',str(so)],check=True);lib=C.CDLL(str(so));lib.check.argtypes=[C.c_void_p,C.c_uint]
   for operation in ['pair','little-mac','sync']:
    data=prepare(operation);self.assertEqual(lib.check(data,len(data)),1,operation)
    self.assertEqual(lib.check(data[:-1],len(data)-1),0)
    broken=bytearray(data);broken[8]=0xff;self.assertEqual(lib.check(bytes(broken),len(broken)),0)
    broken[8]=0xf0;self.assertEqual(lib.check(bytes(broken),len(broken)),0)
   self.assertEqual(encode_request({'op':'operation_run','timeout_ms':60000,'crc32':123}),(27,struct.pack('!II',60000,123)))
   self.assertFalse(decode_plan(struct.pack('!BBHII',11,0,0,10,0))['ok']);self.assertFalse(decode_plan(struct.pack('!BBHII',12,0,0,10,0))['ok'])
if __name__=='__main__':unittest.main()
