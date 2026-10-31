#!/usr/bin/env python3
"""Drive synthetic LIS3DH samples through original sensor/filter/count code."""
import json,subprocess,sys,tempfile,unittest
from pathlib import Path
from replay import ROOT,DEFAULT_FIRMWARE
class Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp=tempfile.TemporaryDirectory(prefix='fitmeter-motion-');cls.folder=Path(cls.temp.name);cls.image=cls.folder/'meter.bin'
        blank=cls.folder/'blank.bin';blank.write_bytes(b'\xff'*65536)
        subprocess.run([sys.executable,str(ROOT/'bridge_replay.py'),'--mode','setup','--eeprom-in',str(blank),'--eeprom-out',str(cls.image),'--output',str(cls.folder/'setup')],capture_output=True,check=True,timeout=30)
    @classmethod
    def tearDownClass(cls):cls.temp.cleanup()
    def native(self,mode,commands):
        args=[str(ROOT/'fitmeter-lab'),'--firmware',str(DEFAULT_FIRMWARE),'--scenario','normal','--debugger','--board-ui','--eeprom-in',str(self.image),'--motion',mode,'--max-steps','100000000']
        p=subprocess.run(args,input=commands+'quit\n',text=True,capture_output=True,check=True,timeout=20)
        self.assertFalse(p.stderr);events=list(map(json.loads,p.stdout.splitlines()));self.assertEqual(events[-1]['stop'],'debugger_closed')
        return events
    def states(self,es):return [e for e in es if e['event']=='board_state']
    def test_stationary_walk_and_run(self):
        report=[]
        for mode,expected in [('stationary',0),('walk',60),('run',90)]:
            with self.subTest(mode=mode):
                es=self.native(mode,'tick 100\npage steps\n'+'tick 1000\n'*30);states=self.states(es)
                self.assertGreaterEqual(states[-1]['virtual_ms'],30000)
                if mode=='stationary':self.assertEqual(states[-1]['virtual_step_count'],0)
                else:self.assertLessEqual(abs(states[-1]['virtual_step_count']-expected),3,'Synthetic waveform should track gait, allowing native warm-up and sample phase')
                changes=[e for e in es if e['event']=='native_step_total']
                if mode=='stationary':self.assertFalse(changes)
                else:
                    self.assertTrue(changes);self.assertGreater(changes[0]['virtual_ms'],1500)
                    self.assertTrue(all(0xad00<=e['writer_pc']<0xae9a for e in changes),'Count changes must come from original detector instructions')
                    self.assertTrue(all(s['virtual_step_count']==0 for s in states if s['virtual_ms']<1500))
                report.append({'mode':mode,'duration_ms':states[-1]['virtual_ms'],'count':states[-1]['virtual_step_count'],'nominal_waveform_cycles':expected,'native_writer_pcs':sorted({hex(e['writer_pc']) for e in changes})})
        (ROOT/'results/native-motion-counts.json').write_text(json.dumps({'passed':True,'fixtures':report,'synthetic_waveform':True,'physical_accuracy_verified':False},indent=2)+'\n')
    def test_stopping_settles_and_single_short_burst_is_rejected(self):
        es=self.native('walk','tick 1000\n'*10+'motion 0\n'+'tick 1000\n'*12)
        settled=[s['virtual_step_count'] for s in self.states(es) if s['virtual_ms']>=13000]
        self.assertGreater(settled[0],0);self.assertEqual(len(set(settled)),1)
        burst=self.native('stationary','tick 1000\nmotion 1\ntick 400\nmotion 0\n'+'tick 1000\n'*10)
        self.assertEqual(self.states(burst)[-1]['virtual_step_count'],0)
if __name__=='__main__':unittest.main()
