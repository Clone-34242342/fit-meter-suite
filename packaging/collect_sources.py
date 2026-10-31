#!/usr/bin/env python3
"""Collect source projects, omitting personal captures, saves, ROMs and build trees."""
from pathlib import Path
import shutil,re
SUITE=Path(__file__).resolve().parents[1];WORKSPACE=SUITE.parents[1]
projects=SUITE/'projects';projects.mkdir(exist_ok=True)
blocked={'build','results','diagnostics','captures','__pycache__','assets','firmware','game','sd-card','runtime','.git'}
allowed={'.py','.c','.h','.s','.S','.md','.txt','.sh','.patch'}
for name in ['fitmeter-ir-bridge','fitmeter-research','fitmeter-rl78-lab','sm64-fitmeter']:
 src=WORKSPACE/'outputs'/name;dst=projects/name
 for f in src.rglob('*'):
  rel=f.relative_to(src)
  if not f.is_file() or any(x in blocked for x in rel.parts):continue
  if f.suffix not in allowed and f.name not in {'Makefile','COPYING','LICENSE'}:continue
  if f.name in {'host.txt','VALIDATION.txt'}:continue
  target=dst/rel;target.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(f,target)
# The source-derived mesh is part of the mod, but no firmware or game ROM is included.
p=projects/'sm64-fitmeter/src/fitmeter_model.inc.h';assert p.exists()
for f in (WORKSPACE/'outputs/sm64-fitmeter/assets/mario-portrait').glob('*'):
 if f.suffix in {'.png','.json'}:
  target=projects/'sm64-fitmeter/assets/mario-portrait'/f.name;target.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(f,target)
# Documented extracts are regenerated locally; do not ship captured user profiles.
for f in projects.rglob('*'):
 if not f.is_file():continue
 try:s=f.read_text()
 except UnicodeError:continue
 s=s.replace(str(WORKSPACE),'$PROJECT_WORKSPACE')
 s=s.replace('/home/little_mac','~')
 s=re.sub(r'/mnt/b21b81a0-0f36-4da1-95dd-12441f5fe486/1Roms/Wii U/Games/Wii Fit U \[Game\] \[0005000010102300\]/Fit Meter \(World\)\.bin','Fit Meter (World).bin',s)
 s=s.replace('/mnt/b21b81a0-0f36-4da1-95dd-12441f5fe486/1Roms/Wii U/Games/Wii Fit U [Game] [0005000010102300]','WiiFitU-game')
 s=s.replace('/mnt/b21b81a0-0f36-4da1-95dd-12441f5fe486/1Roms/n64/mario 64 romhack/Super Mario 64 (U) [!].z64','baserom.us.z64')
 f.write_text(s)
# Reproducible local package entry points override these fallback names with file choices.
print('Collected source files:',sum(f.is_file() for f in projects.rglob('*')))
