"""Use FAT rename semantics; ordinary POSIX rename hides the repeated-send bug."""
import ctypes as C,subprocess,tempfile,unittest,zlib
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
class Tests(unittest.TestCase):
 def setUp(self):
  self.t=tempfile.TemporaryDirectory();self.p=Path(self.t.name);lib=self.p/'asset.so'
  subprocess.run(['cc','-shared','-fPIC','-Wall','-Wextra','-Werror',str(ROOT/'3ds/source/asset_install.c'),str(ROOT/'tests/fat_rename.c'),'-Wl,--wrap=rename','-o',str(lib)],check=True,capture_output=True)
  self.lib=C.CDLL(str(lib));self.lib.fm_asset_install.argtypes=[C.c_char_p,C.c_char_p,C.c_uint32];getattr(self.lib,"__wrap_rename").argtypes=[C.c_char_p,C.c_char_p]
  self.part=self.p/'asset.part';self.dest=self.p/'mario-meter.eeprom.bin';self.old=b'O'*65536;self.new=b'N'*65536
 def tearDown(self):self.t.cleanup()
 def install(self,crc=None):return self.lib.fm_asset_install(bytes(self.part),bytes(self.dest),zlib.crc32(self.new) if crc is None else crc)
 def test_first_and_repeated_install_keep_previous(self):
  self.part.write_bytes(self.new);self.assertEqual(self.install(),0);self.assertEqual(self.dest.read_bytes(),self.new)
  for value in (b'A',b'B',b'C'):
   previous=self.dest.read_bytes();self.new=value*65536;self.part.write_bytes(self.new);self.assertEqual(self.install(),0)
   self.assertEqual(self.dest.read_bytes(),self.new);self.assertEqual(Path(str(self.dest)+'.previous').read_bytes(),previous)
 def test_old_single_rename_fails_on_existing_file(self):
  self.dest.write_bytes(self.old);self.part.write_bytes(self.new)
  self.assertEqual(getattr(self.lib,"__wrap_rename")(bytes(self.part),bytes(self.dest)),-1);self.assertEqual(self.dest.read_bytes(),self.old)
 def test_bad_crc_or_size_keeps_existing(self):
  self.dest.write_bytes(self.old);self.part.write_bytes(self.new);self.assertEqual(self.install(0),-2401)
  self.part.write_bytes(b'short');self.assertEqual(self.install(),-2401);self.assertEqual(self.dest.read_bytes(),self.old)
 def test_backup_failure_keeps_existing_and_staged(self):
  self.dest.write_bytes(self.old);self.part.write_bytes(self.new);self.lib.fat_fail_rename(1)
  self.assertEqual(self.install(),-2402);self.assertEqual(self.dest.read_bytes(),self.old);self.assertEqual(self.part.read_bytes(),self.new)
 def test_install_failure_restores_previous(self):
  self.dest.write_bytes(self.old);self.part.write_bytes(self.new);self.lib.fat_fail_rename(2)
  self.assertEqual(self.install(),-2403);self.assertEqual(self.dest.read_bytes(),self.old);self.assertEqual(self.part.read_bytes(),self.new)
if __name__=='__main__':unittest.main()
