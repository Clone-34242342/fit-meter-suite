"""Repair the Mario starter's Celsius artwork / Fahrenheit preference mismatch.

Only the virtual EEPROM's single preference byte changes. Unknown/custom unit
artwork is left alone. No physical Fit Meter or firmware ROM is written.
"""
import hashlib
import os
from datetime import datetime
from pathlib import Path


def repair_temperature_units(image):
    image=Path(image)
    data=image.read_bytes()
    if len(data)!=65536:
        raise ValueError('Virtual meter EEPROM must be 64 KiB')
    # Record 28 contains the starter's original game-provided degree-C artwork.
    celsius_art_sha256='60544077c7a76709d53baaa4a0bc1334d677c804e4aca85bf2ad18b5826b76bf'
    if hashlib.sha256(data[0x1604:0x1664]).hexdigest()!=celsius_art_sha256 or data[0x7f68]!=0:
        return None
    backup=image.parent/'snapshots'/('before-temperature-units-'+datetime.now().strftime('%Y%m%d-%H%M%S-%f')+'.eeprom.bin')
    backup.parent.mkdir(parents=True,exist_ok=True)
    backup.write_bytes(data)
    fixed=bytearray(data);fixed[0x7f68]=1
    temp=image.with_name(image.name+'.units.tmp');temp.write_bytes(fixed);os.replace(temp,image)
    return {'event':'temperature_unit_repair','previous_preference':0,'preference':1,
            'unit':'C','reason':'Match numeric conversion to bundled Celsius artwork',
            'backup':str(backup),'before_sha256':hashlib.sha256(data).hexdigest(),
            'after_sha256':hashlib.sha256(fixed).hexdigest()}
