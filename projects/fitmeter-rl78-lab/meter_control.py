#!/usr/bin/env python3
"""Local virtual meter operations. Commits registration/reset only after readback.
No network, physical console, USB, or infrared hardware is accessed.
"""
import argparse,hashlib,json,os,shutil,subprocess,sys,tempfile,signal
from datetime import datetime
from pathlib import Path
from replay import ROOT
IDENTITY='112233445566778800'
def emit(event,**fields):print(json.dumps({'event':event,**fields}),flush=True)
def main():
    def interrupted(signum,_frame):raise SystemExit(128+signum)
    signal.signal(signal.SIGTERM,interrupted)
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('operation',choices=['pair','little-mac','reset','inspect','snapshot','restore','sync','import']);p.add_argument('--import-file',type=Path);p.add_argument('--image',type=Path,required=True);p.add_argument('--output',type=Path,required=True);a=p.parse_args()
    a.output.mkdir(parents=True,exist_ok=True);a.image.parent.mkdir(parents=True,exist_ok=True)
    if not a.image.exists():a.image.write_bytes(bytes([255])*65536)
    if a.image.stat().st_size!=65536:raise SystemExit('Virtual EEPROM must be 65536 bytes')
    snapshots=a.image.parent/'snapshots';snapshots.mkdir(exist_ok=True)
    stamp=datetime.now().strftime('%Y%m%d-%H%M%S-%f')
    custom=None;registration=None
    if a.operation=='little-mac':
        from recorded_registration import load_profile,DEFAULT_PROFILE
        registration=load_profile(DEFAULT_PROFILE)
    if a.operation=='import':
        from custom_data import load_import
        if not a.import_file:raise ValueError('Choose an import file')
        custom=load_import(a.import_file)
    def save_snapshot(dst):
        shutil.copy2(a.image,dst)
        for suffix in ('.rtc.json','.profile.json'):
            src=a.image.with_suffix(suffix)
            if src.exists():shutil.copy2(src,dst.with_suffix(suffix))
    if a.operation=='snapshot':
        dst=snapshots/(stamp+'.eeprom.bin');save_snapshot(dst);emit('control_complete',operation=a.operation,path=str(dst),passed=True);return
    if a.operation=='restore':
        files=sorted(snapshots.glob('*.eeprom.bin'))
        if not files:raise SystemExit('Save a snapshot before restoring')
        if files[-1].stat().st_size!=65536:raise SystemExit('Snapshot has invalid size')
        staging=a.image.with_suffix('.restore.tmp');shutil.copy2(files[-1],staging);os.replace(staging,a.image)
        for suffix in ('.rtc.json','.profile.json'):
            src=files[-1].with_suffix(suffix);dest=a.image.with_suffix(suffix)
            if src.exists():shutil.copy2(src,dest)
            else:dest.unlink(missing_ok=True)
        emit('snapshot_restored',path=str(files[-1]))
    before=a.image.read_bytes()
    # Keep the old image untouched on protocol failure or a failed readback.
    with tempfile.TemporaryDirectory(prefix='fitmeter-virtual-operation-') as td:
        stage=Path(td)/'stage.eeprom.bin';stage.write_bytes(before)
        def run(mode,label):
            target=Path(td)/(label+'.bin');out=a.output/label
            args=[sys.executable,'-u',str(ROOT/'bridge_replay.py'),'--stream-events','--mode',mode,'--eeprom-in',str(stage),'--eeprom-out',str(target),'--output',str(out)]
            if mode=='recorded-setup':args+=['--registration-manifest',str(DEFAULT_PROFILE)]
            if mode=='import':args+=['--import-manifest',str(a.import_file.resolve())]
            process=subprocess.Popen(args,stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True)
            try:
                for line in process.stdout:
                    obj=json.loads(line)
                    if 'event' in obj:print(line,end='',flush=True)
                code=process.wait(timeout=30);error=process.stderr.read()
                if code:raise RuntimeError(error or 'Firmware exchange failed')
            finally:
                if process.poll() is None:process.kill();process.wait()
            report=json.loads((out/'report.json').read_text())
            if not report['passed']:raise RuntimeError('Firmware replay report failed')
            shutil.copy2(target,stage);return report
        emit('control_started',operation=a.operation,virtual_only=True)
        old_identity=run('identity','identity-before')['operations'][0]['hex'] if a.operation=='sync' else None
        clock_report=None
        if a.operation=='pair':
            run('setup','game-setup');clock_report=run('sync','clock-sync')
        elif a.operation=='little-mac':
            run('recorded-setup','little-mac-registration')
            from recorded_registration import verify_profile
            events=list(map(json.loads,(a.output/'little-mac-registration/events.jsonl').read_text().splitlines()))
            registration_verification=verify_profile(stage,registration,events,a.output/'little-mac-native-readback.json')
            clock_report=run('sync','clock-sync')
        elif a.operation=='import':
            if 'eeprom' in custom:stage.write_bytes(custom['eeprom'])
            elif custom['banks']:
                run('import','portrait-import')
                from custom_data import verify_portraits
                checks=verify_portraits(stage,custom['banks']);emit('import_verified',checks=checks)
        elif a.operation=='sync':clock_report=run('sync','clock-sync')
        elif a.operation=='reset':run('wipe','native-reset')
        readback=run('identity','identity-readback');identity=readback['operations'][0]['hex']
        captured_identity=next(w['hex'] for w in registration['writes'] if w['command']==0x80) if registration else None
        expected=captured_identity[:16]+'00' if registration else IDENTITY if a.operation=='pair' else 'ff'*9 if a.operation=='reset' else identity
        if old_identity is not None and identity!=old_identity:raise RuntimeError('Clock sync changed identity')
        if identity!=expected:raise RuntimeError('Independent identity readback did not match')
        display_assets=False
        if identity!='ff'*9:
            if registration:display_assets=registration_verification['passed']
            else:
                from game_assets import verify_assets
                verification=verify_assets(stage,a.output/'asset-readback.json');display_assets=verification['passed']
            if a.operation=='pair' and not display_assets:raise RuntimeError('Game asset readback verification failed')
        if a.operation=='reset':
            data=stage.read_bytes()
            if data[:0xff80]!=bytes([255])*0xff80 or data[0xff80:]!=before[0xff80:]:raise RuntimeError('Native erase boundaries did not match')
        if a.operation not in ('inspect','restore'):
            save_snapshot(snapshots/(stamp+'-before-'+a.operation+'.eeprom.bin'))
            commit=a.image.with_suffix('.commit.tmp');commit.write_bytes(stage.read_bytes());os.replace(commit,a.image)
        if a.operation=='reset':a.image.with_suffix('.profile.json').unlink(missing_ok=True)
        if registration:
            profile_path=a.image.with_suffix('.profile.json')
            profile=json.loads(profile_path.read_text()) if profile_path.exists() else {}
            profile.update(custom_portrait=True,registration_profile='Little Mac',registration_manifest=str(DEFAULT_PROFILE))
            profile_path.write_text(json.dumps(profile,indent=2)+'\n')
            emit('captured_registration_complete',profile='Little Mac',portrait_banks=8,game_asset_fallback_banks=registration['game_asset_fallback_banks'],virtual_only=True)
        if custom:
            profile_path=a.image.with_suffix('.profile.json')
            profile=json.loads(profile_path.read_text()) if profile_path.exists() else {}
            if 'steps' in custom:profile['steps']=custom['steps']
            if custom['banks']:profile['custom_portrait']=True
            if 'eeprom' in custom:profile={}
            profile_path.write_text(json.dumps(profile,indent=2)+'\n')
            if 'clock' in custom:
                from rtc_runtime import save_clock
                save_clock(a.image.with_suffix('.rtc.json'),datetime.fromisoformat(custom['clock']),source='Custom virtual clock import')
            emit('custom_import_complete',portrait_banks=len(custom['banks']),steps=custom.get('steps'),simulation_only=True)
        if clock_report:
            from rtc_runtime import save_clock
            fields=list(bytes.fromhex(clock_report['operations'][-1]['hex']))[1:]
            clock=datetime(2000+fields[0],*fields[1:])
            save_clock(a.image.with_suffix('.rtc.json'),clock,source='Wii U command 81; native command 01 readback')
            emit('clock_synced',meter_time=clock.isoformat(),readback_verified=True)
        profile_path=a.image.with_suffix('.profile.json')
        profile=json.loads(profile_path.read_text()) if profile_path.exists() else {}
        if profile.get('custom_portrait') and identity!='ff'*9 and not registration:
            display_assets=all(c['passed'] for c in verification['checks'] if not c['label'].startswith('Mii'))
        report={'custom_portrait':bool(profile.get('custom_portrait')),'event':'control_complete','operation':a.operation,'identity':identity,'registration_identity_verified':identity!='ff'*9 and identity[-2:]=='00','registration_profile':profile.get('registration_profile'),'display_assets_initialized':display_assets,'mii_profile':profile.get('registration_profile','Custom portrait') if profile.get('custom_portrait') else 'Game-provided sample Mii','full_game_initialization_complete':False,'physical_hardware_used':False,'passed':True,'image_sha256':hashlib.sha256(a.image.read_bytes()).hexdigest()}
        (a.output/'control-report.json').write_text(json.dumps(report,indent=2)+'\n');print(json.dumps(report),flush=True)
if __name__=='__main__':main()
