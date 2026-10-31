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
 def save_config():
  CONFIG.parent.mkdir(parents=True,exist_ok=True);CONFIG.write_text(json.dumps(config,indent=2)+'\n')
 def validate(key,value):
  path=Path(value)
  if key in ('game','music'):
   if not path.is_dir():return 'Choose a folder, not a file.'
   if key=='game' and not (path/'content/samu').is_dir():return 'Choose the extracted Wii Fit U folder containing content/samu.'
  else:
   if not path.is_file():return 'That file is missing. Please select it again.'
   if key=='firmware':
    if path.stat().st_size!=65536:return 'This step needs Fit Meter (World).bin: a 64 KiB (65,536-byte) pedometer firmware file. It is NOT asking for the Mario 64 ROM. Please choose the firmware file now.'
    if hashlib.sha256(path.read_bytes()).hexdigest()!='8d8f0301acec2d6fdd254f5bb23d8830e70710709cb8217e6f075388c0e897b6':return 'This is not the supported Fit Meter World firmware. Please choose the documented 64 KiB Fit Meter (World).bin.'
   elif key=='rom':
    if path.stat().st_size!=8388608 or hashlib.md5(path.read_bytes()).hexdigest()!='20b854b239203baf6c961b850a4a51a2':return 'This step needs the original US Super Mario 64 ROM: 8 MiB, in z64 byte order. Please select the Mario ROM, not the Fit Meter firmware.'
  return None
 def choose(key,title,directory=False):
  env_key={'firmware':'FITMETER_FIRMWARE','game':'FITMETER_GAME','rom':'SM64_ROM','music':'FITMETER_MUSIC_LIBRARY'}[key]
  value=os.environ.get(env_key) or config.get(key,'')
  if value:
   error=validate(key,value)
   if not error:return str(Path(value).resolve())
   # An old invalid choice must not trap the next launch in an error loop.
   config.pop(key,None);os.environ.pop(env_key,None);save_config()
   QMessageBox.warning(None,'Select the correct '+('Fit Meter firmware' if key=='firmware' else 'file or folder'),error)
  if key=='firmware' and not value:
   QMessageBox.information(None,'Step 1: Fit Meter firmware','First select Fit Meter (World).bin, the 64 KiB pedometer firmware. This is NOT the Mario 64 ROM. The Mario app will ask for the separate 8 MiB US Mario ROM next. No full Wii Fit U dump is needed for Mario.')
  filters={'firmware':'Fit Meter firmware (*.bin);;All files (*)','rom':'US Mario 64 ROM (*.z64);;All files (*)'}
  while True:
   value=QFileDialog.getExistingDirectory(None,title,str(Path.home())) if directory else QFileDialog.getOpenFileName(None,title,str(Path.home()),filters.get(key,'All files (*)'))[0]
   if not value:raise SystemExit(0)
   error=validate(key,value)
   if error:QMessageBox.warning(None,'Wrong file for this step',error);continue
   config[key]=str(Path(value).resolve());save_config();return config[key]
 try:
  os.environ['FITMETER_PROTOCOL_LIBRARY']=str(BASE/'native/protocol.so');os.environ['FITMETER_UART_LIBRARY']=str(BASE/'native/production-uart.so')
  if mode in ('emulator','mario'):
   firmware=choose('firmware','Step 1: Fit Meter firmware — Fit Meter (World).bin — 64 KiB')
   os.environ['FITMETER_FIRMWARE']=firmware
   if mode=='emulator':
    os.environ['FITMETER_GAME']=choose('game','Select your extracted Wii Fit U game folder (contains content)',True)
    if not (Path(os.environ['FITMETER_GAME'])/'content/samu').is_dir():raise ValueError('The selected game folder has no content/samu directory.')
  if mode=='emulator':
   script=PROJECTS/'fitmeter-rl78-lab/emulator_window.py';state=Path(config.get('emulator_state',str(DATA/'emulator')))
   command=[sys.executable,str(script),'--state-dir',str(state),*args]
  elif mode=='music':
   os.environ['FITMETER_MUSIC_LIBRARY']=choose('music','Select your FLAC music folder',True)
   command=[sys.executable,str(PROJECTS/'fitmeter-ir-bridge/computer/music_desktop.py'),*args]
  elif mode=='mario':
   rom=choose('rom','Step 2: original US Super Mario 64 ROM — 8 MiB .z64');os.environ['SM64_ROM']=rom
   # The executable includes its meter model; a generic bundled EEPROM supplies
   # display resources and Mario portraits without a Wii Fit U game dump.
   seed=PROJECTS/'sm64-fitmeter/assets/initial-meter.eeprom.bin'
   if not seed.is_file() or seed.stat().st_size!=65536:raise ValueError('The bundled starter meter image is missing or damaged.')
   state=config.get('mario_state',str(Path.home()/'.local/share/sm64-fitmeter'))
   command=[sys.executable,str(PROJECTS/'sm64-fitmeter/launch.py'),'--state-dir',state,*args]
  else:raise ValueError('Unknown app')
 except (ValueError,OSError,RuntimeError,subprocess.CalledProcessError) as error:
  QMessageBox.critical(None,'Fit Meter Suite',str(error));raise SystemExit(1)
 # The app and detached helpers execute from writable cache; no FUSE mount lifetime dependency.
 del app
 os.execv(command[0],command)
if __name__=='__main__':main()
