#!/usr/bin/env python3
"""Start continuous 3DS music with detached services and temporary Ogg files."""
import argparse,json
from pathlib import Path
from music_runtime import LIBRARY,STATE,start_music

def main():
    parser=argparse.ArgumentParser();parser.add_argument('--library',type=Path,default=LIBRARY);args=parser.parse_args()
    out=start_music(args.library)
    if not out.get('ok'):raise SystemExit('Services are running. Open the music homebrew on your 3DS, then try again.')
    print(json.dumps({'ok':True,'runtime_directory':str(STATE),'temporary_ogg':True,'ir_testing':False}))
if __name__=='__main__':main()
