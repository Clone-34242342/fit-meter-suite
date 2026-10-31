#!/usr/bin/env python3
"""KDE launcher and small controller for music streamed to the 3DS."""
import queue,sys,threading
from PyQt5.QtCore import Qt,QTimer
from PyQt5.QtGui import QFont,QIcon
from PyQt5.QtWidgets import QApplication,QHBoxLayout,QLabel,QPushButton,QVBoxLayout,QWidget
from music_runtime import api_call,ensure_host,ensure_music_server

class MusicWindow(QWidget):
    def __init__(self,preview=False):
        super().__init__();self.setWindowTitle('3DS Mario Kart World Music');self.setWindowIcon(QIcon.fromTheme('audio-x-generic'));self.resize(540,300)
        self.results=queue.Queue();self.busy=False;self.desired=True
        layout=QVBoxLayout(self);layout.setContentsMargins(28,26,28,24);layout.setSpacing(16)
        heading=QLabel('3DS Mario Kart World Music');font=QFont();font.setPointSize(16);font.setBold(True);heading.setFont(font);layout.addWidget(heading)
        self.status=QLabel('Connecting to your 3DS…');self.status.setTextFormat(Qt.PlainText);layout.addWidget(self.status)
        self.song=QLabel('Waiting for the current song');self.song.setTextFormat(Qt.PlainText);self.song.setWordWrap(True);self.song.setAlignment(Qt.AlignCenter);font=QFont();font.setPointSize(18);self.song.setFont(font);layout.addWidget(self.song,1)
        row=QHBoxLayout();self.play=QPushButton('Play random music');self.stop=QPushButton('Stop');row.addWidget(self.play);row.addWidget(self.stop);layout.addLayout(row)
        note=QLabel('Music keeps playing when you close this window.\n3DS: Right skips songs. SELECT turns both screens off/on.');note.setWordWrap(True);layout.addWidget(note)
        self.play.clicked.connect(lambda:self.action(True));self.stop.clicked.connect(lambda:self.action(False))
        if not preview:
            self.poll=QTimer(self);self.poll.timeout.connect(lambda:self.job('status'));self.poll.start(1500)
            self.drain=QTimer(self);self.drain.timeout.connect(self.process_results);self.drain.start(100)
            QTimer.singleShot(0,lambda:self.job('play'))
    def action(self,playing):
        self.desired=playing;self.status.setText('Starting music…' if playing else 'Stopping music…');self.job('play' if playing else 'stop')
    def job(self,operation):
        if self.busy:return
        self.busy=True;desired=self.desired
        def worker():
            try:
                if operation=='play':ensure_host();ensure_music_server()
                out=api_call('status')
                if out.get('online') and out.get('ok'):
                    device=out.get('device',{})
                    if desired is not None and bool(device.get('music_mode'))!=desired:
                        changed=api_call('music',enabled=desired)
                        if not changed.get('ok'):raise RuntimeError('The 3DS did not accept the music command.')
                        out=api_call('status')
                self.results.put((out,None,desired if out.get('online') and out.get('ok') else None))
            except Exception as error:self.results.put((None,str(error),None))
        threading.Thread(target=worker,daemon=True).start()
    def process_results(self):
        try:out,error,applied=self.results.get_nowait()
        except queue.Empty:return
        self.busy=False
        if applied is not None and self.desired==applied:self.desired=None
        if error or not out.get('online') or not out.get('ok'):
            self.status.setText('Waiting for your 3DS. Open its music homebrew.');self.song.setText('No 3DS connected');return
        device=out['device'];playing=device.get('music_mode',False);ready=device.get('audio_state',0)
        self.status.setText('Playing on your 3DS' if playing and ready==1 else 'Buffering music…' if playing else 'Music stopped')
        self.song.setText(device.get('song_title') or 'Waiting for song information')

def main():
    app=QApplication(sys.argv);app.setApplicationName('3ds-mario-kart-world-music');app.setDesktopFileName('3ds-mario-kart-world-music')
    preview='--preview' in sys.argv;window=MusicWindow(preview);window.show()
    if preview:
        window.status.setText('Playing on your 3DS');window.song.setText('Rainbow Road (Section 1) [Melody Only]');app.processEvents();window.grab().save(sys.argv[-1]);return
    sys.exit(app.exec_())
if __name__=='__main__':main()
