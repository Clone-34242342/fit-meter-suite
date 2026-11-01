"""Validate virtual meter imports. PNGs become native 40x40 two-plane banks."""
import json
from pathlib import Path
from datetime import datetime
MII_RECORDS=[0,1,6,7,4,5,2,3]
def portrait(path):
    path=Path(path)
    if path.suffix.lower()=='.png':
        from PIL import Image
        with Image.open(path) as image:
            if image.size!=(40,40):raise ValueError('Portrait PNG must be exactly 40 × 40 pixels')
            # Transparency is composited onto the light LCD background.
            rgba=image.convert('RGBA');base=Image.new('RGBA',image.size,'white');base.alpha_composite(rgba);gray=base.convert('L')
            out=bytearray(400)
            for y in range(40):
                for x in range(40):
                    level=3-round(gray.getpixel((x,y))*3/255);a=(y//8)*80+x*2
                    out[a]|=(level&1)<<(y%8);out[a+1]|=((level>>1)&1)<<(y%8)
            return bytes(out)
    data=path.read_bytes()
    if len(data)!=400:raise ValueError('Raw portrait must contain exactly 400 bytes')
    return data

def load_import(path):
    path=Path(path).resolve();result={'banks':[]}
    if path.suffix.lower()!='.json':
        if path.suffix.lower()!='.png' and path.stat().st_size==65536:
            result['eeprom']=path.read_bytes();return result
        data=portrait(path);result['banks']=[{'command':0x83,'bank':i,'hex':data.hex()} for i in range(8)];return result
    obj=json.loads(path.read_text())
    if obj.get('format')!='fitmeter-custom-v1':raise ValueError('Expected format: fitmeter-custom-v1')
    unknown=set(obj)-{'format','mii_frames','steps','clock'}
    if unknown:raise ValueError('Unknown fields: '+', '.join(sorted(unknown)))
    if 'mii_frames' in obj:
        frames=obj['mii_frames']
        if not isinstance(frames,list) or len(frames) not in (1,8):raise ValueError('mii_frames must contain one or eight file paths')
        frames=[portrait(path.parent/f) for f in frames]
        if len(frames)==1:frames*=8
        result['banks']=[{'command':0x83,'bank':i,'hex':data.hex()} for i,data in enumerate(frames)]
    if 'steps' in obj:
        count=obj['steps']
        if type(count)!=int or not 0<=count<=65529:raise ValueError('steps must be an integer from 0 to 65529 (native detector maximum)')
        result['steps']=count
    if 'clock' in obj:
        clock=datetime.fromisoformat(obj['clock'])
        if clock.tzinfo is not None or not 2000<=clock.year<=2099:raise ValueError('clock needs local time in 2000..2099, without a timezone suffix')
        result['clock']=clock.isoformat(timespec='seconds')
    if len(result)==1 and not result['banks']:raise ValueError('Import contains no data')
    return result

def verify_portraits(image,banks,binary=None,*,active=False):
    import subprocess
    from replay import ROOT,DEFAULT_FIRMWARE
    binary=binary or ROOT/'fitmeter-lab';checks=[]
    flag=0 if Path(image).read_bytes()[0xfc53]==0 else 255
    base=(0 if flag==255 else 127) if active else (127 if flag==255 else 0)
    for bank in banks:
        record=base+MII_RECORDS[bank['bank']]
        p=subprocess.run([str(binary),'--firmware',str(DEFAULT_FIRMWARE),'--scenario','record','--subcommand',str(record),'--eeprom-in',str(image)],capture_output=True,text=True,check=True,timeout=10)
        actual=next(e['hex'] for e in map(json.loads,p.stdout.splitlines()) if e.get('event')=='native_record_readback')
        checks.append({'bank':bank['bank'],'record':record,'passed':actual==bank['hex']})
    if not all(c['passed'] for c in checks):raise RuntimeError('Imported portrait failed native EEPROM readback')
    return checks
