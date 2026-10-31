import ctypes as C,subprocess,tempfile,unittest,zlib
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
class Tests(unittest.TestCase):
 def test_verified_install_preserves_previous_and_rejects_bad_image(self):
  with tempfile.TemporaryDirectory() as td:
   td=Path(td);so=td/'install.so';subprocess.run(['cc','-shared','-fPIC','-Wall','-Wextra','-Werror',str(ROOT/'3ds/source/app_install.c'),'-o',str(so)],check=True)
   lib=C.CDLL(str(so));lib.app_install.argtypes=[C.c_char_p,C.c_char_p,C.c_uint32,C.c_uint32]
   source=td/'source';dest=td/'app.3dsx';old=b'3DSX'+b'o'*100;new=b'3DSX'+b'n'*10000;source.write_bytes(new);dest.write_bytes(old)
   self.assertEqual(lib.app_install(bytes(source),bytes(dest),len(new),0),-1);self.assertEqual(dest.read_bytes(),old)
   self.assertEqual(lib.app_install(bytes(source),bytes(dest),len(new),zlib.crc32(new)),0);self.assertEqual(dest.read_bytes(),new);self.assertEqual((td/'app.3dsx.previous').read_bytes(),old)
   source.write_bytes(b'invalid'*20);self.assertEqual(lib.app_install(bytes(source),bytes(dest),140,zlib.crc32(b'invalid'*20)),-1);self.assertEqual(dest.read_bytes(),new)
if __name__=='__main__':unittest.main()
