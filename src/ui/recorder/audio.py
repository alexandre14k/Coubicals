import shutil
import subprocess
import sys
from PyQt6.QtCore import QByteArray,QObject,QProcess,QTimer
from PyQt6.QtMultimedia import (QAudioBuffer,QAudioBufferInput,QAudioFormat,
                                QAudioSource,QMediaDevices)
MONITOR_WORDS=("monitor of ",".monitor","stereo mix","stereomix","loopback",
               "what u hear","mixage stéréo","stereomix","blackhole","soundflower")
def monitor_device():
    for device in QMediaDevices.audioInputs():
        name=device.description().casefold()
        if any(word in name for word in MONITOR_WORDS):
            return device
    return None
def pulse_monitor():
    if not sys.platform.startswith("linux") or not shutil.which("parec") or not shutil.which("pactl"):
        return None
    try:
        sink=subprocess.run(["pactl","get-default-sink"],check=True,capture_output=True,
                            text=True,timeout=1).stdout.strip()
        source_lines=subprocess.run(["pactl","list","short","sources"],check=True,
                                    capture_output=True,text=True,timeout=1).stdout.splitlines()
        name=sink+".monitor"
        if not any(len(line.split())>1 and line.split()[1]==name for line in source_lines):
            return None
    except (OSError,subprocess.SubprocessError):
        return None
    return sink+".monitor" if sink else None
class SpeakerMonitor(QObject):
    def __init__(self,parent=None):
        super().__init__(parent)
        self.process=None
        self.source=None
        self.device=None
        self.input=None
        self.pending=bytearray()
        self.frames=0
        self.active=False
        self.failed=False
        self.timer=QTimer(self)
        self.timer.timeout.connect(self.pump)
        self.format=QAudioFormat()
        self.format.setSampleRate(48000)
        self.format.setChannelCount(2)
        self.format.setSampleFormat(QAudioFormat.SampleFormat.Int16)
        self.pulse=pulse_monitor()
        if self.pulse is None:
            self.device=monitor_device()
            if self.device is None:
                return
            if not self.device.isFormatSupported(self.format):
                self.format=self.device.preferredFormat()
        self.input=QAudioBufferInput(self.format,self)
    def start(self):
        if self.input is None:
            return False
        if self.pulse is not None:
            self.process=QProcess(self)
            self.process.start("parec",["--raw","--device="+self.pulse,"--format=s16le",
                                        "--rate=48000","--channels=2","--latency-msec=60"])
            if not self.process.waitForStarted(900):
                self.stop()
                return False
        else:
            self.source=QAudioSource(self.device,self.format,self)
            self.source.setBufferSize(self.format.bytesForDuration(250000))
            self.io=self.source.start()
            error=self.source.error()
            if self.io is None or getattr(error,"value",error)!=0:
                self.stop()
                return False
        self.active=True
        self.timer.start(10)
        return True
    def pump(self):
        if not self.active:
            return
        if self.process is not None:
            data=self.process.readAllStandardOutput()
            self.process.readAllStandardError()
            if self.process.state()==QProcess.ProcessState.NotRunning:
                self.failed=True
        elif self.source is not None:
            data=self.io.readAll()
            error=self.source.error()
            if getattr(error,"value",error)!=0:
                self.failed=True
        else:
            return
        self.pending.extend(bytes(data))
        if self.failed and not data:
            self.pending.extend(bytes(self.format.bytesForDuration(10000)))
        frame_bytes=self.format.bytesPerFrame()
        if frame_bytes<=0:
            return
        chunk=max(frame_bytes,self.format.bytesForDuration(20000))
        chunk-=chunk%frame_bytes
        maximum=max(chunk,self.format.bytesForDuration(300000))
        if len(self.pending)>maximum:
            skip=(len(self.pending)-maximum)//frame_bytes*frame_bytes
            del self.pending[:skip]
            self.frames+=skip//frame_bytes
        for _ in range(8):
            if len(self.pending)<chunk:
                break
            stamp=self.frames*1000000//self.format.sampleRate()
            buffer=QAudioBuffer(QByteArray(bytes(self.pending[:chunk])),self.format,stamp)
            if not self.input.sendAudioBuffer(buffer):
                break
            del self.pending[:chunk]
            self.frames+=chunk//frame_bytes
    def stop(self):
        self.active=False
        self.timer.stop()
        if self.source is not None:
            self.source.stop()
            self.source.deleteLater()
            self.source=None
        if self.process is not None:
            self.process.terminate()
            if not self.process.waitForFinished(200):
                self.process.kill()
                self.process.waitForFinished(200)
            self.process.deleteLater()
            self.process=None
        self.pending.clear()
