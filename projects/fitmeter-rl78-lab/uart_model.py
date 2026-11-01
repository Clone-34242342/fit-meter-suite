"""Timed UART callbacks for testing the production C core; no physical I/O."""
import ctypes as C,math,subprocess,tempfile,os
from pathlib import Path
from uart_turnaround_lab import uart_receive
READ=C.CFUNCTYPE(C.c_int32,C.c_void_p,C.c_uint8,C.POINTER(C.c_uint8))
WRITE=C.CFUNCTYPE(C.c_int32,C.c_void_p,C.c_uint8,C.c_uint8)
FREAD=C.CFUNCTYPE(C.c_int32,C.c_void_p,C.POINTER(C.c_uint8),C.c_uint)
FWRITE=C.CFUNCTYPE(C.c_int32,C.c_void_p,C.POINTER(C.c_uint8),C.c_uint)
NOW=C.CFUNCTYPE(C.c_uint64,C.c_void_p)
SLEEP=C.CFUNCTYPE(None,C.c_void_p,C.c_uint)
RECEIVE=C.CFUNCTYPE(None,C.c_void_p,C.POINTER(C.c_uint8),C.c_uint)
class Ops(C.Structure):_fields_=[('context',C.c_void_p),('read',READ),('write',WRITE),('read_fifo',FREAD),('write_fifo',FWRITE),('now_us',NOW),('sleep_us',SLEEP),('receive',RECEIVE)]
class Uart(C.Structure):
 _fields_=[('io',Ops),('active',C.c_int),('fault',C.c_int),('transmitting',C.c_int),('tx_start_us',C.c_uint64),('tx_empty_us',C.c_uint64),('rx_enabled_us',C.c_uint64),('tx_rx_watermark',C.c_uint32),('tx_bytes',C.c_uint32),('rx_bytes',C.c_uint32),('tx_polls',C.c_uint32),('line_errors',C.c_uint32),('overruns',C.c_uint32),('rx_polls',C.c_uint32),('lcr',C.c_uint8),('mcr',C.c_uint8),('last_lsr',C.c_uint8),('result',C.c_int32)]
class Bus:
 def __init__(self,frame,gap=250,cost=10):
  self.time=0;self.stop=0;self.mode=6;self.cost=cost;self.gap=gap;self.frame=frame;self.decoded=None;self.fifo=bytearray();self.consumed=0;self.result=bytearray();self.writes=[];self.sent=bytearray();self.overrun=False
  def read(_,a,v):
   self.time+=cost;self.pump()
   if a==0x18:value=3
   elif a==0x20:value=0x40
   elif a==0x28:value=(0x60 if self.time>=self.stop else 0x20)|(2 if self.overrun else 0)
   elif a==0x40:value=64-min(64,max(0,math.ceil((self.stop-self.time)/ (10e6/115200))-1))
   elif a==0x48:value=len(self.fifo)
   else:value=0
   v[0]=value;return 0
  def write(_,a,v):
   self.time+=cost;self.writes.append((a,v,self.time));self.mode=v if a==0x78 else self.mode
   if a==0x78 and v==4 and self.sent:
    self.arm=self.time
    start=max(0,math.ceil((self.time-(self.stop+gap))*115200/1e6*16))
    self.decoded,_=uart_receive(frame,start)
    self.first_complete=max(self.time,self.stop+gap)+10e6/115200
   return 0
  def fread(_,v,n):
   if n>len(self.fifo):return -1
   for i in range(n):v[i]=self.fifo[i]
   del self.fifo[:n];return 0
  def fwrite(_,v,n):
   self.sent.extend(bytes(v[:n]));self.stop=max(self.stop,self.time)+n*10e6/115200;return 0
  def receive(_,v,n):self.result.extend(bytes(v[:n]))
  self.callbacks=(READ(read),WRITE(write),FREAD(fread),FWRITE(fwrite),NOW(lambda _:self.time),SLEEP(lambda _,us:setattr(self,'time',self.time+us)),RECEIVE(receive))
  self.ops=Ops(None,*self.callbacks)
 def pump(self):
  if self.decoded is None or self.mode!=4:return
  arrived=max(0,min(len(self.decoded),int((self.time-self.first_complete)/(10e6/115200))+1))
  if arrived>self.consumed:
   self.fifo.extend(self.decoded[self.consumed:arrived]);self.consumed=arrived
   if len(self.fifo)>64:self.overrun=True;del self.fifo[64:]

class ProductionUART:
 def __init__(self,source,folder):
  libpath=Path(os.environ['FITMETER_UART_LIBRARY']) if os.environ.get('FITMETER_UART_LIBRARY') else Path(folder)/'production-uart.so'
  if not os.environ.get('FITMETER_UART_LIBRARY'):subprocess.run(['cc','-shared','-fPIC','-O2',str(source),'-o',str(libpath)],check=True)
  self.lib=C.CDLL(str(libpath));self.lib.fm_uart_open.argtypes=[C.POINTER(Uart),C.POINTER(Ops)];self.lib.fm_uart_send.argtypes=[C.POINTER(Uart),C.POINTER(C.c_uint8),C.c_uint];self.lib.fm_uart_receive.argtypes=[C.POINTER(Uart)]
  self.bus=Bus(b'',gap=250,cost=25);self.state=Uart();self.frames_sent=0;self.frames_received=0
  if self.lib.fm_uart_open(C.byref(self.state),C.byref(self.bus.ops)):raise RuntimeError('UART model open failed')
 def send(self,data):
  array=(C.c_uint8*len(data)).from_buffer_copy(data)
  self.bus.decoded=None;self.bus.frame=b''
  if self.lib.fm_uart_send(C.byref(self.state),array,len(data)):raise RuntimeError('Production UART transmit failed')
  if self.bus.arm<self.bus.stop:raise RuntimeError('RX enabled before last TX stop bit')
  self.frames_sent+=1
 def receive(self,data):
  b=self.bus;b.frame=data;b.decoded=data;b.consumed=0;b.first_complete=b.time+b.gap+10e6/115200
  begin=len(b.result)
  for _ in range(10000):
   b.time+=250
   if self.lib.fm_uart_receive(C.byref(self.state)):raise RuntimeError('Production UART receive failed')
   if len(b.result)-begin>=len(data):break
  result=bytes(b.result[begin:])
  if result!=data:raise RuntimeError('Production UART altered or lost frame bytes')
  self.frames_received+=1;return result
 def summary(self):return {'backend':'production ir_uart.c','sent_frames':self.frames_sent,'received_frames':self.frames_received,'line_errors':self.state.line_errors,'overruns':self.state.overruns,'io_call_us':self.bus.cost,'peer_gap_us':self.bus.gap,'optical_hardware_simulated':False}
