#!/usr/bin/env python3
"""Explicit computer commands for the real 3DS bridge; performs only explicitly selected real-meter operations.
IR plans run on the 3DS. The model is not consulted during timing-critical exchanges.
"""
import argparse,json,sys,subprocess,urllib.request,shutil
from datetime import datetime
from pathlib import Path
ROOT=Path(__file__).resolve().parent
COMPUTER=ROOT.parent/'fitmeter-ir-bridge/computer'
sys.path.insert(0,str(COMPUTER))
from bridge_client import rpc,deploy
from music_runtime import ensure_host

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('operation',choices=['status','identity','handshake','sensor_debug','factory_debug','factory_reset','pair','little-mac','sync','logs','update','music_off']);p.add_argument('--output',type=Path,required=True);p.add_argument('--api',default='http://127.0.0.1:33334');p.add_argument('--address',default='10.0.0.78');a=p.parse_args();a.output.mkdir(parents=True,exist_ok=True)
    def emit(event,**fields):print(json.dumps({'event':event,**fields}),flush=True)
    try:
        if a.api=='http://127.0.0.1:33334':ensure_host()
        before=rpc('status',api=a.api);emit('device_status',result=before)
        if a.operation=='status':return
        if a.operation=='update' and not (before.get('ok') and before.get('online')):
            link=Path(shutil.which('3dslink') or str(ROOT.parent.parent/'work/sdk/root/opt/devkitpro/tools/bin/3dslink'));app=ROOT.parent/'fitmeter-ir-bridge/3ds/fitmeterbridge.3dsx'
            if not link.exists():raise RuntimeError('3dslink tool not found; open the bridge app to use its Wi-Fi updater.')
            emit('device_update',message='Sending the compiled bridge app to Homebrew Launcher netloader at '+a.address)
            result=subprocess.run([str(link),'-a',a.address,'-r','2',str(app)],capture_output=True,text=True,timeout=25)
            if result.returncode:raise RuntimeError('Netloader did not accept the app. Start 3DSlink/netloader on the 3DS. '+result.stdout+result.stderr)
            emit('device_result',result={'ok':True,'transport':'3dslink','output':result.stdout});return
        if not before.get('ok') or not before.get('online'):raise RuntimeError('3DS bridge is offline. Open Fit Meter Bridge on the 3DS; this PC listens on port 33333.')
        if a.operation in ('identity','handshake','sensor_debug','factory_debug','factory_reset','pair','little-mac','sync'):
            if before.get('device',{}).get('music_mode'):raise RuntimeError('Stop continuous 3DS music before starting an IR test.')
            emulation=rpc('emulator_status',api=a.api)
            if emulation.get('ok') and emulation.get('device',{}).get('active'):
                if emulation['device'].get('ir_realtime'):raise RuntimeError('The emulator is in an IR exchange. Wait for it to finish before physical-meter control.')
                stopped=rpc('emulator_mode',api=a.api,enabled=False)
                if not stopped.get('ok'):raise RuntimeError('Could not stop and save the virtual meter before physical-meter control.')
                emit('virtual_meter_saved_for_physical_control',result=stopped)
            prepared_crc=None
            if a.operation in ('pair','little-mac','sync'):
                version=tuple(map(int,before.get('device',{}).get('app_version','1.0').split('.')))
                if version<(1,33):raise RuntimeError('Update the bridge to 1.33 before physical pairing/clock operations')
                from operation_plan import prepare,upload
                body=prepare(a.operation);prepared_crc=upload(body,api=a.api)
                emit('device_operation_buffered',bytes=len(body),operation=a.operation)
            emit('device_window',active=True,timeout_ms=60000 if prepared_crc is not None else 30000,message='3DS plan active: align IR windows and press Fit Meter Retry when the 3DS turns green.')
            try:
                if prepared_crc is not None:result=rpc('operation_run',api=a.api,timeout_ms=60000,crc32=prepared_crc)
                elif a.operation=='factory_debug':result=rpc('factory_debug',api=a.api,timeout_ms=30000)
                elif a.operation=='factory_reset':result=rpc('factory_reset',api=a.api,timeout_ms=30000)
                elif a.operation=='handshake':result=rpc('plan',api=a.api,timeout_ms=30000,target=4,reads=[])
                else:result=rpc(('handshake_probe' if tuple(map(int,before.get('device',{}).get('app_version','1.0').split('.')))>=(1,33) else 'plan') if a.operation=='identity' else 'sensor_debug',api=a.api,timeout_ms=30000)
                # Registration finalization/UI remains a separate physical observation.
                (a.output/'result.json').write_text(json.dumps(result,indent=2)+'\n')
                from analyze_attempt import analyze
                analysis=analyze(result,a.operation);(a.output/'analysis.json').write_text(json.dumps(analysis,indent=2)+'\n')
                emit('device_result',result=result,analysis=analysis)
            finally:emit('device_window',active=False)
        elif a.operation=='music_off':emit('device_result',result=rpc('music',api=a.api,enabled=False))
        elif a.operation=='update':
            app=ROOT.parent/'fitmeter-ir-bridge/3ds/fitmeterbridge.3dsx'
            emit('device_result',result=deploy(app,api=a.api))
        # Save wirelessly retrieved checkpoints and raw plans after each command.
        for op in ('log','last_plan','status'):
            result=rpc(op,api=a.api);(a.output/(op+'.json')).write_text(json.dumps(result,indent=2)+'\n')
            if op=='log' and result.get('log'):(a.output/'checkpoints.txt').write_text(result['log'])
        emit('device_saved',path=str(a.output))
    except Exception as error:
        (a.output/'error.json').write_text(json.dumps({'operation':a.operation,'error':str(error),'at':datetime.now().isoformat()},indent=2)+'\n')
        emit('device_error',message=str(error));raise SystemExit(1)
if __name__=='__main__':main()
