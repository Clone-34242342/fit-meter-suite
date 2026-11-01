# SPDX-License-Identifier: GPL-3.0-or-later
"""Finite Gallery-reference wave-channel beeps; not a complete Game Boy APU.
Note frequencies and 32-sample wave data come from the local reference capture.
Queued PCM ensures a short note is not lost between host audio callbacks.
"""
import math,struct
from collections import deque
from ball_game import FRAME_MS,REFERENCE
from PyQt5.QtCore import QIODevice
from PyQt5.QtMultimedia import QAudioFormat,QAudioOutput,QAudioDeviceInfo
WAVE=tuple(v for b in bytes.fromhex(REFERENCE['wave_ram_hex']) for v in (b>>4,b&15))
def beep_pcm(path,rate=48000):
 frequency=65536/(2048-REFERENCE['frequency_registers'][path]);frames=round(rate*FRAME_MS/1000)
 mean=sum(WAVE)/len(WAVE);out=bytearray()
 for i in range(frames):
  value=(WAVE[int(i*frequency*32/rate)%32]-mean)*200
  # Short fades suppress host start/stop clicks; Game Boy DAC/filter is not modeled.
  edge=min(1,i/24,(frames-1-i)/24);out.extend(struct.pack('<h',round(value*max(0,edge))))
 return bytes(out)
class PCMStream(QIODevice):
 def __init__(self,parent=None):
  super().__init__(parent);self.queue=deque();self.pending=0;self.open(QIODevice.ReadOnly)
 def isSequential(self):return True
 def bytesAvailable(self):return 4096+super().bytesAvailable()
 def clear(self):self.queue.clear();self.pending=0
 def enqueue(self,data):
  if self.pending>48000:self.clear()
  self.queue.append(data);self.pending+=len(data)
 def readData(self,size):
  result=bytearray()
  while self.queue and len(result)<size:
   block=self.queue.popleft();n=min(size-len(result),len(block));result.extend(block[:n]);self.pending-=n
   if n<len(block):self.queue.appendleft(block[n:])
  result.extend(bytes(size-len(result)));return bytes(result)
class BallAudio:
 def __init__(self,parent):
  fmt=QAudioFormat();fmt.setSampleRate(48000);fmt.setChannelCount(1);fmt.setSampleSize(16);fmt.setCodec('audio/pcm');fmt.setByteOrder(QAudioFormat.LittleEndian);fmt.setSampleType(QAudioFormat.SignedInt)
  self.stream=PCMStream(parent);self.output=None;self.enabled=True
  if QAudioDeviceInfo.defaultOutputDevice().isFormatSupported(fmt):
   self.output=QAudioOutput(fmt,parent);self.output.setBufferSize(1024);self.output.start(self.stream)
 def note(self,path):
  if self.enabled:self.stream.enqueue(beep_pcm(path))
 def stop(self):self.stream.clear()
 def close(self):
  self.stop()
  if self.output:self.output.stop()
