#!/usr/bin/env python3
"""Create the 3DS SD bundle without firmware, saves or personal host addresses."""
from pathlib import Path
import zipfile,re
S=Path(__file__).resolve().parents[1];release=S/'release';release.mkdir(exist_ok=True)
version=re.search(r'FM_APP_VERSION \"([^\"]+)\"',(S/'projects/fitmeter-ir-bridge/3ds/source/app_version.h').read_text()).group(1)
with zipfile.ZipFile(release/f'FitMeter-3DS-SD-v{version}.zip','w',zipfile.ZIP_DEFLATED) as z:
 for project,name in [('fitmeter-ir-bridge','fitmeterbridge'),('fitmeter-research','fitmeterlab')]:
  for ext in ['3dsx','smdh']:z.write(S/'projects'/project/'3ds'/f'{name}.{ext}',f'3ds/{name}/{name}.{ext}')
 z.writestr('3ds/fitmeterbridge/host.txt','192.168.1.100\n')
 z.writestr('README.txt',f'Fit Meter bridge/emulator {version} and legacy research app.\nCopy 3ds/ to the SD root. Set host.txt to your PC LAN address.\nPut your own 64 KiB Fit Meter (World).bin at /3ds/fitmeterbridge/Fit Meter (World).bin. Mario ROM is separate and PC-only.\nNo firmware, game ROM, personal save or soundtrack is bundled.\n\nSECURITY: Unauthenticated/unencrypted wireless control and updates.\nThe configured computer can replace the running homebrew image.\nCRC32 does not authenticate an update. Trusted-LAN use only.\n')
 z.write(S/'SECURITY.md','SECURITY.md')
print(release/f'FitMeter-3DS-SD-v{version}.zip')
