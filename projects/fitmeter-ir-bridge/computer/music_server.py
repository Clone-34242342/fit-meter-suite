#!/usr/bin/env python3
"""Random FLAC-to-Ogg Wi-Fi streams with a persistent selection history."""
import argparse, hashlib, json, random, subprocess, threading, tempfile, signal, re
from urllib.parse import quote
from datetime import datetime
from zoneinfo import ZoneInfo
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

class Playlist:
    def __init__(self, library, cache):
        self.library=Path(library).resolve();self.cache=Path(cache).resolve()
        self.tracks=sorted(self.library.rglob('*.flac'))
        if not self.tracks:raise ValueError('No FLAC tracks found')
        self.cache.mkdir(parents=True,exist_ok=True)
        self.log=self.library/'playlist log.txt';self.lock=threading.Lock()
        self.rng=random.SystemRandom();self.remaining=[];self.previous=None
        # Resume this shuffle cycle across restarts using the existing history.
        used=set()
        if self.log.exists():
            for line in self.log.read_text().splitlines():
                try:record=json.loads(line)
                except (ValueError,TypeError):continue
                source=record.get('source')
                if source:
                    used.add(source);self.previous=Path(source)
        self.remaining=[p for p in self.tracks if str(p) not in used]
    def prepare(self):
        with self.lock:
            if not self.remaining:
                self.remaining=list(self.tracks)
                # Avoid an immediate repeat at the boundary of a shuffle cycle.
                choices=[p for p in self.remaining if p!=self.previous] or self.remaining
            else:choices=self.remaining
            source=self.rng.choice(choices)
            stamp=source.stat();key=hashlib.sha256(f'{source}:{stamp.st_mtime_ns}:{stamp.st_size}'.encode()).hexdigest()[:24]
            target=self.cache/(key+'.ogg')
            if not target.exists():
                temporary=target.with_suffix('.part.ogg')
                try:
                    subprocess.run(['ffmpeg','-hide_banner','-loglevel','error','-y','-i',str(source),'-vn','-ac','2','-ar','32000','-c:a','libvorbis','-q:a','3',str(temporary)],check=True,timeout=120)
                    if temporary.read_bytes()[:4]!=b'OggS':raise ValueError('Invalid Ogg output')
                    temporary.replace(target)
                finally:temporary.unlink(missing_ok=True)
            record={'timestamp':datetime.now(ZoneInfo('America/New_York')).isoformat(timespec='seconds'),'event':'selected_for_wifi_stream','track':str(source.relative_to(self.library)),'source':str(source)}
            with self.log.open('a') as f:f.write(json.dumps(record,ensure_ascii=False)+'\n')
            self.remaining.remove(source);self.previous=source
            (self.cache/'selection.json').write_text(json.dumps({**record,'file':str(target),'tracks_available':len(self.tracks)},indent=2)+'\n')
            return target,record

def display_title(record):
    name=Path(record["source"]).stem
    return re.sub(r"^\d+-\d+[.\s]*", "", name)[:240]

def main():
    p=argparse.ArgumentParser();p.add_argument('--library',type=Path,required=True);p.add_argument('--cache-dir',type=Path);p.add_argument('--bind',default='10.0.0.123');p.add_argument('--port',type=int,default=33335);a=p.parse_args()
    temporary=tempfile.TemporaryDirectory(prefix="fitmeter-music-",dir="/tmp")
    playlist=Playlist(a.library,a.cache_dir or Path(temporary.name))
    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            if self.path=='/health':
                body=b'{"ok":true,"application":"3ds-mkw-music","temporary_ogg":true}'
                self.send_response(200);self.send_header('Content-Type','application/json');self.send_header('Content-Length',str(len(body)));self.end_headers();self.wfile.write(body);return
            if self.path!='/cue.ogg':self.send_error(404);return
            try:target,record=playlist.prepare()
            except (OSError,ValueError,subprocess.SubprocessError) as e:
                print(f'Audio preparation failed: {e}',flush=True);self.send_error(503,'Audio preparation failed');return
            print(json.dumps(record,ensure_ascii=False),flush=True)
            try:
                self.send_response(200);self.send_header('Content-Type','audio/ogg');self.send_header('Content-Length',str(target.stat().st_size));self.send_header('Cache-Control','no-store');self.send_header('X-Track-Title',quote(display_title(record),safe=''));self.end_headers()
                with target.open('rb') as f:
                    while chunk:=f.read(16384):self.wfile.write(chunk)
            except (BrokenPipeError,ConnectionResetError):pass
            finally:target.unlink(missing_ok=True)
    print(f'Random Ogg stream: http://{a.bind}:{a.port}/cue.ogg ({len(playlist.tracks)} FLAC tracks)',flush=True)
    server=ThreadingHTTPServer((a.bind,a.port),Handler)
    def terminate(signum,frame):raise SystemExit(0)
    signal.signal(signal.SIGTERM,terminate);signal.signal(signal.SIGINT,terminate)
    try:server.serve_forever()
    finally:server.server_close();temporary.cleanup()
if __name__=='__main__':main()
