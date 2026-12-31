import codecs
import json
import os
import sys
import signal
from pathlib import Path
from PyQt6.QtCore import QObject,QPointF,QProcess,QTimer,Qt,pyqtSignal
from PyQt6.QtGui import QColor,QIcon,QPainter,QPen,QPixmap,QPolygonF
from PyQt6.QtWidgets import QDialog,QDialogButtonBox,QFormLayout,QLabel,QLineEdit,QVBoxLayout
from i18n import i18n_app
from session import session_get,session_set
tr=i18n_app("develop/ide")
BUTTONS=("Play",)
def command_icon(key):
    pix=QPixmap(24,24)
    pix.fill(Qt.GlobalColor.transparent)
    color=QColor("#ffffff" if session_get("theme")=="dark" else "#000000")
    p=QPainter(pix)
    try:
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        pen=QPen(color,2)
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
        p.setPen(pen)
        p.setBrush(Qt.BrushStyle.NoBrush)
        if key=="Build":
            p.drawLine(6,21,15,12)
            p.drawPolygon(QPolygonF([QPointF(x,y) for x,y in ((8,4),(12,2),(22,12),(18,16))]))
        elif key=="Clean":
            p.drawLine(17,3,11,13)
            p.drawPolygon(QPolygonF([QPointF(x,y) for x,y in ((8,11),(14,15),(10,22),(3,17))]))
            p.drawLine(8,15,5,19)
            p.drawLine(11,17,8,21)
        elif key=="Play":
            p.setBrush(color)
            p.drawPolygon(QPolygonF([QPointF(6,3),QPointF(21,12),QPointF(6,21)]))
        elif key=="Debug":
            p.drawEllipse(7,7,10,13)
            p.drawArc(9,3,6,6,0,180*16)
            p.drawLine(12,9,12,19)
            for y in (10,14,18):
                p.drawLine(3,y-2,7,y)
                p.drawLine(17,y,21,y-2)
        else:
            p.setBrush(color)
            p.drawRect(5,5,14,14)
    finally:
        p.end()
    return QIcon(pix)
def command_map(folder):
    try:
        data=json.loads(session_get("ide_commands") or "{}")
        values=data.get(str(Path(folder).resolve()),{})
        return {key:str(values.get(key,values.get("Run",""))) for key in BUTTONS}
    except (ValueError,TypeError,AttributeError):
        return dict.fromkeys(BUTTONS,"")
def save_commands(folder,values):
    try:
        data=json.loads(session_get("ide_commands") or "{}")
        if not isinstance(data,dict):
            data={}
    except (ValueError,TypeError):
        data={}
    data[str(Path(folder).resolve())]={key:values.get(key,"").strip() for key in BUTTONS}
    session_set("ide_commands",json.dumps(data,ensure_ascii=False))
class CommandDialog(QDialog):
    def __init__(self,owner,values):
        super().__init__(owner)
        self.setWindowTitle(tr("Play command"))
        self.resize(600,230)
        layout=QVBoxLayout(self)
        explanation=QLabel(tr("The command runs in the selected project folder. Leave it empty to disable Play."))
        explanation.setWordWrap(True)
        layout.addWidget(explanation)
        form=QFormLayout()
        self.fields={}
        for key in BUTTONS:
            field=QLineEdit(values.get(key,""))
            field.setPlaceholderText(tr("Shell command"))
            form.addRow(tr(key),field)
            self.fields[key]=field
        layout.addLayout(form)
        buttons=QDialogButtonBox(QDialogButtonBox.StandardButton.Ok|QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)
    def values(self):
        return {key:field.text().strip() for key,field in self.fields.items()}
class CommandRunner(QObject):
    output=pyqtSignal(str)
    finished=pyqtSignal(int)
    running=pyqtSignal(bool)
    failed=pyqtSignal()
    def __init__(self,parent=None):
        super().__init__(parent)
        self.process=QProcess(self)
        self.process.setProcessChannelMode(QProcess.ProcessChannelMode.MergedChannels)
        self.process.readyReadStandardOutput.connect(self.read)
        self.process.finished.connect(self.done)
        self.process.errorOccurred.connect(self.error)
        self.decoder=None
        self.stop_timer=QTimer(self)
        self.stop_timer.setSingleShot(True)
        self.stop_timer.timeout.connect(self.force_stop)
        self.group_pid=None
        self.group_mode=False
        if sys.platform!="win32" and hasattr(QProcess,"UnixProcessFlag") and hasattr(QProcess,"setUnixProcessParameters"):
            flag=getattr(QProcess.UnixProcessFlag,"CreateNewSession",None)
            if flag is not None:
                self.process.setUnixProcessParameters(flag)
                self.group_mode=True
        self.process.started.connect(self.started)
    def busy(self):
        return self.process.state()!=QProcess.ProcessState.NotRunning
    def start(self,command,folder):
        if self.busy() or not command.strip():
            return False
        self.decoder=codecs.getincrementaldecoder("utf-8")(errors="replace")
        self.process.setWorkingDirectory(str(folder))
        self.running.emit(True)
        if sys.platform=="win32":
            program=os.environ.get("COMSPEC","cmd.exe")
            self.process.start(program,["/d","/s","/c",command])
        else:
            self.process.start("/bin/sh",["-c",command])
        self.process.closeWriteChannel()
        return True
    def started(self):
        if self.group_mode:
            self.group_pid=int(self.process.processId())
    def signal_group(self,signal_number):
        if self.group_pid:
            try:
                os.killpg(self.group_pid,signal_number)
                return True
            except OSError:
                pass
        return False
    def force_stop(self):
        if not self.signal_group(signal.SIGKILL if sys.platform!="win32" else signal.SIGTERM):
            self.process.kill()
    def read(self):
        data=bytes(self.process.readAllStandardOutput())
        if self.decoder is not None and data:
            self.output.emit(self.decoder.decode(data))
    def done(self,code,status):
        if self.stop_timer.isActive() and self.group_mode:
            self.signal_group(signal.SIGKILL)
        self.stop_timer.stop()
        self.group_pid=None
        self.read()
        if self.decoder is not None:
            self.output.emit(self.decoder.decode(b"",final=True))
            self.decoder=None
        self.running.emit(False)
        self.finished.emit(code if status==QProcess.ExitStatus.NormalExit else -1)
    def error(self,error):
        if error==QProcess.ProcessError.FailedToStart:
            self.running.emit(False)
            self.failed.emit()
    def stop(self):
        if self.busy():
            if not self.signal_group(signal.SIGTERM):
                self.process.terminate()
            self.stop_timer.start(1500)
    def shutdown(self):
        self.stop_timer.stop()
        if self.busy():
            self.force_stop()
            self.process.waitForFinished(1000)
