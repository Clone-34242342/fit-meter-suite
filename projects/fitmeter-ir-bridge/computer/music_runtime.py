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
def ensure_host(required_ops=()):
    # Upgrade our own detached helper when a newly added operation needs it.
    # Query capabilities without touching the console or interrupting a request.
    if required_ops:
        try:
            with urllib.request.urlopen('http://127.0.0.1:33334/capabilities',timeout=1) as response:
                if set(required_ops).issubset(json.load(response).get('ops',[])):return
        except (OSError,ValueError):pass
        try:
            with socket.create_connection(('127.0.0.1',33334),timeout=.3):running=True
        except OSError:running=False
        if running:
            status=api_call('status')
            if status.get('ok'):
                if status.get('device',{}).get('uart_active') or status.get('device',{}).get('music_mode'):raise RuntimeError('Finish IR/music before updating the connection helper.')
                emu=api_call('emulator_status')
                if emu.get('device',{}).get('ir_realtime'):raise RuntimeError('Finish the IR session before updating the connection helper.')
                recordings=api_call('recordings')
                if recordings.get('recordings',{}).get('recording'):raise RuntimeError('Stop passive recording before updating the connection helper.')
            pidfile=STATE/'bridge.pid'
            try:
                pid=int(pidfile.read_text());cmd=Path(f'/proc/{pid}/cmdline')
                if cmd.stat().st_uid!=os.getuid() or b'bridge_host.py' not in cmd.read_bytes():raise ValueError('Unexpected helper PID')
            except (OSError,ValueError):raise RuntimeError('Restart the PC connection helper to enable the new sync-dump operations.')
            os.kill(pid,signal.SIGTERM)
            for _ in range(20):
                try:
                    with socket.create_connection(('127.0.0.1',33334),timeout=.1):pass
                except OSError:break
                time.sleep(.1)
            else:raise RuntimeError('Old connection helper has not stopped yet.')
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
