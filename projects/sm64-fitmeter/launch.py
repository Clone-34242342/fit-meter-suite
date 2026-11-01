#!/usr/bin/env python3
"""Launch the compiled local mod with its original-firmware companion."""
import argparse,json,os,shutil,signal,subprocess,sys,time,fcntl
from pathlib import Path
from datetime import datetime
ROOT=Path(__file__).resolve().parent
ROM=Path(os.environ.get("SM64_ROM", 'baserom.us.z64'))
def main():
 p=argparse.ArgumentParser();p.add_argument('--state-dir',type=Path,default=Path.home()/'.local/share/sm64-fitmeter');p.add_argument('--export',action='store_true');p.add_argument('--port',type=int,default=33338);a,game_args=p.parse_known_args();a.state_dir=a.state_dir.resolve();a.state_dir.mkdir(parents=True,exist_ok=True)
 if a.export:
  folder=a.state_dir/'exports'/datetime.now().strftime('%Y%m%d-%H%M%S');folder.mkdir(parents=True)
  for name in ['mario-meter.eeprom.bin','activity.json']:
   f=a.state_dir/name
   if f.exists():shutil.copy2(f,folder/name)
  print(folder);return
 from handoff import prepare_local_play
 lock=(a.state_dir/'launcher.lock').open('w')
 try:fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
 except BlockingIOError:raise SystemExit('Super Mario 64 Fit Meter is already running.')
 print(prepare_local_play(a.state_dir)['message'],flush=True)
 save=a.state_dir/'sm64';save.mkdir(exist_ok=True);rom=save/'baserom.us.z64'
 if not rom.exists():rom.symlink_to(ROM)
 env={**os.environ,'FM_STATE_DIR':str(a.state_dir),'FM_PORT':str(a.port)}
 logs=a.state_dir/'logs';logs.mkdir(exist_ok=True);stamp=datetime.now().strftime('%Y%m%d-%H%M%S');log=(logs/(stamp+'-launcher.log')).open('w',buffering=1)
 bridge=subprocess.Popen([sys.executable,'-u',str(ROOT/'bridge.py'),'--state-dir',str(a.state_dir),'--port',str(a.port)],stdout=subprocess.PIPE,stderr=log,text=True)
 game=None
 def stop(*_):
  if game and game.poll() is None:game.terminate()
 signal.signal(signal.SIGTERM,stop);signal.signal(signal.SIGINT,stop)
 try:
  line=bridge.stdout.readline()
  if not line:raise RuntimeError('Fit Meter bridge failed to start; see '+str(log.name))
  ready=json.loads(line)
  if not ready.get('ready'):raise RuntimeError('Invalid bridge startup response')
  log.write(line)
  if '--server' not in game_args and '--client' not in game_args:game_args=['--server','0',*game_args]
  game=subprocess.Popen([str(ROOT/'runtime/sm64-fitmeter'),'--skip-update-check','--skip-intro','--savepath',str(save),*game_args],cwd=ROOT/'runtime',env=env,stdout=log,stderr=subprocess.STDOUT)
  while game.poll() is None:
   if bridge.poll() is not None:raise RuntimeError('Fit Meter companion stopped; see '+str(log.name))
   time.sleep(.25)
 finally:
  if game and game.poll() is None:game.terminate();game.wait(timeout=10)
  if bridge.poll() is None:bridge.terminate();bridge.wait(timeout=15)
  bridge.stdout.close();log.close()
if __name__=='__main__':main()
