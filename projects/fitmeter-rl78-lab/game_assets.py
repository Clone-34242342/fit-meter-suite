#!/usr/bin/env python3
"""Extract genuine game SAMU banks with strict jCMP/jARC bounds checks."""
import argparse,hashlib,json,struct,zlib
from pathlib import Path
ROOT=Path(__file__).resolve().parent
DEFAULT_GAME=Path(__import__("os").environ.get("FITMETER_GAME", 'WiiFitU-game'))
def archive(path):
    raw=Path(path).read_bytes()
    if raw[:4]!=b'jCMP' or len(raw)<20:raise ValueError('Expected jCMP wrapper')
    data=zlib.decompress(raw[20:])
    if len(data)!=int.from_bytes(raw[16:20],'big') or data[:4]!=b'jARC' or len(data)!=int.from_bytes(data[4:8],'big'):raise ValueError('Archive size/magic mismatch')
    count=int.from_bytes(data[12:16],'big')
    if count>1024 or 16+count*16>len(data):raise ValueError('Invalid directory')
    files={}
    for i in range(count):
        offset,size,name,_hash=struct.unpack_from('>4I',data,16+i*16)
        if offset+size>len(data) or name>=len(data):raise ValueError('Out-of-bounds archive entry')
        end=data.index(0,name);filename=data[name:end].decode('ascii')
        if '/' in filename or '\\' in filename or filename in files:raise ValueError('Invalid/duplicate filename')
        files[filename]=data[offset:offset+size]
    return files

def extract(game=DEFAULT_GAME,output=ROOT/'assets/game-setup'):
    game=Path(game);output=Path(output);output.mkdir(parents=True,exist_ok=True)
    base=game/'content';banks={};sources=[]
    inputs=[base/'samu/samu_common_dat.jarc',base/'samu/samu_sound_dat.jarc',base/'samu/us-en/localize/samu_init_dat.jarc']
    for path in inputs:
        files=archive(path);sources.append({'path':str(path),'sha256':hashlib.sha256(path.read_bytes()).hexdigest()})
        for name,data in files.items():
            command,bank=name.removesuffix('.dat').split('_');key=(int(command,16),int(bank,16))
            if key in banks:raise ValueError('Unexpected overlapping setup bank')
            banks[key]={'command':key[0],'bank':key[1],'hex':data.hex(),'source':str(path),'filename':name,'sha256':hashlib.sha256(data).hexdigest()}
    if {bank for cmd,bank in banks if cmd==0x82}!=set(range(52)):raise ValueError('Expected complete banks 00..33')
    path=base/'debug/samu_debug_dat.jarc';files=archive(path);sources.append({'path':str(path),'sha256':hashlib.sha256(path.read_bytes()).hexdigest()})
    for bank in range(8):
        name=f'83_{bank:X}.dat';data=files[name]
        if len(data)!=400:raise ValueError('Expected 40x40 two-plane Mii bitmap')
        banks[(0x83,bank)]={'command':0x83,'bank':bank,'hex':data.hex(),'source':str(path),'filename':name,'sha256':hashlib.sha256(data).hexdigest()}
    # The shipped debugger uses placeholder FFLStoreData. Preserve its provenance;
    # the portrait banks above are genuine sample Mii images, not a personal Mii.
    data=files['84_0.dat'];banks[(0x84,0)]={'command':0x84,'bank':0,'hex':data.hex(),'source':str(path),'filename':'84_0.dat','sha256':hashlib.sha256(data).hexdigest()}
    result={'locale':'US English','sources':sources,'mii':'Game-provided debug sample Mii; personal Mii unavailable in game content','mii_metadata':'Game debug placeholder, not valid personal FFLStoreData','banks':[banks[k] for k in sorted(banks)]}
    (output/'setup-assets.json').write_text(json.dumps(result,indent=2)+'\n');return result
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--game',type=Path,default=DEFAULT_GAME);p.add_argument('--output',type=Path,default=ROOT/'assets/game-setup');a=p.parse_args();r=extract(a.game,a.output);print(json.dumps({'banks':len(r['banks']),'locale':r['locale'],'mii':r['mii']}))

def verify_assets(image,output=None,binary=ROOT/'fitmeter-lab'):
    import subprocess
    from replay import DEFAULT_FIRMWARE
    assets=extract();by_key={(e['command'],e['bank']):bytes.fromhex(e['hex']) for e in assets['banks']}
    # Native firmware permutes Mii banks: 0,1,6,7,4,5,2,3.
    records=[(record,by_key[(0x83,bank)],f'Mii bank {bank}') for bank,record in enumerate([0,1,6,7,4,5,2,3])]
    records += [(82,by_key[(0x82,0x12)],'Connecting text'),(91,by_key[(0x82,0x17)],'Registered text'),(46,by_key[(0x82,0x0b)],'Settings header')]
    checks=[]
    for record,expected,label in records:
        p=subprocess.run([str(binary),'--firmware',str(DEFAULT_FIRMWARE),'--scenario','record','--subcommand',str(record),'--eeprom-in',str(image)],capture_output=True,text=True,check=True,timeout=10)
        event=next(e for e in map(json.loads,p.stdout.splitlines()) if e.get('event')=='native_record_readback')
        actual=bytes.fromhex(event['hex']);check={'record':record,'label':label,'bytes':len(actual),'passed':actual==expected,'sha256':hashlib.sha256(actual).hexdigest()};checks.append(check)
    report={'passed':all(c['passed'] for c in checks),'checks':checks,'sample_mii_from_game':True,'personal_mii':False}
    if output:Path(output).write_text(json.dumps(report,indent=2)+'\n')
    return report
