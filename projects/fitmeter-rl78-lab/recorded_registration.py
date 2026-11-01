"""Extract a local personal profile from CRC-valid GamePad registration packets.
Only virtual-meter operations consume this manifest. No network or physical IR.
"""
import argparse,hashlib,json,sys,subprocess,os
from pathlib import Path
from replay import ROOT,DEFAULT_FIRMWARE
def default_profile():
    if os.environ.get('FITMETER_REGISTRATION_PROFILE'):return Path(os.environ['FITMETER_REGISTRATION_PROFILE'])
    try:
        cfg=Path(os.environ.get('XDG_CONFIG_HOME',Path.home()/'.config'))/'fitmeter-suite/config.json'
        value=json.loads(cfg.read_text()).get('registration_profile')
        if value:return Path(value)
    except (OSError,ValueError):pass
    return ROOT/'assets/little-mac/registration.json'
DEFAULT_PROFILE=default_profile()
LENGTHS={0x80:9,0x81:6,0x83:400,0x84:102,0x85:15}
def load_profile(path=DEFAULT_PROFILE):
    path=Path(path)
    if not path.is_file():raise ValueError('Choose your saved Mii registration.json profile. Personal captures are stored locally and are not bundled with the public app.')
    obj=json.loads(path.read_text())
    if obj.get('format')!='fitmeter-registration-v1':raise ValueError('Unknown registration profile')
    seen=set()
    for w in obj['writes']:
        cmd=w['command'];bank=w['bank'];data=bytes.fromhex(w['hex']);key=(cmd,bank)
        if key in seen or cmd not in (0x80,0x81,0x82,0x83,0x84,0x85):raise ValueError('Invalid/duplicate registration write')
        if bank<0 or bank> (51 if cmd==0x82 else 7 if cmd==0x83 else 0):raise ValueError('Invalid bank')
        if cmd in LENGTHS and len(data)!=LENGTHS[cmd]:raise ValueError('Wrong data length')
        if not 1<=len(data)<=4096 or hashlib.sha256(data).hexdigest()!=w['sha256']:raise ValueError('Profile data checksum mismatch')
        seen.add(key)
    required={(0x82,i) for i in range(52)}|{(0x83,i) for i in range(8)}|{(cmd,0) for cmd in (0x80,0x81,0x84,0x85)}
    if seen!=required:raise ValueError('Incomplete registration profile')
    return obj

def extract(capture,output=DEFAULT_PROFILE.parent):
    from game_assets import extract as game_assets
    sys.path.insert(0,str(ROOT.parent/'fitmeter-ir-bridge/computer'))
    from analyze_recordings import analyze
    capture=Path(capture);output=Path(output);output.mkdir(parents=True,exist_ok=True)
    analysis=analyze(capture.read_bytes());game={(w['command'],w['bank']):w for w in game_assets()['banks']}
    operations=[];current=None
    for f in analysis['frames']:
        p=bytes.fromhex(f['payload'])
        if not f['control'] and p[0]==0xf4:
            if current:operations.append(current)
            current={'command':p[1],'bank':int.from_bytes(p[2:],'big'),'parts':[],'complete':False,'frame_hex':[]}
        elif current and not f['control'] and p[0] in (0xf0,0xf1):
            if current['complete']:raise ValueError('Ambiguous duplicate data after final segment')
            data=bytes(x^0xaa for x in p[1:])
            if p[0]==0xf0 and len(data)!=509:raise ValueError('Unexpected nonfinal segment size')
            current['parts'].append(data);current['frame_hex'].append(f['hex']);current['complete']=p[0]==0xf1
    if current:operations.append(current)
    writes=[]
    for op in operations:
        if op['command']<0x80:continue
        cmd,bank=op['command'],op['bank'];data=b''.join(op['parts']);source='CRC-valid GamePad capture';extra={}
        if not op['complete']:
            if cmd!=0x82:raise ValueError('Missing personal data; never synthesize it')
            asset=game[(cmd,bank)];expected=bytes.fromhex(asset['hex'])
            if not expected.startswith(data):raise ValueError('Captured prefix disagrees with the game asset')
            data=expected;source='Original game asset (capture missing/incomplete)';extra={'source_asset':asset['filename'],'captured_prefix_bytes':sum(map(len,op['parts']))}
        digest=hashlib.sha256(data).hexdigest();name=f'{cmd:02x}_{bank:02x}.bin';(output/name).write_bytes(data)
        writes.append({'command':cmd,'bank':bank,'hex':data.hex(),'bytes':len(data),'sha256':digest,'file':name,'source':source,'captured_frame_count':len(op['frame_hex']),**extra})
    obj={'format':'fitmeter-registration-v1','display_name':'Little Mac','capture_file':str(capture.resolve()),'capture_sha256':hashlib.sha256(capture.read_bytes()).hexdigest(),'personal_data_complete':True,'game_asset_fallback_banks':[w['bank'] for w in writes if w['source'].startswith('Original')],'writes':writes}
    path=output/'registration.json';path.write_text(json.dumps(obj,indent=2)+'\n');load_profile(path)
    render_portraits(obj,output/'mii-frames.png')
    return obj

def render_portraits(profile,path):
    from PIL import Image,ImageDraw
    canvas=Image.new('RGB',(520,300),'#dce2cb');draw=ImageDraw.Draw(canvas)
    for w in profile['writes']:
        if w['command']!=0x83:continue
        data=bytes.fromhex(w['hex']);image=Image.new('L',(40,40))
        for y in range(40):
            for x in range(40):
                a=(y//8)*80+x*2;level=((data[a]>>(y%8))&1)+2*((data[a+1]>>(y%8))&1);image.putpixel((x,y),255-level*85)
        i=w['bank'];x=(i%4)*130+5;y=(i//4)*150+5;canvas.paste(image.resize((120,120),Image.Resampling.NEAREST),(x,y));draw.text((x,y+124),f'Mii frame {i}',fill='black')
    canvas.save(path)

def verify_profile(image,profile,events,output):
    from custom_data import verify_portraits
    portraits=verify_portraits(image,[w for w in profile['writes'] if w['command']==0x83],active=True)
    # A localization bank contains several native records; personal/identity
    # writes and finalization do too. Check each final record, not bank==record.
    records={e['record']:e for e in events if e.get('event')=='native_record_write' and e.get('mode')==0 and e.get('hex')}
    if not records:raise RuntimeError('No native record data was captured')
    checks=[]
    for record,event in sorted(records.items()):
        run=subprocess.run([str(ROOT/'fitmeter-lab'),'--firmware',str(DEFAULT_FIRMWARE),'--scenario','record','--subcommand',str(record),'--eeprom-in',str(image)],capture_output=True,text=True,check=True)
        actual=next(e['hex'] for e in map(json.loads,run.stdout.splitlines()) if e.get('event')=='native_record_readback')
        checks.append({'record':record,'bytes':len(bytes.fromhex(actual)),'passed':actual==event['hex'],'scope':'runtime history, not captured profile' if record in (208,210) else 'profile and initialization record'})
    report={'passed':all(c['passed'] for c in checks if c['record'] not in (208,210)),'runtime_history_excluded_from_literal_comparison':[208,210],'portrait_checks':portraits,'checks':checks,'method':'Native record write buffers compared with independent native EEPROM record reads; all eight Mii banks also checked against capture'}
    Path(output).write_text(json.dumps(report,indent=2)+'\n')
    if not report['passed']:raise RuntimeError('Captured registration failed native data readback')
    return report
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('capture',type=Path);p.add_argument('--output',type=Path,default=DEFAULT_PROFILE.parent);a=p.parse_args();obj=extract(a.capture,a.output);print(json.dumps({'writes':len(obj['writes']),'restored_game_banks':obj['game_asset_fallback_banks'],'profile':str(a.output/'registration.json')}))
