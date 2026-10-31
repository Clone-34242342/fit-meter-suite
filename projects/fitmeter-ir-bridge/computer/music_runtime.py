"""Shared detached-service startup for the command-line and KDE music players."""
import json,os,signal,socket,subprocess,sys,tempfile,time,urllib.request
from pathlib import Path
STATE=Path(tempfile.gettempdir())/('fitmeter-music-player-'+str(os.getuid()))
SCRIPTS=Path(__file__).resolve().parent
LIBRARY=Path(os.environ.get("FITMETER_MUSIC_LIBRARY", '~/Music/Mario Kart World - Unofficial Soundtrack [FLAC]'))
def api_call(op='status',**params):
    req=urllib.request.Request('http://127.0.0.1:33334/rpc',data=json.dumps({'op':op,**params}).encode(),headers={'Content-Type':'application/json'})
    with urllib.request.urlopen(req,timeout=4) as response:return json.load(response)
def spawn(script,args,logname):
    STATE.mkdir(exist_ok=True)
    with (STATE/logname).open('a') as log:
        return subprocess.Popen([sys.executable,'-u',str(SCRIPTS/script),*args],stdin=subprocess.DEVNULL,stdout=log,stderr=log,start_new_session=True)
def ensure_host():
    try:
        with socket.create_connection(('127.0.0.1',33334),timeout=1):return
    except OSError:pass
    proc=spawn('bridge_host.py',['--bind','0.0.0.0','--log',str(STATE/'bridge-capture.jsonl')],'bridge.log')
    (STATE/'bridge.pid').write_text(str(proc.pid))
    for _ in range(20):
        try:
            with socket.create_connection(('127.0.0.1',33334),timeout=.2):return
        except OSError:time.sleep(.2)
    raise RuntimeError('Could not start the 3DS connection service.')
def music_server_ready():
    try:
        with urllib.request.urlopen('http://127.0.0.1:33335/health',timeout=1) as response:
            return json.load(response).get('application')=='3ds-mkw-music'
    except (OSError,ValueError):return False
def ensure_music_server(library=LIBRARY):
    STATE.mkdir(exist_ok=True)
    if music_server_ready():return
    pidfile=STATE/'server.pid'
    if pidfile.exists():
        try:
            pid=int(pidfile.read_text())
            if b'music_server.py' in Path(f'/proc/{pid}/cmdline').read_bytes():os.kill(pid,signal.SIGTERM);time.sleep(.3)
        except (OSError,ValueError):pass
    proc=spawn('music_server.py',['--library',str(Path(library).resolve()),'--bind','0.0.0.0'],'server.log');pidfile.write_text(str(proc.pid))
    for _ in range(20):
        if music_server_ready():return
        if proc.poll() is not None:break
        time.sleep(.2)
    raise RuntimeError('Could not start the music stream. Check the soundtrack folder.')
def start_music(library=LIBRARY):
    ensure_host();ensure_music_server(library)
    return api_call('music',enabled=True)
