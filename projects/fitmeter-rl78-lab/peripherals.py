"""Observed Fit Meter display format and PWM synthesis; no host text rendering.
LCD addressing agrees with Powar's documented NT7508-like two-plane protocol:
https://github.com/UnrealPowerz/powar/blob/master/lcd.c
Physical scan orientation and clock rate still require hardware comparison.
"""
import math,struct
class LCD:
    width=96; height=64
    def __init__(self):
        self.ram=bytearray(8*256);self.page=0;self.column=0;self.pending=None
        self.enabled=False;self.inverse=False;self.entire=False;self.start=0
    def transfer(self,data,payload):
        for b in payload:
            if data:
                if self.page<8:self.ram[self.page*256+self.column]=b
                self.column=(self.column+1)&255
            elif self.pending is not None:
                if self.pending==0x40:self.start=b&63
                self.pending=None
            elif b<0x10:self.column=(self.column&0xe0)|((b&15)<<1)
            elif b<0x18:self.column=(self.column&0x1e)|((b&7)<<5)
            elif 0xb0<=b<=0xbf:self.page=b&15
            elif b==0xae:self.enabled=False
            elif b==0xaf:self.enabled=True
            elif b in (0xa4,0xa5):self.entire=b==0xa5
            elif b in (0xa6,0xa7):self.inverse=b==0xa7
            elif b==0xe2:self.__init__()
            elif b in (0x40,0x44,0x48,0x4c,0x60,0x61,0x62,0x63,0x81,0x88,0x89,0x8a,0x8b,0x8c,0x8d,0x8e,0x8f,0xe8,0xe9):self.pending=b
    def pixels(self,raw=False):
        result=bytearray(self.width*self.height)
        for y in range(self.height):
            sy=(y+self.start)&63
            for x in range(self.width):
                a=(sy//8)*256+x*2;bit=sy%8
                value=((self.ram[a]>>bit)&1)+2*((self.ram[a+1]>>bit)&1)
                if not raw:
                    if not self.enabled:value=0
                    elif self.entire:value=3
                    if self.enabled and self.inverse:value=3-value
                result[y*self.width+x]=value
        return result

def pwm_pcm(frequency,duty,frames,rate=48000,phase=0.0):
    """Low-volume mono 16-bit PWM; returns samples and next phase."""
    if not math.isfinite(frequency) or frequency<=0 or frequency>=rate/2:return bytes(frames*2),phase
    duty=max(0.,min(1.,duty));out=bytearray()
    for _ in range(frames):
        out.extend(struct.pack('<h',int(1800*((1-duty) if phase<duty else -duty))))
        phase=(phase+frequency/rate)%1
    return bytes(out),phase
