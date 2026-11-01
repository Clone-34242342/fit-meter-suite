"""Shipping 3DS runtime tests, with console services mocked and original ROM replay.
No network access, user save writes or physical IR. The peer ACKs are synthetic.
"""
import json,os,select,subprocess,tempfile,unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
LAB=ROOT.parent/'fitmeter-rl78-lab'
import sys
sys.path.insert(0,str(LAB))
from replay import crc

def frame(cid,payload,credit=517,control=False):
    body=payload if control else credit.to_bytes(2,'big')+payload
    h=bytes([0xa5,cid,(128 if control else 0)|len(body)])
    data=h+body
    return data+bytes([crc(data)])

def block(n,last=False,cid=18):
    body=b'\0\0'+bytes([0xf1 if last else 0xf0])+bytes(i%256 for i in range(n))
    h=bytes([0xa5,cid,64|(len(body)>>8),len(body)&255]) if len(body)>63 else bytes([0xa5,cid,len(body)])
    p=h+body
    return p+bytes([crc(p)])

class Runtime(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp=tempfile.TemporaryDirectory();cls.binary=Path(cls.tmp.name)/'runtime'
        subprocess.run(['cc','-std=c11','-O2','-ffunction-sections','-fdata-sections','-Wall','-Wextra','-Werror','-Wno-unused-parameter','-I'+str(ROOT/'tests/stubs'),str(ROOT/'tests/runtime_host.c'),'-Wl,--gc-sections','-o',str(cls.binary)],check=True,capture_output=True)
    @classmethod
    def tearDownClass(cls):cls.tmp.cleanup()
    def setUp(self):
        self.p=subprocess.Popen([str(self.binary)],stdin=subprocess.PIPE,stdout=subprocess.PIPE,text=True,bufsize=1)
    def tearDown(self):
        self.p.stdin.close();self.p.wait(timeout=5);self.p.stdout.close()
    def call(self,command):
        self.p.stdin.write(command+'\n');self.p.stdin.flush();lines=[]
        while True:
            line=self.p.stdout.readline().strip()
            self.assertTrue(line,'runtime exited unexpectedly')
            if line=='done':return lines
            lines.append(line)
    def test_manual_only_import_and_mario_protection(self):
        self.assertEqual(self.call('policy'),['policy passed'])
    def test_exact_long_and_final_retries(self):
        for p in (block(509),block(409,True),block(12,True)):
            self.call('tx '+p.hex());ack=frame(18,b'\xf3');retry=frame(18,b'\xf5')
            out=self.call('rx '+retry.hex()+' '+retry.hex()+' '+ack.hex())
            self.assertEqual([s for s in out if s.startswith('wire ')],['wire '+p.hex()]*2)
            self.assertIn('native '+ack.hex(),out)
            # Acknowledgement invalidates the old cache: a later F5 is native.
            self.assertIn('native '+retry.hex(),self.call('rx '+retry.hex()))
    def test_reject_wrong_session_crc_partial_and_trailing_data(self):
        p=block(509);retry=frame(18,b'\xf5');bad=bytearray(retry);bad[-1]^=1
        for incoming in (frame(19,b'\xf5'),bytes(bad),retry[:4],retry+b'\0',frame(18,b'\xf2')):
            self.call('tx '+p.hex());out=self.call('rx '+incoming.hex())
            self.assertIn('native '+incoming.hex(),out)
            self.assertFalse(any(s.startswith('wire ') for s in out))
    def test_retry_limit_timeout_and_send_failure(self):
        p=block(409,True);retry=frame(18,b'\xf5')
        self.call('tx '+p.hex());out=self.call('rx '+' '.join([retry.hex()]*6))
        self.assertEqual(sum(s.startswith('wire ') for s in out),4)
        self.assertTrue(any(s.startswith('result 0 ') for s in out))
        self.call('tx '+p.hex());self.call('fail');out=self.call('rx '+retry.hex())
        self.assertEqual(sum(s.startswith('wire ') for s in out),1)
        self.assertTrue(any(s.startswith('result 0 ') for s in out))
    def test_new_session_discards_old_frame(self):
        self.call('tx '+block(509).hex());self.call('clear');r=frame(18,b'\xf5')
        self.assertIn('native '+r.hex(),self.call('rx '+r.hex()))
    def test_queue_guard_across_peer_deadline(self):
        for delay in (100,510,712,900):
            self.call('timing '+str(delay));self.call('timed-fixed');self.call('tx '+block(509).hex())
            out=self.call('rx');self.assertIn('native '+frame(18,b'\xf2').hex(),out)
            self.assertEqual(self.call('timed-state'),['peer 1 replays 0 collisions 0 bad_final 0'])
    def test_pre_transmit_filter_is_narrow(self):
        self.assertEqual(self.call('prepolicy'),['prepolicy passed'])
    def test_recorded_late_reply_race_before_and_after(self):
        p=block(509);ack=frame(18,b'\xf2')
        self.call('timed-old');self.call('tx '+p.hex());out=self.call('rx')
        self.assertEqual(sum(x.startswith('wire ') for x in out),2)
        self.assertIn('native '+ack.hex(),out)
        self.assertEqual(self.call('timed-state'),['peer 2 replays 2 collisions 1 bad_final 0'])
        # The exact same late preparation and peer timeout schedule, with
        # queued pre-TX retry suppression: no ACK collision or extra data.
        self.call('timed-fixed');out=self.call('tx '+p.hex());self.assertIn('satisfied 1',out)
        out=self.call('rx');self.assertIn('native '+ack.hex(),out)
        self.assertFalse(any(x.startswith('wire ') for x in out))
        self.assertEqual(self.call('timed-state'),['peer 1 replays 0 collisions 0 bad_final 0'])
    def test_original_rom_history_transfer_with_retries(self):
        self._rom_history()
    def test_original_rom_history_with_recorded_delay_and_queued_retry(self):
        baseline=self._rom_history()
        self.assertEqual(self._rom_history(timed=True),baseline)
    def _rom_history(self,timed=False):
        firmware=os.environ.get('FITMETER_FIRMWARE')
        if not firmware or not (LAB/'fitmeter-lab').is_file():self.skipTest('Set FITMETER_FIRMWARE and build the native lab')
        seed=ROOT.parent/'sm64-fitmeter/assets/initial-meter.eeprom.bin'
        native=subprocess.Popen([str(LAB/'fitmeter-lab'),'--firmware',firmware,'--scenario','session','--interactive','--eeprom-in',str(seed),'--max-steps','3000000','--write','ff212:11'],stdin=subprocess.PIPE,stdout=subprocess.PIPE,text=True,bufsize=1)
        events=[];history=bytearray()
        def wait():
            packets=[]
            while True:
                line=native.stdout.readline()
                self.assertTrue(line,'original ROM exited unexpectedly')
                e=json.loads(line);events.append(e)
                if e['event']=='captured_ir_transmit':
                    packets.append(bytes.fromhex(e['hex']));self.call('tx '+e['hex'])
                if e['event']=='ir_receive_wait':return packets
                self.assertNotEqual(e['event'],'session_return')
        def deliver(packet):
            native.stdin.write(packet.hex()+'\n');native.stdin.flush();return wait()
        try:
            wait();deliver(frame(18,b'\x02',control=True))
            if timed:self.call('timed-fixed')
            packets=deliver(frame(18,bytes.fromhex('f4032760')))
            data=packets[-1];count=0;retries=0
            while True:
                count+=1;h=4 if data[2]&64 else 3;last=data[h+2]==0xf1
                history.extend(data[h+3:-1])
                ack=frame(18,b'\xf3' if last else b'\xf2',credit=7 if last else 417 if count==19 else 517)
                if timed:
                    out=self.call('rx');self.assertIn('native '+ack.hex(),out)
                elif count==1 or last:
                    out=self.call('rx '+frame(18,b'\xf5').hex()+' '+ack.hex())
                    self.assertIn('wire '+data.hex(),out)
                    self.assertIn('native '+ack.hex(),out);retries+=1
                packets=deliver(ack)
                if last:break
                data=packets[-1];self.assertLess(count,25)
            self.assertEqual((count,retries),(20,0 if timed else 2))
            if timed:
                self.assertEqual(self.call('timed-state'),['peer 20 replays 1 collisions 0 bad_final 0'])
                self.call('timed-off')
            # A new read after the final ACK is accepted, proving ROM state
            # remains consistent rather than only comparing cached byte arrays.
            packets=deliver(frame(18,bytes.fromhex('f4000000')))
            self.assertEqual(len(packets[-1]),16)
            self.assertFalse(any(e.get('event')=='native_protocol_rejection' for e in events))
        finally:
            native.stdin.close();native.terminate();native.wait(timeout=5);native.stdout.close()
        self.assertEqual(len(history),10080)
        return bytes(history)

if __name__=='__main__':unittest.main()
