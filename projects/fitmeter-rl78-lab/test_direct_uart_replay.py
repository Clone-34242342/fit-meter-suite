"""Run the production 3DS UART C core with timed UART callbacks and ROM replay.
Only hardware time/lines are modeled. No console access; original saved bytes
are inputs and the user's live EEPROM is not written.
"""
import ctypes as C,json,subprocess,tempfile,unittest,math
from pathlib import Path
from capture_lab import ROOT,DIAGNOSTICS,read_events,transactions,run_firmware
from uart_turnaround_lab import study,uart_receive
from uart_model import Ops,Uart,Bus
class Tests(unittest.TestCase):
 @classmethod
 def setUpClass(cls):
  cls.temp=tempfile.TemporaryDirectory();cls.folder=Path(cls.temp.name)
  source=ROOT.parent/'fitmeter-ir-bridge/3ds/source';lib=cls.folder/'uart.so'
  subprocess.run(['cc','-shared','-fPIC','-O2',str(source/'ir_uart.c'),'-o',str(lib)],check=True)
  cls.lib=C.CDLL(str(lib));cls.lib.fm_uart_open.argtypes=[C.POINTER(Uart),C.POINTER(Ops)];cls.lib.fm_uart_send.argtypes=[C.POINTER(Uart),C.POINTER(C.c_uint8),C.c_uint];cls.lib.fm_uart_receive.argtypes=[C.POINTER(Uart)]
  cls.reference=study(cls.folder/'reference');cls.frame=bytes.fromhex(cls.reference['source_frame_hex'])
 @classmethod
 def tearDownClass(cls):cls.temp.cleanup()
 def transfer(self,gap=250,cost=10):
  bus=Bus(self.frame,gap,cost);uart=Uart();self.assertEqual(self.lib.fm_uart_open(C.byref(uart),C.byref(bus.ops)),0)
  tx=bytes.fromhex('a513030000f323');buf=(C.c_uint8*len(tx)).from_buffer_copy(tx)
  self.assertEqual(self.lib.fm_uart_send(C.byref(uart),buf,len(tx)),0)
  self.assertGreaterEqual(bus.arm,bus.stop)
  for _ in range(2000):
   bus.time+=250;self.assertEqual(self.lib.fm_uart_receive(C.byref(uart)),0)
   if len(bus.result)>=len(bus.decoded):break
  return bus,uart
 def test_production_driver_collects_full_capture_and_rom_acknowledges(self):
  bus,u=self.transfer();self.assertEqual(bytes(bus.result),self.frame)
  self.assertEqual(bus.sent,bytes.fromhex('a513030000f323'))
  self.assertEqual(sum(a==0x10 for a,v,t in bus.writes),1,'Only session setup may reset RX FIFO')
  capture=Path(self.reference['capture']);session=transactions(read_events(capture))[1];bad=session['damaged'][0];i=session['arrivals'].index(bad)
  arrivals=[dict(x) for x in session['arrivals'][:i+1]];arrivals[-1]['hex']=bytes(bus.result).hex()
  image=ROOT.parent/'fitmeter-ir-bridge/diagnostics/timing-clock-audit-20261030/before-v1.56.eeprom.bin'
  result=run_firmware(arrivals,image,self.folder/'native-direct.jsonl')
  self.assertEqual(bytes.fromhex(result['tx'][-1])[-2],0xf3);self.assertEqual(result['rejection_pcs'],[])
 def test_latency_budget_sweep(self):
  rows=[]
  for gap in (250,500,1000):
   for cost in (0,10,50,100):
    bus,u=self.transfer(gap,cost);self.assertEqual(bytes(bus.result),self.frame)
    rows.append({'peer_gap_us':gap,'each_register_call_us':cost,'rx_after_last_stop_us':bus.arm-bus.stop,'bytes':len(bus.result)})
  (ROOT/'results/direct-uart-budget.json').write_text(json.dumps({'passed':True,'physical_timing_measured':False,'model_rows':rows},indent=2)+'\n')
 def test_model_still_detects_late_receiver(self):
  # Deliberately too-slow register I/O must fail byte equality. This guards
  # against a test that hands complete frames to every implementation.
  bus,u=self.transfer(gap=0,cost=250)
  self.assertNotEqual(bytes(bus.result),self.frame)
if __name__=='__main__':unittest.main()
