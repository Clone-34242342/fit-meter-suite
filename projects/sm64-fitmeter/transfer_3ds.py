#!/usr/bin/env python3
"""Move Mario's separate meter save with ownership checks, backups and readback."""
import argparse,json
from pathlib import Path
from handoff import transfer,default_state,DEFAULT_API

def main():
 p=argparse.ArgumentParser();p.add_argument('action',choices=['send','receive','return-if-needed','system']);p.add_argument('--api',default=DEFAULT_API);p.add_argument('--state-dir',type=Path,default=default_state());p.add_argument('--json',action='store_true');a=p.parse_args()
 try:r=transfer(a.state_dir,a.action,api=a.api)
 except Exception as e:
  if a.json:print(json.dumps({'event':'handoff_result','ok':False,'message':str(e)}),flush=True)
  else:print(str(e))
  raise SystemExit(1)
 print(json.dumps({'event':'handoff_result','ok':True,**r}) if a.json else r['message'],flush=True)
if __name__=='__main__':main()
