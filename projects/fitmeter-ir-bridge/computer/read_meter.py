#!/usr/bin/env python3
"""Read identity/time through the live bridge. No SAMU write commands."""
import argparse,json,time
from pathlib import Path
from bridge_client import rpc

def crc8(data):
    c=0
    for x in data:
        c^=x
        for _ in range(8):c=((c<<1)^(7 if c&128 else 0))&255
    return c

def encode(cid,control,payload,response=0):
    body=payload if control else response.to_bytes(2,'big')+payload
    n=len(body)
    if n>4096:raise ValueError('Frame too large')
    header=bytes([0xa5,cid,(128 if control else 0)|(64 if n>63 else n)])
    if n>63:header=header[:2]+bytes([(128 if control else 0)|64|(n>>8),n&255])
    data=header+body
    return data+bytes([crc8(data)])

class Meter:
    def __init__(self,flush_workaround=False):self.buffer=bytearray();self.cid=0;self.last=b'';self.flush_workaround=flush_workaround
    def send(self,control,payload,response=0):
        self.last=encode(self.cid,control,payload,response)
        print('TX',self.last.hex(' '),flush=True)
        out=rpc('tx',hex=self.last.hex())
        if not out.get('ok'):raise RuntimeError(out)
    def receive(self,timeout=3):
        end=time.monotonic()+timeout
        while time.monotonic()<end:
            while self.buffer:
                if self.buffer[0]!=0xa5:del self.buffer[0];continue
                if len(self.buffer)<3:break
                flag=self.buffer[2];h=4 if flag&64 else 3
                if len(self.buffer)<h:break
                n=((flag&63)<<8)|self.buffer[3] if h==4 else flag&63
                if n>4096 or n<(1 if flag&128 else 3):del self.buffer[0];continue
                size=h+n+1
                if len(self.buffer)<size:break
                packet=bytes(self.buffer[:size])
                if crc8(packet[:-1])!=packet[-1]:del self.buffer[0];continue
                del self.buffer[:size];control=bool(flag&128);body=packet[h:-1]
                if not control:print('RX FRAME',packet.hex(' '),flush=True)
                return packet[1],control,body if control else body[2:]
            left=max(1,int((end-time.monotonic())*1000))
            # Physical testing showed live count polling can remain stale while
            # WaitRecvTransfer reports the accumulated bytes. Flush the transfer
            # before draining; the RX operation rearms it for the next response.
            if self.flush_workaround:
                stopped=rpc('stop')
                if not stopped.get('ok'):raise RuntimeError(stopped)
            out=rpc('rx',timeout_ms=min(100,left),max_bytes=4096,idle_ms=3)
            if not out.get('ok'):raise RuntimeError(out)
            self.buffer.extend(bytes.fromhex(out['hex']))
        raise TimeoutError('No complete valid IRC frame')
    def packet(self):
        for _ in range(4):
            cid,control,payload=self.receive()
            if cid!=self.cid:continue
            if control:raise RuntimeError('Control frame during exchange: '+payload.hex())
            if payload==b'\xf5':
                out=rpc('tx',hex=self.last.hex())
                if not out.get('ok'):raise RuntimeError(out)
                continue
            return payload
        raise RuntimeError('Retransmission/connection ID limit')
    def connect(self,timeout=30):
        cleared=rpc('clear')
        if not cleared.get('ok'):raise RuntimeError(cleared)
        end=time.monotonic()+timeout
        print('Listening for meter; hold center button to start Wii U sync.',flush=True)
        while time.monotonic()<end:
            try:cid,control,payload=self.receive(min(3,end-time.monotonic()))
            except TimeoutError:continue
            if cid==0 and control and len(payload)==4 and payload[:3]==b'\1\3\4':
                print('Fresh Wii U advertisement',payload.hex(' '),flush=True)
                self.cid=payload[3];self.send(True,b'\2')
                if self.packet()!=b'\xf3':raise RuntimeError('Missing initial F3')
                return
        raise TimeoutError('No Wii U-targeted meter advertisement')
    def read(self,cmd,size,arg=0):
        data=bytearray();credit=min(size,255)+1
        self.send(False,bytes([0xf4,cmd,arg>>8,arg&255]),credit)
        final=False
        for _ in range(4096):
            p=self.packet()
            if final:
                if p!=b'\xf3':raise RuntimeError('Missing concluding F3')
                return bytes(data)
            if p[0] not in (0xf0,0xf1):raise RuntimeError('Unexpected response '+p.hex())
            if len(p)-1>credit-1 or len(data)+len(p)-1>size:raise RuntimeError('Response exceeds receive limit')
            data.extend(p[1:]);final=p[0]==0xf1
            if not final and len(data)==size:raise RuntimeError('Receive limit reached before final frame')
            credit=1 if final else min(size-len(data),255)+1
            self.send(False,b'\xf3' if final else b'\xf2',credit)
        raise RuntimeError('Packet limit')
    def close(self):
        if self.cid:self.send(True,b'\x0f');self.cid=0

def main():
    ap=argparse.ArgumentParser();ap.add_argument('--timeout',type=int,default=30)
    ap.add_argument('--out',type=Path,default=Path('meter-read'));a=ap.parse_args()
    status=rpc('status')
    if not status.get('ok'):raise RuntimeError(status)
    print(json.dumps(status),flush=True);meter=Meter(status.get('device',{}).get('app_version') not in ('1.3','1.4','1.5'));a.out.mkdir(parents=True,exist_ok=True)
    meter.connect(a.timeout)
    try:
        for cmd,name,size in ((0,'identity',9),(1,'time',6)):
            data=meter.read(cmd,size);(a.out/(name+'.bin')).write_bytes(data)
            print(name,len(data),data.hex(' '),flush=True)
            if len(data)!=size:raise RuntimeError('Unexpected '+name+' length')
    finally:meter.close()
if __name__=='__main__':main()
