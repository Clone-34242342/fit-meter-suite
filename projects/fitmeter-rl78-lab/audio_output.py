"""Host playback of emulated PWM; waveform approximation, no piezo acoustics."""
from PyQt5.QtCore import QIODevice
from PyQt5.QtMultimedia import QAudioFormat,QAudioOutput,QAudioDeviceInfo
from peripherals import pwm_pcm
class PWMStream(QIODevice):
    def __init__(self,parent=None):
        super().__init__(parent);self.frequency=0;self.duty=.5;self.phase=0;self.open(QIODevice.ReadOnly)
    def isSequential(self):return True
    def bytesAvailable(self):return 8192+super().bytesAvailable()
    def readData(self,size):
        data,self.phase=pwm_pcm(self.frequency,self.duty,size//2,phase=self.phase)
        return data
class Audio:
    def __init__(self,parent):
        fmt=QAudioFormat();fmt.setSampleRate(48000);fmt.setChannelCount(1);fmt.setSampleSize(16);fmt.setCodec('audio/pcm');fmt.setByteOrder(QAudioFormat.LittleEndian);fmt.setSampleType(QAudioFormat.SignedInt)
        self.stream=PWMStream(parent);self.output=None;self.muted=False
        if QAudioDeviceInfo.defaultOutputDevice().isFormatSupported(fmt):
            self.output=QAudioOutput(fmt,parent);self.output.setBufferSize(4096);self.output.start(self.stream)
    def tone(self,frequency,duty):self.stream.frequency=frequency;self.stream.duty=duty
    def stop(self):self.stream.frequency=0
    def close(self):
        if self.output:self.output.stop()
