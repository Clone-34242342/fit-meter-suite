#!/usr/bin/env python3
"""Real TCP/HTTP tests using a simulated 3DS; never transmits infrared."""
import json,socket,struct,tempfile,threading,unittest,urllib.request,zlib
from unittest.mock import patch
from pathlib import Path
from http.server import ThreadingHTTPServer
from bridge_host import Bridge,HEADER,encode_request,exact,handler,message,decode_plan
from bridge_client import deploy

class Tests(unittest.TestCase):
    def test_external_game_profile_messages(self):
        self.assertEqual(encode_request({'op':'emulator_source','source':'game','steps':123}), (47,b'\x01'+struct.pack('!IIi',123,101325,150)))
        self.assertEqual(encode_request({'op':'emulator_source','source':'system'}), (47,b'\x00'+struct.pack('!IIi',0,101325,150)))
        self.assertEqual(encode_request({'op':'game_save_begin','size':65536,'crc32':1234}), (46,struct.pack('!II',65536,1234)))
        for request in ({'op':'emulator_source','source':'unknown'},{'op':'emulator_source','steps':-1},{'op':'game_save_begin','size':0}):
            with self.assertRaises(ValueError):encode_request(request)

    def test_readonly_meter_sync_dump_api(self):
        self.assertEqual(encode_request({'op':'meter_sync'}),(48,struct.pack('!I',60000)))
        self.assertEqual(encode_request({'op':'dump_list','after':12}),(49,struct.pack('!I',12)))
        self.assertEqual(encode_request({'op':'dump_read','dump_id':3,'offset':4096}),(50,struct.pack('!II',3,4096)))
        for req in ({'op':'meter_sync','timeout_ms':0},{'op':'dump_list','after':1000000},{'op':'dump_read','dump_id':0},{'op':'dump_read','dump_id':1,'offset':300000}):
            with self.assertRaises(ValueError):encode_request(req)
        complete=decode_plan(struct.pack('!BBHII',15,0,0,12,0));self.assertTrue(complete['ok']);self.assertEqual(complete['stage'],'meter_sync_dump_complete')
        self.assertFalse(decode_plan(struct.pack('!BBHII',16,0,0,12,0))['ok'])

    def test_limits(self):
        self.assertEqual(encode_request({'op':'tx','hex':'a500'}),(2,b'\xa5\0'))
        self.assertEqual(encode_request({'op':'txrx','hex':'ff','timeout_ms':2,'max_bytes':3,'idle_ms':4}),(4,struct.pack('!III',2,3,4)+b'\xff'))
        for req in ({'op':'no'},{'op':'tx'},{'op':'rx','max_bytes':0},{'op':'rx','timeout_ms':20001},{'op':'tx','hex':'ff'*4097}):
            with self.assertRaises(ValueError):encode_request(req)
        self.assertEqual(len(encode_request({'op':'tx','hex':'00'*2048})[1]),2048)
        with self.assertRaises(ValueError):encode_request({'op':'tx','hex':'00'*2049})

    def test_tcp_and_http(self):
        with tempfile.TemporaryDirectory() as td:
            b=Bridge(Path(td)/'capture.jsonl')
            listener=socket.socket();listener.bind(('127.0.0.1',0));listener.listen(1)
            errors=[];requests=[]
            def device():
                try:
                    with socket.create_connection(listener.getsockname()) as sock:
                        hello=b'FitMeterIRBridge/1';greeting=HEADER.pack(b'FMB1',0,0,0,0,len(hello))+hello
                        for byte in greeting:sock.sendall(bytes([byte]))
                        for _ in range(4):
                            op,flags,ident,data=message(sock);requests.append((op,data))
                            if op==1:body=json.dumps({'version':1,'rx_active':True}).encode();error=0
                            elif op==4:body=bytes.fromhex('a50084010304ebf9');error=0
                            elif op==5:body=bytes.fromhex('e0e10fed');error=1
                            else:body=b'';error=0
                            response=HEADER.pack(b'FMB1',op,error,0,ident,len(body))+body
                            for i in range(0,len(response),3):sock.sendall(response[i:i+3])
                except Exception as e:errors.append(e)
            worker=threading.Thread(target=device);worker.start()
            sock,peer=listener.accept();b.accept(sock,peer);listener.close()
            api=ThreadingHTTPServer(('127.0.0.1',0),handler(b));thread=threading.Thread(target=api.serve_forever);thread.start()
            root='http://127.0.0.1:'+str(api.server_port)
            try:
                with urllib.request.urlopen(root+'/status') as r:self.assertTrue(json.load(r)['device']['rx_active'])
                req=urllib.request.Request(root+'/rpc',data=json.dumps({'op':'txrx','hex':'a5','timeout_ms':10}).encode(),headers={'Content-Type':'application/json'})
                with urllib.request.urlopen(req) as r:self.assertEqual(json.load(r)['hex'],'a50084010304ebf9')
                self.assertFalse(b.rpc({'op':'baud','value':255})['ok'])
                self.assertTrue(b.rpc({'op':'clear'})['ok'])
                worker.join(2);self.assertFalse(worker.is_alive());self.assertFalse(errors)
                self.assertEqual(requests[1][0],4);self.assertEqual(requests[1][1][-1:],b'\xa5')
                self.assertFalse(b.rpc({'op':'status'})['online'])
                records=[json.loads(line) for line in (Path(td)/'capture.jsonl').read_text().splitlines()]
                self.assertEqual(records[0]['event'],'connected');self.assertEqual(len(records),11)
            finally:api.shutdown();api.server_close();thread.join()

    def test_reject_bad_greeting(self):
        a,b=socket.socketpair()
        try:
            b.sendall(HEADER.pack(b'NOPE',0,0,0,0,0))
            with self.assertRaises(ValueError):message(a)
        finally:a.close();b.close()
    def test_update_transfer(self):
        data=b'3DSX'+bytes(range(256))*40
        with tempfile.TemporaryDirectory() as td:
            path=Path(td)/'app.3dsx';path.write_bytes(data);calls=[]
            def fake(op,**kwargs):calls.append((op,kwargs));return {'ok':True}
            with patch('bridge_client.rpc',fake):self.assertTrue(deploy(path)['ok'])
            self.assertEqual(calls[0][0],'update_begin');self.assertEqual(calls[0][1]['size'],len(data));self.assertEqual(calls[0][1]['crc32'],zlib.crc32(data))
            self.assertEqual(b''.join(bytes.fromhex(params['hex']) for op,params in calls if op=='update_chunk'),data)
            self.assertEqual(calls[-1][0],'update_commit')
            op,body=encode_request({'op':'update_begin','size':len(data),'crc32':zlib.crc32(data)})
            self.assertEqual((op,body),(11,struct.pack('!II',len(data),zlib.crc32(data))))
            self.assertEqual(len(encode_request({'op':'update_chunk','hex':'00'*4096})[1]),4096)
            for req in ({'op':'update_begin','size':0},{'op':'update_chunk','hex':''},{'op':'update_chunk','hex':'00'*4097}):
                with self.assertRaises(ValueError):encode_request(req)
            calls.clear()
            def fail_chunk(op,**kwargs):calls.append(op);return {'ok':op!='update_chunk'}
            with patch('bridge_client.rpc',fail_chunk):self.assertFalse(deploy(path)['ok'])
            self.assertNotIn('update_commit',calls)
    def test_sensor_diagnostic_is_fixed_and_separate(self):
        self.assertEqual(encode_request({'op':'sensor_debug','timeout_ms':90000}),(15,struct.pack('!IBBH',90000,4,0,256)))
        for field,value in (('target',3),('reads',[]),('hex','f0')):
            with self.assertRaises(ValueError):encode_request({'op':'sensor_debug',field:value})
        self.assertEqual(decode_plan(struct.pack('!BBHII',4,0,0,20,0))['stage'],'sensor_command_acknowledged')
        self.assertFalse(decode_plan(struct.pack('!BBHII',3,0,0,20,0))['ok'])
        raw=b'\xa5\x42';trace=struct.pack('!IBBH',2,2,0,len(raw))+raw
        result=decode_plan(struct.pack('!BBHII',1,0,len(trace),20,0)+trace)
        self.assertEqual(result['trace'][0]['direction'],'RAW_RX');self.assertEqual(result['trace'][0]['hex'],'a542')

    def test_passive_capture_has_no_commands(self):
        self.assertEqual(encode_request({'op':'sniff','timeout_ms':30000}),(15,struct.pack('!IBBH',30000,3,0,512)))
        for field,value in (('target',4),('reads',[]),('hex','a5')):
            with self.assertRaises(ValueError):encode_request({'op':'sniff',field:value})
        self.assertEqual(decode_plan(struct.pack('!BBHII',5,0,0,30000,0))['stage'],'capture_complete')

    def test_factory_reset_has_fixed_wii_u_role_and_no_read_steps(self):
        self.assertEqual(encode_request({'op':'factory_reset','timeout_ms':30000}),(15,struct.pack('!IBBH',30000,3,0,768)))
        for field,value in (('target',4),('reads',[]),('hex','ff')):
            with self.assertRaises(ValueError):encode_request({'op':'factory_reset',field:value})
        self.assertFalse(decode_plan(struct.pack('!BBHII',6,0,0,20,0))['ok'])
        self.assertEqual(decode_plan(struct.pack('!BBHII',7,0,0,20,0))['stage'],'reset_command_acknowledged')

    def test_local_plan(self):
        op,data=encode_request({'op':'plan','timeout_ms':20000,'target':3,'reads':[{'cmd':0,'size':9},{'cmd':1,'size':6}]})
        self.assertEqual(op,15);self.assertEqual(len(data),20)
        self.assertEqual(len(encode_request({'op':'plan','timeout_ms':90000,'reads':[]})[1]),8)
        self.assertEqual(data[:8],struct.pack('!IBBH',20000,3,2,0))
        self.assertEqual(data[8:],struct.pack('!BBHHBBHH',0,0,0,9,1,0,0,6))
        raw=bytes.fromhex('a50084010304ebf9');trace=struct.pack('!IBBH',12,0,0,len(raw))+raw
        read=struct.pack('!BBHI',0,0,0,9)+bytes(range(9))
        result=decode_plan(struct.pack('!BBHII',0,1,len(trace),24,0)+read+trace)
        self.assertTrue(result['ok']);self.assertEqual(result['reads'][0]['bytes'],9);self.assertEqual(result['trace'][0]['hex'],raw.hex())
        for request in ({'op':'plan','reads':[{'cmd':0x80,'size':9}]},{'op':'plan','timeout_ms':90001},{'op':'plan','target':5},{'op':'plan','reads':[{'cmd':0,'size':8193}]},{'op':'plan','reads':[{}]},{'op':'plan','reads':[{'cmd':0,'size':8192}]*3}):
            with self.assertRaises(ValueError):encode_request(request)
        for payload in (b'',bytes(12),struct.pack('!BBHII',0,0,8,0,0)):
            if payload==bytes(12):self.assertTrue(decode_plan(payload)['ok'])
            else:
                with self.assertRaises(ValueError):decode_plan(payload)
if __name__=='__main__':unittest.main()
