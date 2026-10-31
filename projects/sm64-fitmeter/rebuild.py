#!/usr/bin/env python3
"""Rebuild the pinned custom Linux game from the local checkout and stored patch."""
from pathlib import Path
import os,subprocess,shutil
ROOT=Path(__file__).resolve().parent;WORK=ROOT.parents[1]/'work';REPO=WORK/'sm64coopdx';PIN='8cd6e5977d9f920d51ca71f2c61801d019ed79c6'
if not REPO.exists():
 subprocess.run(['git','clone','https://github.com/coop-deluxe/sm64coopdx.git',str(REPO)],check=True);subprocess.run(['git','-C',str(REPO),'checkout',PIN],check=True)
if subprocess.check_output(['git','-C',str(REPO),'rev-parse','HEAD'],text=True).strip()!=PIN:raise SystemExit('Checkout differs from pinned build; refusing to overwrite it.')
patch=ROOT/'src/sm64-integration.patch'
# Applying reverse-check confirms this exact patch is already installed.
installed=subprocess.run(['git','-C',str(REPO),'apply','--reverse','--check',str(patch)],capture_output=True).returncode==0
if not installed:subprocess.run(['git','-C',str(REPO),'apply',str(patch)],check=True)
for name in ('fitmeter.c','fitmeter.h','fitmeter_model.inc.h','meter_controls.h','meter_audio.h'):shutil.copy2(ROOT/'src'/name,REPO/'src/pc'/name)
rom=REPO/'baserom.us.z64'
if not rom.exists():
 from launch import ROM
 rom.symlink_to(ROM)
deps=WORK/'sm64-deps/root/usr';env={**os.environ,'CPATH':str(deps/'include')+':'+str(deps/'include/x86_64-linux-gnu'),'LIBRARY_PATH':str(deps/'lib/x86_64-linux-gnu')}
subprocess.run(['make','-C',str(REPO),'-j6','DISCORD_SDK=0','COOPNET=0','UPDATER=0'],env=env,check=True)
shutil.copy2(REPO/'build/us_pc/sm64coopdx',ROOT/'runtime/sm64-fitmeter');subprocess.run(['strip','--strip-debug',str(ROOT/'runtime/sm64-fitmeter')],check=True)
print(ROOT/'runtime/sm64-fitmeter')
