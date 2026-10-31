"""Selection history and conversion failure tests; no IR or soundtrack changes."""
import json,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
from music_server import Playlist,display_title
class Tests(unittest.TestCase):
    def test_display_title(self):
        self.assertEqual(display_title({"source":"/music/7-03. Rainbow Road [Melody Only].flac"}), "Rainbow Road [Melody Only]")
        self.assertEqual(display_title({"source":"/music/Title 100% & \"quoted\".flac"}), 'Title 100% & "quoted"')
    def fixture(self,root):
        library=root/'music';library.mkdir()
        for name in ('a','b','c'):(library/(name+'.flac')).write_bytes(b'FLAC fixture')
        return Playlist(library,root/'cache')
    def convert(self,args,**kwargs):Path(args[-1]).write_bytes(b'OggS test data')
    def test_shuffle_stream_history_and_restart(self):
        with tempfile.TemporaryDirectory() as td,patch('music_server.subprocess.run',self.convert):
            playlist=self.fixture(Path(td));first=[]
            for _ in range(3):
                target,record=playlist.prepare();first.append(record['source']);self.assertTrue(target.exists())
            self.assertEqual(len(set(first)),3)
            _,record=playlist.prepare();self.assertNotEqual(record['source'],first[-1])
            history=[json.loads(s) for s in playlist.log.read_text().splitlines()]
            self.assertEqual(len(history),4);self.assertTrue(all(r['timestamp'].endswith('-04:00') or r['timestamp'].endswith('-05:00') for r in history))
    def test_restart_preserves_unplayed_choices(self):
        with tempfile.TemporaryDirectory() as td,patch('music_server.subprocess.run',self.convert):
            playlist=self.fixture(Path(td));_,first=playlist.prepare()
            resumed=Playlist(playlist.library,playlist.cache)
            self.assertNotIn(Path(first['source']),resumed.remaining)
            _,second=resumed.prepare();self.assertNotEqual(first['source'],second['source'])
    def test_conversion_failure_does_not_log_success(self):
        with tempfile.TemporaryDirectory() as td:
            playlist=self.fixture(Path(td))
            with patch('music_server.subprocess.run',side_effect=OSError('conversion failed')):
                with self.assertRaises(OSError):playlist.prepare()
            self.assertFalse(playlist.log.exists());self.assertEqual(len(playlist.remaining),3)
if __name__=='__main__':unittest.main()
