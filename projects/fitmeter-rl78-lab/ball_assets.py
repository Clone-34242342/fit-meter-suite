# SPDX-License-Identifier: GPL-3.0-or-later
"""Compact asset export for future native-port sizing, not an IR upload image."""
import struct,json,hashlib
from pathlib import Path
ROOT=Path(__file__).resolve().parent
SOURCE=ROOT/'assets/ball-classic/reference.json'
def pack(reference):
 data=bytearray(b'BCA2'+bytes([96,64,3,3]))
 for name in ('left','center','right'):
  runs=reference['poses'][name];data.append(len(runs))
  for start,length in runs:data+=struct.pack('!HB',start,length)
 for path in reference['paths_gb_centers']:
  data.append(len(path))
  for x,y in path:data+=bytes([x,y])
 for mode in ('A','B'):
  rows=reference['timing_tables'][mode];data+=bytes([ord(mode),len(rows)])
  for threshold,reload,flags,extra in rows:data+=struct.pack('!HBBB',threshold,reload,flags,extra)
 data+=bytes.fromhex(reference['wave_ram_hex'])
 for period in reference['frequency_registers']:data+=struct.pack('!H',period)
 data+=struct.pack('!II',reference['frame_rate_numerator'],reference['frame_rate_denominator'])
 return bytes(data)
if __name__=='__main__':
 reference=json.loads(SOURCE.read_text());data=pack(reference);target=SOURCE.with_name('assets-native.bin');target.write_bytes(data)
 print(json.dumps({'bytes':len(data),'sha256':hashlib.sha256(data).hexdigest(),'scope':'assets only, no game code, framebuffer, stack or loader'}))
