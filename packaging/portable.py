#!/usr/bin/env python3
"""Relocatable AppImage entry, local file selection, and isolated persistent state."""
import os,sys,json,hashlib,subprocess,shutil
from pathlib import Path
BASE=Path(__file__).resolve().parent
PROJECTS=BASE/'projects'
CONFIG=Path(os.environ.get('XDG_CONFIG_HOME',Path.home()/'.config'))/'fitmeter-suite/config.json'
DATA=Path(os.environ.get('XDG_DATA_HOME',Path.home()/'.local/share'))/'fitmeter-suite'
def main():
 mode=sys.argv[1];args=sys.argv[2:]
 if '--self-test' in args:
  import ssl,sqlite3,ctypes,numpy,PIL
  from PyQt5 import QtCore,QtGui,QtWidgets,QtMultimedia
  for file in ['fitmeter-rl78-lab/fitmeter-lab','fitmeter-ir-bridge/3ds/fitmeterbridge.3dsx','fitmeter-research/3ds/fitmeterlab.3dsx','sm64-fitmeter/runtime/sm64-fitmeter']:
   if not (PROJECTS/file).is_file():raise RuntimeError('Missing '+file)
  ctypes.CDLL(str(BASE/'native/protocol.so'));ctypes.CDLL(str(BASE/'native/production-uart.so'))
  print(json.dumps({'passed':True,'mode':mode,'python':sys.version.split()[0],'qt':QtCore.QT_VERSION_STR,'native_libraries_loaded':True,'firmware_bundled':False}));return
 from PyQt5.QtWidgets import QApplication,QFileDialog,QMessageBox
 app=QApplication(sys.argv[:1]);app.setApplicationName('Fit Meter Suite')
 try:config=json.loads(CONFIG.read_text())
 except (OSError,ValueError):config={}
 def choose(key,title,directory=False):
  value=os.environ.get({'firmware':'FITMETER_FIRMWARE','game':'FITMETER_GAME','rom':'SM64_ROM','music':'FITMETER_MUSIC_LIBRARY'}[key]) or config.get(key,'')
  if not value or not (Path(value).is_dir() if directory else Path(value).is_file()):
   value=QFileDialog.getExistingDirectory(None,title,str(Path.home())) if directory else QFileDialog.getOpenFileName(None,title,str(Path.home()))[0]
   if not value:raise SystemExit(0)
  config[key]=str(Path(value).resolve());CONFIG.parent.mkdir(parents=True,exist_ok=True);CONFIG.write_text(json.dumps(config,indent=2)+'\n');return config[key]
 try:
  os.environ['FITMETER_PROTOCOL_LIBRARY']=str(BASE/'native/protocol.so');os.environ['FITMETER_UART_LIBRARY']=str(BASE/'native/production-uart.so')
  if mode in ('emulator','mario'):
   firmware=choose('firmware','Select your Fit Meter (World).bin firmware')
   if hashlib.sha256(Path(firmware).read_bytes()).hexdigest()!='8d8f0301acec2d6fdd254f5bb23d8830e70710709cb8217e6f075388c0e897b6':raise ValueError('Unsupported firmware. This build requires the documented 64 KiB Fit Meter World image.')
   os.environ['FITMETER_FIRMWARE']=firmware
   os.environ['FITMETER_GAME']=choose('game','Select your extracted Wii Fit U game folder (contains content)',True)
   if not (Path(os.environ['FITMETER_GAME'])/'content/samu').is_dir():raise ValueError('The selected game folder has no content/samu directory.')
  if mode=='emulator':
   script=PROJECTS/'fitmeter-rl78-lab/emulator_window.py';state=Path(config.get('emulator_state',str(DATA/'emulator')))
   command=[sys.executable,str(script),'--state-dir',str(state),*args]
  elif mode=='music':
   os.environ['FITMETER_MUSIC_LIBRARY']=choose('music','Select your FLAC music folder',True)
   command=[sys.executable,str(PROJECTS/'fitmeter-ir-bridge/computer/music_desktop.py'),*args]
  elif mode=='mario':
   rom=choose('rom','Select your US Super Mario 64 ROM');os.environ['SM64_ROM']=rom
   if hashlib.md5(Path(rom).read_bytes()).hexdigest()!='20b854b239203baf6c961b850a4a51a2':raise ValueError('Expected the original US Super Mario 64 ROM in z64 byte order.')
   # Initialize game text/sample portrait via the original firmware, using local assets.
   seed=PROJECTS/'sm64-fitmeter/assets/initial-meter.eeprom.bin'
   if not seed.exists():
    seed.parent.mkdir(parents=True,exist_ok=True)
    subprocess.run([sys.executable,str(PROJECTS/'fitmeter-rl78-lab/meter_control.py'),'pair','--image',str(seed),'--output',str(DATA/'seed-initialization')],check=True,stdout=subprocess.DEVNULL)
    portrait=PROJECTS/'sm64-fitmeter/assets/mario-portrait/import.json'
    subprocess.run([sys.executable,str(PROJECTS/'fitmeter-rl78-lab/meter_control.py'),'import','--image',str(seed),'--import-file',str(portrait),'--output',str(DATA/'portrait-initialization')],check=True,stdout=subprocess.DEVNULL)
   state=config.get('mario_state',str(Path.home()/'.local/share/sm64-fitmeter'))
   command=[sys.executable,str(PROJECTS/'sm64-fitmeter/launch.py'),'--state-dir',state,*args]
  else:raise ValueError('Unknown app')
 except (ValueError,OSError,subprocess.CalledProcessError) as error:
  QMessageBox.critical(None,'Fit Meter Suite',str(error));raise SystemExit(1)
 # The app and detached helpers execute from writable cache; no FUSE mount lifetime dependency.
 del app
 os.execv(command[0],command)
if __name__=='__main__':main()
