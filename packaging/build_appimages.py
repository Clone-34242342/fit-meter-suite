#!/usr/bin/env python3
"""Build three Linux x86_64 AppImages with a shared relocatable Python/Qt runtime.
Run on Ubuntu/Mint 24.04-class systems; requires appimagetool and local game build.
"""
from pathlib import Path
import os,sys,subprocess,shutil,re,json,hashlib
S=Path(__file__).resolve().parents[1];W=S.parents[1];INPUTS=Path(os.environ.get('FITMETER_BUILD_INPUTS',S/'projects'));TOOL=Path(os.environ.get('APPIMAGETOOL',S/'work/appimagetool-x86_64.AppImage'));BUILD=S/'build';RELEASE=S/'release';BASE=BUILD/'base.AppDir';USR=BASE/'usr';SHARE=USR/'share/fitmeter-suite'
BUILD.mkdir(exist_ok=True);RELEASE.mkdir(exist_ok=True)
if BASE.exists():shutil.rmtree(BASE)
(USR/'bin').mkdir(parents=True);(USR/'lib').mkdir();SHARE.mkdir(parents=True)
def copy(src,dst):
 src=Path(src);dst=Path(dst);dst.parent.mkdir(parents=True,exist_ok=True)
 if src.is_dir():shutil.copytree(src,dst,dirs_exist_ok=True,ignore=shutil.ignore_patterns('__pycache__','*.pyc'))
 else:shutil.copy2(src,dst,follow_symlinks=True)
copy('/usr/bin/python3.12',USR/'bin/python3.12');copy('/usr/lib/python3.12',USR/'lib/python3.12')
site=USR/'lib/python3.12/site-packages';site.mkdir()
for name in ['PIL','numpy']:copy('/usr/lib/python3/dist-packages/'+name,site/name)
qt=site/'PyQt5';qt.mkdir()
for file in Path('/usr/lib/python3/dist-packages/PyQt5').iterdir():
 if file.name in ['__init__.py','sip.cpython-312-x86_64-linux-gnu.so'] or file.name in ['QtCore.abi3.so','QtGui.abi3.so','QtWidgets.abi3.so','QtMultimedia.abi3.so','QtNetwork.abi3.so']:copy(file,qt/file.name)
for group in ['platforms','audio','imageformats']:
 copy('/usr/lib/x86_64-linux-gnu/qt5/plugins/'+group,USR/'plugins'/group)
# Keep deployment independent of host KDE/GTK theme plugin dependencies.
copy(S/'projects',SHARE/'projects');copy(S/'packaging/portable.py',SHARE/'portable.py')
projects=SHARE/'projects';lab=projects/'fitmeter-rl78-lab';native=SHARE/'native';native.mkdir()
# Build the same source we publish, including the new offline raw-sensor trace input.
subprocess.run(['cc','-O2','-I'+str(lab/'vendor'),*[str(lab/n) for n in ['lab.c','memory.c','vendor/cpu.c','vendor/rl78.c','vendor/rl78-decode.c']],'-o',str(lab/'fitmeter-lab')],check=True)
for src,target in [('protocol.c','protocol.so'),('ir_uart.c','production-uart.so')]:
 subprocess.run(['cc','-O2','-shared','-fPIC',str(projects/'fitmeter-ir-bridge/3ds/source'/src),*([str(projects/'fitmeter-ir-bridge/3ds/source/sync_dump.c')] if src=='protocol.c' else []),'-o',str(native/target)],check=True)
for name,binary in [('fitmeter-ir-bridge','fitmeterbridge'),('fitmeter-research','fitmeterlab')]:
 for ext in ['3dsx','smdh']:copy(INPUTS/name/'3ds'/f'{binary}.{ext}',projects/name/'3ds'/f'{binary}.{ext}')
copy(INPUTS/'sm64-fitmeter/runtime',projects/'sm64-fitmeter/runtime')
copy('/usr/bin/ffmpeg',USR/'bin/ffmpeg')
copy(Path(os.environ.get('FITMETER_3DSLINK',shutil.which('3dslink') or '/opt/devkitpro/tools/bin/3dslink')),USR/'bin/3dslink')
copy(S/'SECURITY.md',SHARE/'SECURITY.md');copy(S/'LICENSES',USR/'share/licenses/fitmeter-suite')
# Include dependency license notices alongside their bundled objects.
lic=USR/'share/licenses/system-components';lic.mkdir(parents=True)
for name in ['python3.12','libpython3.12-stdlib','python3-pyqt5','python3-pyqt5.qtmultimedia','python3-numpy','python3-pil','ffmpeg','libsdl2-2.0-0','libqt5core5t64','libqt5gui5t64','libqt5widgets5t64','libqt5multimedia5']:
 f=Path('/usr/share/doc')/name/'copyright'
 if f.exists():copy(f,lic/(name+'.copyright'))
# Bundle ELF dependencies recursively, except the platform's libc/loader and GPU stack.
skip=re.compile(r'^(?:ld-linux|libc\.so|libm\.so|libpthread\.so|libdl\.so|librt\.so|libresolv\.so|libnss_|libGL(?:X|dispatch)?\.so|libEGL\.so|libdrm|libgbm|libglapi)')
queue=[]
for f in USR.rglob('*'):
 if f.is_file():
  try:
   with f.open('rb') as h:
    if h.read(4)==b'\x7fELF':queue.append(f)
  except OSError:pass
seen=set();libs={}
while queue:
 file=queue.pop()
 if str(file) in seen:continue
 seen.add(str(file));result=subprocess.run(['ldd',str(file)],capture_output=True,text=True)
 for line in result.stdout.splitlines():
  m=re.search(r'^\s*(\S+) => (/\S+)',line)
  if not m:continue
  name,path=m.groups()
  if skip.search(name):continue
  dest=USR/'lib'/name
  if not dest.exists():copy(path,dest);queue.append(dest);libs[name]=path
# Avoid interpreter bytecode paths leaking the build machine into a release.
for d in sorted(USR.rglob('__pycache__'),reverse=True):shutil.rmtree(d)
manifest={'architecture':'x86_64','minimum_glibc':'2.39 (built on Linux Mint 22 / Ubuntu 24.04 family)','python':'3.12','qt':'5.15','shared_libraries':sorted(libs),'appimagetool_sha256':hashlib.sha256(TOOL.read_bytes()).hexdigest(),'firmware_roms_music_or_personal_saves_bundled':False}
(S/'docs/package-manifest.json').write_text(json.dumps(manifest,indent=2)+'\n')
# Shared writable cache permits detached music services and firmware-side asset extraction.
digest=hashlib.sha256()
for f in sorted(SHARE.rglob('*')):
 if f.is_file():digest.update(str(f.relative_to(SHARE)).encode());digest.update(f.read_bytes())
build_id=digest.hexdigest()[:16]
apps=[('FitMeter-Emulator','Fit Meter Firmware Emulator','emulator','Development'),('FitMeter-3DS-Music','3DS Mario Kart World Music','music','AudioVideo'),('SM64-FitMeter','Super Mario 64 Fit Meter','mario','Game')]
icon='''<svg xmlns="http://www.w3.org/2000/svg" width="256" height="256" viewBox="0 0 256 256"><circle cx="128" cy="128" r="120" fill="#8ba53b"/><circle cx="128" cy="128" r="104" fill="#d2d2d2"/><rect x="55" y="58" width="146" height="103" rx="8" fill="#b2be9c" stroke="#424b39" stroke-width="6"/><path d="M80 137h15v-25h15v25h15V92h15v45h15v-38h15v38" fill="none" stroke="#263426" stroke-width="9"/><g fill="#676767"><circle cx="74" cy="193" r="12"/><circle cx="128" cy="198" r="17"/><circle cx="182" cy="193" r="12"/></g></svg>'''
tool=TOOL
for slug,title,mode,category in apps:
 appdir=BUILD/(slug+'.AppDir')
 if appdir.exists():shutil.rmtree(appdir)
 shutil.copytree(BASE,appdir,copy_function=os.link)
 (appdir/(slug+'.svg')).write_text(icon)
 from PIL import Image,ImageDraw
 im=Image.new('RGBA',(256,256),(0,0,0,0));d=ImageDraw.Draw(im)
 d.ellipse((8,8,248,248),fill='#8ba53b');d.ellipse((24,24,232,232),fill='#d2d2d2');d.rounded_rectangle((55,58,201,161),8,fill='#b2be9c',outline='#424b39',width=6)
 for x,y in [(82,118),(112,90),(142,104),(172,78)]:d.rectangle((x,y,x+12,144),fill='#263426')
 for x,y,radius in [(74,193,12),(128,198,17),(182,193,12)]:d.ellipse((x-radius,y-radius,x+radius,y+radius),fill='#676767')
 im.save(appdir/(slug+'.png'));im.save(appdir/'.DirIcon',format='PNG')
 (appdir/(slug+'.desktop')).write_text(f'[Desktop Entry]\nType=Application\nName={title}\nExec=AppRun\nIcon={slug}\nCategories={category};\nTerminal=false\n')
 run=f'''#!/bin/sh
set -eu
HERE=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
CACHE_BASE="${{XDG_CACHE_HOME:-$HOME/.cache}}/fitmeter-suite"
CACHE="$CACHE_BASE/{build_id}"
if [ ! -f "$CACHE/.complete" ]; then
 mkdir -p "$CACHE_BASE"
 PART="$CACHE_BASE/.{build_id}-$$"
 mkdir -p "$PART"
 cp -a "$HERE/usr/." "$PART/"
 touch "$PART/.complete"
 if [ -d "$CACHE" ]; then rm -rf "$PART"; else mv "$PART" "$CACHE"; fi
fi
export PYTHONHOME="$CACHE"
export PYTHONPATH="$CACHE/lib/python3.12/site-packages"
export PYTHONNOUSERSITE=1
export LD_LIBRARY_PATH="$CACHE/lib${{LD_LIBRARY_PATH:+:$LD_LIBRARY_PATH}}"
export PATH="$CACHE/bin:$PATH"
export QT_PLUGIN_PATH="$CACHE/plugins"
export QT_QPA_PLATFORM_PLUGIN_PATH="$CACHE/plugins/platforms"
export QT_QPA_PLATFORMTHEME=""
export QT_STYLE_OVERRIDE=Fusion
exec "$CACHE/bin/python3.12" "$CACHE/share/fitmeter-suite/portable.py" {mode} "$@"
'''
 (appdir/'AppRun').write_text(run);(appdir/'AppRun').chmod(0o755)
 env={**os.environ,'ARCH':'x86_64','APPIMAGE_EXTRACT_AND_RUN':'1'}
 # Publish only a completed, self-tested image; an existing menu alias can
 # continue launching the previous image throughout the build.
 output=RELEASE/(slug+'-x86_64.AppImage');staged=output.with_name(output.name+'.next')
 if staged.exists():staged.unlink()
 with (BUILD/(slug+'-build.log')).open('w') as log:
  subprocess.run([str(tool),str(appdir),str(staged)],env=env,stdout=log,stderr=subprocess.STDOUT,check=True)
  staged.chmod(0o755)
  subprocess.run([str(staged),'--self-test'],env={**env,'QT_QPA_PLATFORM':'offscreen'},stdout=log,stderr=subprocess.STDOUT,check=True,timeout=120)
 os.replace(staged,output)
 if slug=='SM64-FitMeter':
  alias=Path.home()/'Applications/FitMeterSuite'/output.name
  # Explicit opt-in is installed by install_desktop.py --follow-builds.
  if alias.is_symlink() and alias.resolve()!=output.resolve():
   link=alias.with_name(alias.name+'.next-'+str(os.getpid()))
   link.symlink_to(output.resolve());os.replace(link,alias)
 print('Built and self-tested',slug,flush=True)
(S/'docs/build-id.txt').write_text(build_id+'\n')
