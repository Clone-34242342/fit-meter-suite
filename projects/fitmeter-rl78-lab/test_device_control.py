#!/usr/bin/env python3
"""Mock the RPC boundary to verify explicit 3DS plans without physical IR."""
import contextlib,io,json,sys,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
import device_control as device
class Tests(unittest.TestCase):
    def run_command(self,operation,online=True):
        calls=[]
        def rpc(op='status',**kw):
            calls.append((op,kw))
            if op=='status':return {'ok':online,'online':online,'device':{'app_version':'1.32','music_mode':False}}
            return {'ok':True,'log':'test checkpoint' if op=='log' else ''}
        with tempfile.TemporaryDirectory() as td,patch.object(device,'rpc',rpc),patch.object(device,'ensure_host',lambda:None),patch.object(sys,'argv',['device_control.py',operation,'--output',td]),contextlib.redirect_stdout(io.StringIO()) as output:
            try:device.main();code=0
            except SystemExit as e:code=e.code
            files=[p.name for p in Path(td).iterdir()]
            return code,calls,[json.loads(l) for l in output.getvalue().splitlines()],files
    def test_status_does_not_start_ir(self):
        code,calls,events,_=self.run_command('status',False);self.assertEqual(code,0);self.assertEqual([c[0] for c in calls],['status'])
    def test_offline_refuses_ir(self):
        code,calls,events,_=self.run_command('sensor_debug',False);self.assertEqual(code,1);self.assertEqual([c[0] for c in calls],['status']);self.assertEqual(events[-1]['event'],'device_error')
    def test_buffered_identity_and_wireless_logs(self):
        code,calls,events,files=self.run_command('identity');self.assertEqual(code,0)
        self.assertEqual([c[0] for c in calls],['status','plan','log','last_plan','status']);self.assertEqual(calls[1][1]['timeout_ms'],30000)
        self.assertIn('checkpoints.txt',files);self.assertEqual([e['active'] for e in events if e['event']=='device_window'],[True,False])
    def test_handshake_only_has_no_application_commands(self):
        code,calls,_,_=self.run_command('handshake');self.assertEqual(code,0)
        self.assertEqual(calls[1][0],'plan');self.assertEqual(calls[1][1]['target'],4);self.assertEqual(calls[1][1]['reads'],[])
        self.assertNotIn('sensor_debug',[c[0] for c in calls])
    def test_buffered_debug_only_when_requested(self):
        code,calls,_,_=self.run_command('sensor_debug');self.assertEqual(code,0);self.assertEqual(calls[1][0],'sensor_debug')
    def test_netloader_update_is_explicit_and_uses_known_console(self):
        from types import SimpleNamespace
        with patch.object(device.subprocess,'run',return_value=SimpleNamespace(returncode=0,stdout='mock sent',stderr='')) as transfer:
            code,calls,events,_=self.run_command('update',False)
        self.assertEqual(code,0);self.assertEqual(transfer.call_count,1);self.assertIn('10.0.0.78',transfer.call_args.args[0]);self.assertEqual([c[0] for c in calls],['status'])
if __name__=='__main__':unittest.main()
