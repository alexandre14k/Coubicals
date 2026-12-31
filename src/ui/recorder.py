import importlib.util
import os
import sys
from datetime import datetime
from pathlib import Path
from PyQt6.QtCore import QEventLoop,QObject,QSize,Qt,QTimer,QUrl
from PyQt6.QtGui import QActionGroup,QColor,QIcon,QPainter,QPixmap
from PyQt6.QtWidgets import QApplication,QMenu,QPushButton,QWidget
from folders import folders_desktop_dir
from i18n import i18n_subscribe,I18nModel
from log import log_info,log_warning
from session import session_get,session_set
os.environ.setdefault("QT_FFMPEG_ENCODING_HW_DEVICE_TYPES", ",")
class RecorderI18n(I18nModel):
    translations={
        "Quality":("Qualité", "Qualität", "Qualità", "Calidad"),
        "Low":("Basse", "Niedrig", "Bassa", "Baja"),
        "Medium":("Moyenne", "Mittel", "Media", "Media"),
        "High":("Haute", "Hoch", "Alta", "Alta"),
        "Show pointer":("Afficher le pointeur", "Mauszeiger anzeigen",
                         "Mostra il puntatore", "Mostrar el puntero"),
        "Speaker audio unavailable":(
            "Audio des haut-parleurs indisponible", "Lautsprecherton nicht verfügbar",
            "Audio degli altoparlanti non disponibile", "Audio de altavoces no disponible",
            "Luidsprekeraudio niet beschikbaar", "Ο ήχος των ηχείων δεν είναι διαθέσιμος",
            "Hoparlör sesi kullanılamıyor", "スピーカー音声を取得できません",
            "Sonus loquentium non praesto est",
        ),
    }
i18n_text=RecorderI18n()
def recorder_helper(name):
    key="coubicals_recorder_"+name
    if key not in sys.modules:
        path=Path(__file__).with_name("recorder")/(name+".py")
        spec=importlib.util.spec_from_file_location(key,path)
        module=importlib.util.module_from_spec(spec)
        sys.modules[key]=module
        try:
            spec.loader.exec_module(module)
        except Exception:
            sys.modules.pop(key,None)
            raise
    return sys.modules[key]
def recorder_filename(now=None):
    return (now or datetime.now()).strftime("cast-%d%m%Y-%H%M%S.mp4")
def recorder_destination():
    folder=Path(folders_desktop_dir())
    folder.mkdir(parents=True,exist_ok=True)
    path=folder / recorder_filename()
    if path.exists() or path.is_symlink():
        raise FileExistsError(path.name)
    return path
def recorder_disk(color):
    pixmap=QPixmap(24,24)
    pixmap.fill(Qt.GlobalColor.transparent)
    painter=QPainter(pixmap)
    try:
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(QColor("#343434"))
        painter.setBrush(QColor(color))
        painter.drawEllipse(3,3,18,18)
    finally:
        painter.end()
    return QIcon(pixmap)
class RecorderButton(QPushButton):
    def __init__(self,parent):
        super().__init__(parent)
        self.setObjectName("desktopRecorder")
        self.setFixedSize(28,28)
        self.setIconSize(QSize(24,24))
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.red=recorder_disk("#e53935")
        self.green=recorder_disk("#39c65c")
        self.tray=None
        self.tray_layout=None
        self.active_layout=None
        self.controller=DesktopRecorder(self)
        self.clicked.connect(self.controller.toggle)
        i18n_subscribe(self.refresh)
        self.refresh()
    def contextMenuEvent(self,event):
        menu=QMenu(self)
        choices=menu.addMenu(i18n_text("Quality"))
        group=QActionGroup(choices)
        group.setExclusive(True)
        for key,label in (("low", "Low"),("medium", "Medium"),("high", "High")):
            action=choices.addAction(i18n_text(label))
            action.setCheckable(True)
            action.setChecked(self.controller.quality == key)
            group.addAction(action)
            action.triggered.connect(
                lambda checked=False,value=key:self.controller.set_quality(value))
        choices.setEnabled(self.controller.state == "idle")
        pointer=menu.addAction(i18n_text("Show pointer"))
        pointer.setCheckable(True)
        pointer.setChecked(self.controller.show_pointer)
        pointer.toggled.connect(self.controller.set_show_pointer)
        event.accept()
        menu.exec(event.globalPos())
        menu.deleteLater()
    def set_locations(self,tray,tray_layout,active_layout):
        self.tray=tray
        self.tray_layout=tray_layout
        self.active_layout=active_layout
        self.sync_placement()
    def sync_placement(self):
        if self.tray_layout is None or self.active_layout is None:
            return
        active=self.controller.state != "idle"
        target=self.active_layout if active else self.tray_layout
        if target.indexOf(self) >= 0:
            return
        returning=not active and self.active_layout.indexOf(self) >= 0
        target.addWidget(self)
        self.show()
        if returning and not self.tray.content.isHidden():
            self.tray.toggle()
    def refresh(self):
        state=self.controller.state
        self.sync_placement()
        self.setIcon(self.green if state == "recording" else self.red)
        self.setEnabled(state != "stopping")
        key={
            "idle": "Start screen recording",
            "starting": "Cancel screen recording",
            "recording": "Stop screen recording",
            "stopping": "Finishing screen recording",
        }[state]
        label=i18n_text(key)
        self.setToolTip(label)
        self.setAccessibleName(label)
class DesktopRecorder(QObject):
    def __init__(self,button):
        super().__init__(button)
        self.button=button
        self.state= "idle"
        self.quality=session_get("recorder_quality")
        if self.quality not in ("low", "medium", "high"):
            self.quality= "high"
        self.show_pointer=session_get("recorder_show_pointer") != "0"
        self.session=self.capture=self.recorder=self.audio=None
        self.destination=None
        self.failed=False
        self.started=False
        self.requested=False
        self.shutdown_loop=None
        self.poll_timer=QTimer(self)
        self.poll_timer.timeout.connect(self.poll)
        self.start_timeout=QTimer(self)
        self.start_timeout.setSingleShot(True)
        self.start_timeout.timeout.connect(self.start_timed_out)
        QApplication.instance().aboutToQuit.connect(self.shutdown)
    def save_option(self,key,value):
        try:
            session_set(key,value)
        except OSError as error:
            log_warning("recorder",str(error))
    def set_quality(self,quality):
        if self.state == "idle" and quality in ("low", "medium", "high"):
            self.quality=quality
            self.save_option("recorder_quality",quality)
    def set_show_pointer(self,visible):
        self.show_pointer=bool(visible)
        if self.capture is not None:
            self.capture.show_pointer=self.show_pointer
        self.save_option("recorder_show_pointer", "1" if self.show_pointer else "0")
    def set_state(self,state):
        self.state=state
        self.button.refresh()
    def toggle(self,checked=False):
        if self.state == "idle":
            self.start()
        elif self.state in ("starting", "recording"):
            self.stop()
    def start(self):
        if self.state != "idle":
            return
        self.failed=self.started=self.requested=False
        self.audio_warned=False
        try:
            from PyQt6.QtMultimedia import QMediaCaptureSession,QMediaFormat,QMediaRecorder
            host=self.button.window()
            if host is None:
                raise RuntimeError(i18n_text("Screen recording unavailable"))
            self.destination=recorder_destination()
            fmt=QMediaFormat(QMediaFormat.FileFormat.MPEG4)
            supported=fmt.supportedVideoCodecs(QMediaFormat.ConversionMode.Encode)
            codecs=QMediaFormat.VideoCodec
            codec=next((item for item in (codecs.MPEG4,codecs.H264,codecs.H265)
                        if item in supported),None)
            if codec is None:
                raise RuntimeError(i18n_text("MP4 recording unavailable"))
            fmt.setVideoCodec(codec)
            self.session=QMediaCaptureSession(self)
            self.capture=recorder_helper("video").WidgetCapture(
                host,self.session,quality=self.quality,show_pointer=self.show_pointer)
            self.recorder=QMediaRecorder(self.session)
            self.session.setVideoFrameInput(self.capture.input)
            self.session.setRecorder(self.recorder)
            try:
                self.audio=recorder_helper("audio").SpeakerMonitor(self.session)
                codecs=fmt.supportedAudioCodecs(QMediaFormat.ConversionMode.Encode)
                if QMediaFormat.AudioCodec.AAC in codecs and self.audio.start():
                    fmt.setAudioCodec(QMediaFormat.AudioCodec.AAC)
                    self.session.setAudioBufferInput(self.audio.input)
                else:
                    self.audio.stop()
                    log_warning("recorder",i18n_text("Speaker audio unavailable"))
            except (ImportError,RuntimeError,OSError,AttributeError,TypeError) as error:
                if self.audio is not None:
                    self.audio.stop()
                log_warning("recorder",i18n_text("Speaker audio unavailable"))
            self.recorder.setMediaFormat(fmt)
            self.recorder.setEncodingMode(QMediaRecorder.EncodingMode.AverageBitRateEncoding)
            self.recorder.setVideoBitRate(self.capture.bitrate)
            self.recorder.setAudioBitRate(128000)
            self.recorder.setVideoResolution(self.capture.target)
            self.recorder.setVideoFrameRate(30.0)
            self.recorder.setOutputLocation(QUrl.fromLocalFile(str(self.destination)))
            self.set_state("starting")
            self.start_timeout.start(60000)
            self.poll_timer.start(100)
            self.capture.start()
            self.poll()
        except (ImportError,OSError,RuntimeError,AttributeError,TypeError) as error:
            self.fail(str(error))
    def poll(self):
        capture,recorder=self.capture,self.recorder
        if capture is None or recorder is None or self.state == "idle":
            return
        try:
            if self.audio is not None and getattr(self.audio,"failed",False) and not self.audio_warned:
                self.audio_warned=True
                log_warning("recorder",i18n_text("Speaker audio unavailable"))
            for backend in (capture,recorder):
                error=backend.error()
                if not self.failed and getattr(error, "value",error) != 0:
                    self.fail(backend.errorString() or
                              i18n_text("Screen recording unavailable"))
                    return
            states=recorder.RecorderState
            if self.state == "stopping":
                if recorder.recorderState() == states.StoppedState:
                    self.finish()
                return
            active=capture.isActive()
            if self.state == "starting" and active and not self.requested:
                self.requested=True
                recorder.record()
            status=recorder.recorderState()
            if self.state == "starting" and status == states.RecordingState:
                self.start_timeout.stop()
                self.started=True
                self.set_state("recording")
            elif self.state == "recording":
                if not active or status == states.StoppedState:
                    self.fail(i18n_text("Screen recording stopped unexpectedly"))
        except (RuntimeError,OSError,TypeError,AttributeError) as error:
            if self.state == "stopping":
                self.failed=True
                log_warning("recorder",str(error))
                self.finish()
            else:
                self.fail(str(error))
    def start_timed_out(self):
        if self.state == "starting":
            self.fail(i18n_text("Screen recording unavailable"))
    def fail(self,message):
        if self.failed:
            return
        self.failed=True
        log_warning("recorder",message)
        if self.state == "idle":
            self.finish()
        else:
            self.stop()
    def stop(self):
        if self.state == "idle":
            return
        self.start_timeout.stop()
        self.set_state("stopping")
        recorder=self.recorder
        if self.capture is not None:
            self.capture.stop()
        if self.audio is not None:
            self.audio.stop()
        if recorder is None or recorder.recorderState() == recorder.RecorderState.StoppedState:
            self.finish()
        else:
            recorder.stop()
            if self.recorder is recorder and recorder.recorderState() == recorder.RecorderState.StoppedState:
                self.finish()
    def finish(self):
        session,capture,recorder,audio=self.session,self.capture,self.recorder,self.audio
        self.session=self.capture=self.recorder=self.audio=None
        self.start_timeout.stop()
        self.poll_timer.stop()
        if audio is not None:
            audio.stop()
        if capture is not None:
            capture.blockSignals(True)
            capture.stop()
        if recorder is not None:
            recorder.blockSignals(True)
        if session is not None:
            session.deleteLater()
        path,self.destination=self.destination,None
        if path is not None and self.started and not self.failed:
            try:
                if path.is_file() and path.stat().st_size:
                    log_info("recorder",path.name)
                else:
                    log_warning("recorder",i18n_text("Cannot save screen recording"))
            except OSError as error:
                log_warning("recorder",str(error))
        self.set_state("idle")
        if self.shutdown_loop is not None:
            self.shutdown_loop.quit()
    def shutdown(self):
        if self.state == "idle":
            return
        self.stop()
        if self.state == "stopping" and self.recorder is not None:
            loop=QEventLoop()
            self.shutdown_loop=loop
            QTimer.singleShot(5000,loop.quit)
            try:
                if self.state == "stopping":
                    loop.exec()
            finally:
                self.shutdown_loop=None
def recorder_attach(taskbar):
    for tray in taskbar.findChildren(QWidget):
        if type(tray).__name__ != "Tasktray":
            continue
        content=getattr(tray, "content",None)
        if not isinstance(content,QWidget):
            return
        layout=content.layout()
        if layout is None:
            return
        area=getattr(taskbar, "areas",{}).get("tasktray")
        active_layout=area.layout() if area is not None else None
        button=taskbar.findChild(RecorderButton, "desktopRecorder")
        if button is None:
            button=RecorderButton(content)
        if active_layout is None:
            if layout.indexOf(button) < 0:
                layout.addWidget(button)
        else:
            button.set_locations(tray,layout,active_layout)
        return
