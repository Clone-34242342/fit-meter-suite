#!/usr/bin/env python3
"""Install portable AppImages into the user's Applications folder and KDE menu."""
from pathlib import Path
import argparse,shutil,subprocess,os
p=argparse.ArgumentParser();p.add_argument('downloads',type=Path);p.add_argument('--follow-builds',action='store_true',help='Make the Mario shortcut follow successful local AppImage builds');a=p.parse_args()
dest=Path.home()/'Applications/FitMeterSuite';dest.mkdir(parents=True,exist_ok=True)
entries=Path.home()/'.local/share/applications';entries.mkdir(parents=True,exist_ok=True)
for slug,title,filename,category in [('FitMeter-Emulator','Fit Meter Firmware Emulator','fit-meter-firmware-emulator','Development'),('FitMeter-3DS-Music','3DS Mario Kart World Music','3ds-mario-kart-world-music','AudioVideo'),('SM64-FitMeter','Super Mario 64 Fit Meter','sm64-fitmeter','Game')]:
 src=a.downloads/(slug+'-x86_64.AppImage');target=dest/src.name
 if slug=='SM64-FitMeter' and a.follow_builds:
  if src.resolve()==target.absolute():raise SystemExit('Use the build release folder with --follow-builds, not the installed Applications folder.')
  staged=target.with_name(target.name+'.next-'+str(os.getpid()))
  staged.symlink_to(src.resolve());os.replace(staged,target)
 elif src.resolve()!=target.resolve():
  staged=target.with_name(target.name+'.next-'+str(os.getpid()))
  shutil.copy2(src,staged);staged.chmod(0o755);os.replace(staged,target)
 target.chmod(0o755)
 (entries/(filename+'.desktop')).write_text(f'[Desktop Entry]\nType=Application\nName={title}\nExec="{target}"\nIcon=applications-games\nTerminal=false\nCategories={category};\nKeywords=Fit Meter;Wii Fit U;3DS;Mario;\n')
if shutil.which('update-desktop-database'):subprocess.run(['update-desktop-database',str(entries)],check=True)
if shutil.which('kbuildsycoca6'):subprocess.run(['kbuildsycoca6','--noincremental'],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
print(dest)
