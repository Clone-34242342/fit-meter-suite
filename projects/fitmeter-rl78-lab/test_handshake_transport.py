#!/usr/bin/env python3
"""Original-firmware packet-loss counterexamples; never contacts the 3DS."""
import json,subprocess,sys,tempfile,unittest
from pathlib import Path
from replay import ROOT,DEFAULT_FIRMWARE,frame
class Tests(unittest.TestCase):
 def test_lost_acceptance_and_lost_ack_are_different_native_states(self):
  cases=[]
  with tempfile.TemporaryDirectory(prefix='fitmeter-transport-') as td:
   td=Path(td);blank=td/'synthetic.eeprom';blank.write_bytes(bytes([255])*65536)
   for mode,fault,expected,connected in [('handshake','none',True,1),('handshake','drop-first-acceptance',False,0),('handshake','drop-initial-ack',False,1),('handshake-probe','drop-initial-ack',True,1),('handshake-probe','drop-first-acceptance',False,0),('handshake-probe','none',True,1)]:
    out=td/(mode+'-'+fault)
    run=subprocess.run([sys.executable,str(ROOT/'bridge_replay.py'),'--mode',mode,'--transport-fault',fault,'--eeprom-in',str(blank),'--output',str(out)],capture_output=True,text=True,timeout=15)
    report=json.loads((out/'report.json').read_text());events=[json.loads(x) for x in (out/'events.jsonl').read_text().splitlines()]
    self.assertEqual(report['passed'],expected,run.stderr);self.assertEqual(run.returncode,0 if expected else 1);self.assertEqual(report['firmware_summary']['connected'],connected)
    self.assertEqual(report['firmware_summary']['eeprom_writes'],0);self.assertFalse(report['callback_errors'])
    self.assertFalse(any(e['event'] in ('factory_entry','live_sensor_entry','storage_write_entry') for e in events))
    sent=[bytes.fromhex(e['hex']) for e in events if e['event']=='actual_3ds_transmit']
    self.assertTrue(all((len(p)==5 and p[2]==0x81 and p[3] in (2,15)) or (p[2]==6 and p[5:9]==b'\xf4\0\0\0') or (p[2]==3 and p[5]==0xf3) for p in sent),'Only acceptance, identity read, ACK and close are allowed')
    if mode=='handshake-probe' and fault=='drop-initial-ack':
     self.assertFalse(report['initial_ack_received']);self.assertTrue(report['readonly_probe_verified']);self.assertEqual(report['identity_probe_hex'],'ff'*9)
     waits=[e for e in events if e['event']=='ir_receive_wait'];self.assertEqual(waits[0]['timeout_units'],1000);self.assertEqual(waits[1]['timeout_units'],3000)
    if mode=='handshake-probe' and fault=='drop-first-acceptance':self.assertFalse(report['readonly_probe_verified'])
    cases.append({'mode':mode,'fault':fault,'expected_exchange_complete':expected,'native_connected':connected,'initial_ack_received':report['initial_ack_received'],'identity_probe_verified':report['readonly_probe_verified']})
  (ROOT/'results/handshake-transport-report.json').write_text(json.dumps({'passed':True,'cases':cases,'physical_timing_calibrated':False,'packet_delivery_and_loss_are_explicit_fixtures':True},indent=2)+'\n')
 def test_f5_does_not_recover_the_initial_ack(self):
  args=[str(ROOT/'fitmeter-lab'),'--firmware',str(DEFAULT_FIRMWARE),'--scenario','session','--max-steps','20000']
  for p in [frame(0x12,b'\x02',True),frame(0x12,b'\xf5',credit=7),frame(0x12,b'\x0f',True)]:args+=['--rx',p.hex()]
  r=subprocess.run(args,capture_output=True,text=True,check=True);events=[json.loads(x) for x in r.stdout.splitlines()]
  tx=[e['hex'] for e in events if e['event']=='captured_ir_transmit']
  self.assertEqual(len(tx),2);self.assertEqual(tx[-1],frame(0x12,b'\xf3',credit=0).hex());self.assertEqual(events[-1]['session_status'],0xe4)
if __name__=='__main__':unittest.main()
