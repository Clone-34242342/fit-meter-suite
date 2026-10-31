#!/usr/bin/env python3
"""3DS TCP receiver plus a loopback-only JSON control API. Standard library only."""
import argparse, json, socket, struct, threading, time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

HEADER=struct.Struct('!4sBBHII')
OPS={'handshake_probe':15,'install_image':21,'image_info':22,'clear_history':23,'recording_delete':20,'recordings':18,'recording_read':19,'status':1,'tx':2,'rx':3,'txrx':4,'baud':5,'clear':6,'stop':7,'start':8,'diagnostics':9,
     'factory_reset':15,'last_plan':17,'music':16,'sensor_debug':15,'sniff':15,'update_begin':11,'update_chunk':12,'update_commit':13,'log':14,'plan':15}

def exact(sock,n):
    result=bytearray()
    while len(result)<n:
        part=sock.recv(n-len(result))
        if not part: raise ConnectionError('3DS disconnected')
        result.extend(part)
    return bytes(result)

def message(sock):
    magic,op,flags,reserved,ident,size=HEADER.unpack(exact(sock,16))
    if magic!=b'FMB1' or reserved or size>65536 or flags>1:
        raise ValueError('Invalid bridge response')
    return op,flags,ident,exact(sock,size)

def encode_request(req):
    name=req.get('op','status')
    if name not in OPS: raise ValueError('Unknown operation')
    data=bytes.fromhex(req.get('hex',''))
    if name in ('tx','txrx') and not 1<=len(data)<=2048:
        raise ValueError('TX must contain 1..2048 bytes')
    if name in ('rx','txrx'):
        timeout=int(req.get('timeout_ms',1000));limit=int(req.get('max_bytes',4096));idle=int(req.get('idle_ms',4))
        if not 0<=timeout<=20000 or not 1<=limit<=65536 or not 0<=idle<=1000:
            raise ValueError('Invalid receive limits')
        data=struct.pack('!III',timeout,limit,idle)+(data if name=='txrx' else b'')
    elif name in ('plan','sensor_debug','sniff','factory_reset','handshake_probe'):
        timeout=int(req.get('timeout_ms',20000));target=int(req.get('target',3));reads=req.get('reads',[{'cmd':0,'size':9},{'cmd':1,'size':6}])
        diagnostic=name=='sensor_debug';passive=name=='sniff';reset=name=='factory_reset';probe=name=='handshake_probe'
        if diagnostic or passive or reset or probe:
            if any(k in req for k in ('target','reads','hex')):raise ValueError('Special capture/diagnostic modes have fixed parameters')
            target=4 if diagnostic else 3;reads=[]
        if not 1000<=timeout<=90000 or target not in (3,4) or not isinstance(reads,list) or len(reads)>16:raise ValueError('Invalid local plan')
        data=struct.pack('!IBBH',timeout,target,len(reads),(1 if diagnostic else 2 if passive else 3 if reset else 4 if probe else 0)<<8);total=0
        for step in reads:
            if not isinstance(step,dict) or 'cmd' not in step or 'size' not in step:raise ValueError('Invalid read step')
            cmd=int(step['cmd']);arg=int(step.get('arg',0));size=int(step['size'])
            if not 0<=cmd<=127 or not 0<=arg<=65535 or not 1<=size<=8192:raise ValueError('Invalid read step')
            data+=struct.pack('!BBHH',cmd,0,arg,size);total+=size
        if total>24000:raise ValueError('Plan receive budget exceeds 24000 bytes')
    elif name=='install_image':
        size=int(req.get('size',0));crc=int(req.get('crc32',-1))
        if not 32<=size<=2097152 or not 0<=crc<=0xffffffff:raise ValueError('Invalid image size/CRC')
        data=struct.pack('!II',size,crc)
    elif name=='recording_delete':
        ident=int(req.get('capture_id',0));size=int(req.get('size',-1));crc=int(req.get('crc32',-1))
        if not 1<=ident<=999999 or not 0<=size<=2*1024*1024 or not 0<=crc<=0xffffffff:raise ValueError('Invalid verified deletion request')
        data=struct.pack('!III',ident,size,crc)
    elif name=='recordings':
        after=int(req.get('after',0))
        if not 0<=after<=999999:raise ValueError('Invalid capture cursor')
        data=struct.pack('!I',after)
    elif name=='recording_read':
        ident=int(req.get('capture_id',0));offset=int(req.get('offset',0))
        if not 1<=ident<=999999 or not 0<=offset<=2*1024*1024:raise ValueError('Invalid capture ID/offset')
        data=struct.pack('!II',ident,offset)
    elif name=='music':
        enabled=req.get('enabled',True)
        if not isinstance(enabled,bool):raise ValueError('enabled must be a boolean')
        data=bytes([int(enabled)])
    elif name=='update_begin':
        size=int(req.get('size',0));crc=int(req.get('crc32',0))
        if not 32<=size<=2097152 or not 0<=crc<=0xffffffff:raise ValueError('Invalid update size/CRC32')
        data=struct.pack('!II',size,crc)
    elif name=='update_chunk':
        if not 1<=len(data)<=4096:raise ValueError('Update chunk must contain 1..4096 bytes')
    elif name=='baud':
        value=int(req.get('value',3))
        if not 0<=value<=255: raise ValueError('Bitrate value must fit in one byte')
        data=bytes([value])
    elif name!='tx': data=b''
    return OPS[name],data

def decode_plan(body):
    if len(body)<12:raise ValueError('Truncated local plan result')
    stage,count,trace_size,elapsed,dropped=struct.unpack_from('!BBHII',body);pos=12;reads=[]
    if stage>9 or count>16:raise ValueError('Invalid local plan result')
    for _ in range(count):
        if pos+8>len(body):raise ValueError('Truncated read record')
        cmd,error,arg,size=struct.unpack_from('!BBHI',body,pos);pos+=8
        if pos+size>len(body):raise ValueError('Truncated read payload')
        reads.append({'cmd':cmd,'arg':arg,'ok':not error,'hex':body[pos:pos+size].hex(),'bytes':size});pos+=size
    if pos+trace_size!=len(body):raise ValueError('Invalid trace size')
    trace=[]
    while pos<len(body):
        if pos+8>len(body):raise ValueError('Truncated trace record')
        at,direction,reserved,size=struct.unpack_from('!IBBH',body,pos);pos+=8
        if direction>2 or reserved or pos+size>len(body):raise ValueError('Invalid trace record')
        trace.append({'at_ms':at,'direction':('RX','TX','RAW_RX')[direction],'hex':body[pos:pos+size].hex()});pos+=size
    return {'ok':stage in (0,4,5,7,8),'stage':('complete','connect_failed','read_failed','sensor_command_failed','sensor_command_acknowledged','capture_complete','reset_command_failed','reset_command_acknowledged','identity_exchange_complete','identity_seen_exchange_incomplete')[stage],'reads':reads,'elapsed_ms':elapsed,'trace_dropped_bytes':dropped,'trace':trace}

class Bridge:
    def __init__(self,log):
        self.lock=threading.Lock();self.device=None;self.peer=None;self.counter=0;self.log=log

    def record(self,entry):
        with self.log.open('a') as f: f.write(json.dumps({'time':time.time(),**entry})+'\n')

    def accept(self,sock,peer):
        sock.settimeout(5)
        op,flags,ident,hello=message(sock)
        if (op,flags,ident,hello)!=(0,0,0,b'FitMeterIRBridge/1'):
            raise ValueError('Unexpected device greeting')
        sock.settimeout(100)
        with self.lock:
            if self.device:self.device.close()
            self.device=sock;self.peer=peer
            self.record({'event':'connected','peer':peer})
        print('3DS connected from',peer,flush=True)

    def rpc(self,req):
        op,data=encode_request(req)
        with self.lock:
            if not self.device:return {'ok':False,'online':False,'error':'3DS is not connected'}
            self.counter=(self.counter+1)&0xffffffff
            start=time.monotonic()
            try:
                self.record({'event':'request_started','op':req.get('op'),'request_id':self.counter,'payload_bytes':len(data),'tx_hex':req.get('hex') if op in (2,4) else None})
                self.device.sendall(HEADER.pack(b'FMB1',op,0,0,self.counter,len(data))+data)
                got_op,flags,ident,body=message(self.device)
                if (got_op,ident)!=(op,self.counter):raise ValueError('Response does not match request')
                out={'ok':not flags,'online':True,'elapsed_ms':round((time.monotonic()-start)*1000,2)}
                if flags:
                    if len(body)!=4:raise ValueError('Invalid IR error result')
                    out['error']='IR service returned 0x'+body.hex().upper()
                elif op in (1,9):out['device']=json.loads(body)
                elif op==18:out['recordings']=json.loads(body)
                elif op==14:out['log']=body.decode('utf-8',errors='replace')
                elif op in (15,17):out['plan']=decode_plan(body)
                else:out.update(hex=body.hex(),bytes=len(body))
                self.record({'request':req,'response':out});return out
            except (OSError,ValueError,ConnectionError) as e:
                self.device.close();self.device=None
                out={'ok':False,'online':False,'error':str(e)}
                self.record({'request':req,'response':out});return out

def handler(bridge):
    class Handler(BaseHTTPRequestHandler):
        def log_message(self,*args):pass
        def respond(self,obj,code=200):
            body=json.dumps(obj).encode();self.send_response(code)
            self.send_header('Content-Type','application/json');self.send_header('Content-Length',str(len(body)));self.end_headers();self.wfile.write(body)
        def do_GET(self):
            if self.path!='/status':return self.respond({'error':'Not found'},404)
            self.respond(bridge.rpc({'op':'status'}))
        def do_POST(self):
            if self.path!='/rpc':return self.respond({'error':'Not found'},404)
            if self.headers.get('Content-Type')!='application/json':return self.respond({'error':'JSON required'},415)
            if self.headers.get('Origin') not in (None,'http://127.0.0.1:33334','http://localhost:33334'):
                return self.respond({'error':'Origin not allowed'},403)
            try:
                length=int(self.headers.get('Content-Length','0'))
                if not 1<=length<=16384:raise ValueError('Invalid request size')
                request=json.loads(self.rfile.read(length))
                if not isinstance(request,dict):raise ValueError('JSON object required')
                self.respond(bridge.rpc(request))
            except (ValueError,TypeError) as e:self.respond({'ok':False,'error':str(e)},400)
    return Handler

def listen_devices(bridge,listener):
    while True:
        sock,peer=listener.accept()
        try:bridge.accept(sock,peer)
        except (OSError,ValueError,ConnectionError) as e:
            print('Rejected connection:',e,flush=True);sock.close()

def main():
    parser=argparse.ArgumentParser();parser.add_argument('--bind',default='10.0.0.123')
    parser.add_argument('--port',type=int,default=33333);parser.add_argument('--api-port',type=int,default=33334)
    parser.add_argument('--log',type=Path,default=Path('bridge-capture.jsonl'));args=parser.parse_args()
    args.log.parent.mkdir(parents=True,exist_ok=True)
    bridge=Bridge(args.log);listener=socket.socket();listener.setsockopt(socket.SOL_SOCKET,socket.SO_REUSEADDR,1)
    listener.bind((args.bind,args.port));listener.listen(2)
    threading.Thread(target=listen_devices,args=(bridge,listener),daemon=True).start()
    server=ThreadingHTTPServer(('127.0.0.1',args.api_port),handler(bridge))
    print(f'Waiting for 3DS on {args.bind}:{args.port}; local control API 127.0.0.1:{args.api_port}',flush=True)
    try:server.serve_forever()
    except KeyboardInterrupt:pass
    finally:
        server.server_close();listener.close()
        if bridge.device:bridge.device.close()
if __name__=='__main__':main()
