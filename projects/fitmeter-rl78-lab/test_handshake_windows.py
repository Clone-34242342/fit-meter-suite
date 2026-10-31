#!/usr/bin/env python3
"""Counterexample for timeless byte-only handshake fixtures.
Advance an actual firmware receive window before delivering the acceptance.
No mapping from windows to milliseconds or optical hardware is assumed.
"""
import json,subprocess,sys,tempfile,unittest
from pathlib import Path
from replay import ROOT
class Tests(unittest.TestCase):
    def test_current_window_enters_debug_and_expired_window_does_not(self):
        cases=[]
        with tempfile.TemporaryDirectory(prefix='fitmeter-window-test-') as td:
            for lag in (0,1):
                out=Path(td)/str(lag)
                p=subprocess.run([sys.executable,str(ROOT/'bridge_replay.py'),'--reply-lag-windows',str(lag),'--output',str(out)],capture_output=True,text=True,timeout=15)
                report=json.loads((out/'report.json').read_text());events=list(map(json.loads,(out/'events.jsonl').read_text().splitlines()))
                if lag==0:
                    self.assertEqual(p.returncode,0,p.stderr);self.assertTrue(report['passed'])
                    self.assertEqual(report['firmware_summary']['stop'],'live_sensor_entry')
                    self.assertEqual(report['firmware_summary']['role'],3)
                else:
                    self.assertNotEqual(p.returncode,0);self.assertFalse(report['passed']);self.assertEqual(report['connect_result'],-1)
                    self.assertTrue(any(e['event']=='modeled_receive_window_expired' for e in events))
                    self.assertFalse(report['operations'],'A failed handshake must never send the debug command')
                    self.assertFalse(any(e['event'] in ('factory_entry','live_sensor_entry') for e in events))
                    # The actual CPU must reject at least one valid old-ID acceptance
                    # after it has advertised a different ID, rather than our host
                    # simply deciding the connection is unsuccessful.
                    last_ad=None;stale=[]
                    for e in events:
                        if e['event']=='captured_ir_transmit':
                            packet=bytes.fromhex(e['hex'])
                            if packet[:6]==bytes.fromhex('a50084010404'):last_ad=packet[6]
                        if e['event']=='injected_ir_receive' and last_ad is not None:
                            packet=bytes.fromhex(e['hex'])
                            if len(packet)==5 and packet[2:4]==bytes.fromhex('8102') and packet[1]!=last_ad:stale.append(packet.hex())
                    self.assertTrue(stale);self.assertEqual(report['firmware_summary']['connected'],0)
                cases.append({'reply_lag_windows':lag,'debug_entry':bool(report['passed']),'connection_result':report['connect_result'],'firmware_stop':report['firmware_summary']['stop'],'stale_acceptances_rejected':len(stale) if lag else 0})
        (ROOT/'results/handshake-window-report.json').write_text(json.dumps({'passed':True,'cases':cases,'clock_units_calibrated':False,'physical_transport_emulated':False},indent=2)+'\n')
if __name__=='__main__':unittest.main()
