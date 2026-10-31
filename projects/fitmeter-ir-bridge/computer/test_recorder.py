import ctypes as C,json,struct,subprocess,tempfile,unittest
from pathlib import Path
from collect_recordings import decode
from bridge_host import encode_request
ROOT=Path(__file__).resolve().parents[1]
class Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.build=tempfile.TemporaryDirectory();so=Path(cls.build.name)/'recorder.so'
        subprocess.run(['cc','-shared','-fPIC','-Wall','-Wextra','-Werror',str(ROOT/'3ds/source/recorder.c'),'-o',str(so)],check=True)
        cls.lib=C.CDLL(str(so));cls.lib.recorder_begin.argtypes=[C.c_char_p,C.c_uint64,C.c_uint];cls.lib.recorder_append.argtypes=[C.c_uint64,C.c_void_p,C.c_size_t];cls.lib.recorder_end.argtypes=[C.c_uint64,C.c_uint];cls.lib.recorder_list.argtypes=[C.c_char_p,C.c_uint,C.c_void_p,C.c_size_t];cls.lib.recorder_read.argtypes=[C.c_char_p,C.c_uint,C.c_uint,C.c_void_p,C.c_size_t]
    @classmethod
    def tearDownClass(cls):cls.build.cleanup()
    def test_sessions_save_survive_relaunch_and_chunk_download(self):
        with tempfile.TemporaryDirectory() as td:
            directory=td.encode();lib=self.lib
            self.assertEqual(lib.recorder_begin(directory,1234,3),0)
            raw=bytes.fromhex('a50084010304f7ad');self.assertEqual(lib.recorder_append(55,raw,len(raw)),0)
            b=C.create_string_buffer(4096);self.assertEqual(lib.recorder_read(directory,1,0,b,4096),-1)
            self.assertEqual(lib.recorder_end(99,2),0)
            data=next(Path(td).glob('*-000001.fmr')).read_bytes();r=decode(data);self.assertTrue(r['complete']);self.assertEqual(r['dropped_bytes'],2);self.assertEqual(r['chunks'],[{'at_us':55,'hex':raw.hex()}])
            self.assertEqual(lib.recorder_begin(directory,9999,3),0);self.assertEqual(lib.recorder_end(100,0),0)
            self.assertEqual(next(Path(td).glob('*-000001.fmr')).read_bytes(),data)
            self.assertEqual(lib.recorder_list(directory,0,b,4096)>0,True);self.assertEqual(json.loads(b.value)['ids'],[1,2])
            self.assertEqual(lib.recorder_list(directory,1,b,4096)>0,True);self.assertEqual(json.loads(b.value)['ids'],[2])
            n=lib.recorder_read(directory,1,7,b,4096);self.assertEqual(b.raw[:n],data[7:])
    def test_buffer_limit_preserves_valid_prefix_and_partial_files(self):
        with tempfile.TemporaryDirectory() as td:
            lib=self.lib;self.assertEqual(lib.recorder_begin(td.encode(),1,3),0)
            data=b'x'*16384
            for i in range(63):self.assertEqual(lib.recorder_append(i,data,len(data)),0)
            self.assertEqual(lib.recorder_append(64,data,len(data)),-1);self.assertEqual(lib.recorder_end(65,16384),0)
            r=decode(next(Path(td).glob('*-000001.fmr')).read_bytes());self.assertEqual(r['raw_bytes'],63*16384);self.assertEqual(r['dropped_bytes'],16384)
        self.assertFalse(decode(b'FMR1'+struct.pack('!QI',1,3))['complete'])
        with self.assertRaises(ValueError):decode(b'FMR1'+struct.pack('!QI',1,3)+b'x')
    def test_new_york_timestamp_names_and_legacy_lookup(self):
        from datetime import datetime,timezone
        for iso,expected in [('2026-10-30T21:00:00','2026-10-30_17-00-00'),('2026-12-01T21:00:00','2026-12-01_16-00-00'),('2026-11-01T05:59:00','2026-11-01_01-59-00'),('2026-11-01T06:00:00','2026-11-01_01-00-00')]:
            with tempfile.TemporaryDirectory() as td:
                wall=int((datetime.fromisoformat(iso).replace(tzinfo=timezone.utc).timestamp()+2208988800)*1000)
                self.assertEqual(self.lib.recorder_begin(td.encode(),wall,3),0);self.assertEqual(self.lib.recorder_end(1,0),0)
                self.assertEqual(next(Path(td).glob('*.fmr')).name,f'capture-{expected}-000001.fmr')
                b=C.create_string_buffer(4096);self.assertGreater(self.lib.recorder_list(td.encode(),0,b,4096),0)
                self.assertEqual(json.loads(b.value)['files'][0]['name'],f'capture-{expected}-000001.fmr')
        with tempfile.TemporaryDirectory() as td:
            legacy=Path(td)/'capture-000015.fmr';legacy.write_bytes(b'old')
            self.assertEqual(self.lib.recorder_begin(td.encode(),wall,3),0);self.assertEqual(self.lib.recorder_end(1,0),0)
            self.assertTrue(any(p.name.endswith('-000016.fmr') for p in Path(td).iterdir()))

    def test_wire_download_is_bounded_and_has_no_tx(self):
        self.assertEqual(encode_request({'op':'recordings','after':12}),(18,struct.pack('!I',12)))
        self.assertEqual(encode_request({'op':'recording_read','capture_id':5,'offset':4096}),(19,struct.pack('!II',5,4096)))
        for r in [{'op':'recording_read','capture_id':0},{'op':'recording_read','capture_id':1,'offset':3000000}]:
            with self.assertRaises(ValueError):encode_request(r)
if __name__=='__main__':unittest.main()
