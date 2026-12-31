import os
import shutil
from pathlib import Path
from PyQt6.QtCore import QDir,QObject,QProcess,QTimer,Qt,QSortFilterProxyModel,pyqtSignal
from PyQt6.QtGui import QColor,QBrush,QFileSystemModel
from PyQt6.QtWidgets import QApplication
from i18n import i18n_app
tr=i18n_app("develop/ide")
def path_key(path):
    return os.path.normcase(os.path.abspath(os.fspath(path)))
def porcelain_status(data,root):
    fields=data.split(b"\0")
    result={}
    i=0
    while i<len(fields):
        field=fields[i]
        i+=1
        if len(field)<4 or field[2:3]!=b" ":
            continue
        code=field[:2].decode("ascii","replace")
        path=path_key(root/os.fsdecode(field[3:]))
        result[path]=code
        if "R" in code or "C" in code:
            if i<len(fields):
                i+=1
    return result
def git_kind(code):
    if code in {"DD","AU","UD","UA","DU","AA","UU"}:
        return "conflict"
    if code=="??" or "A" in code:
        return "added"
    if "D" in code:
        return "deleted"
    return "modified"
def git_color(kind,dark):
    colors={"unsaved":("#a66b00","#ffe066"),"added":("#187b38","#a6e22e"),
            "modified":("#b65a00","#ffb65c"),"deleted":("#b52535","#ff6787"),
            "conflict":("#a1329b","#ed91ed")}
    return QColor(colors[kind][int(dark)])
class ProjectModel(QFileSystemModel):
    def __init__(self,parent=None):
        super().__init__(parent)
        self.setReadOnly(True)
        self.setFilter(QDir.Filter.AllDirs|QDir.Filter.Files|QDir.Filter.NoDotAndDotDot|QDir.Filter.Hidden)
        self.statuses={}
        self.unsaved=set()
    def update_status(self,statuses,unsaved):
        changed={path for path in self.statuses.keys()|statuses.keys() if self.statuses.get(path)!=statuses.get(path)} | (self.unsaved ^ set(unsaved))
        self.statuses=dict(statuses)
        self.unsaved=set(unsaved)
        for path in changed:
            index=self.index(path)
            if index.isValid():
                self.dataChanged.emit(index,index,[Qt.ItemDataRole.ForegroundRole,Qt.ItemDataRole.ToolTipRole])
    def data(self,index,role=Qt.ItemDataRole.DisplayRole):
        if index.isValid() and index.column()==0 and role in (Qt.ItemDataRole.ForegroundRole,Qt.ItemDataRole.ToolTipRole):
            path=path_key(self.filePath(index))
            code=self.statuses.get(path)
            dirty=path in self.unsaved
            if dirty or code:
                if role==Qt.ItemDataRole.ForegroundRole:
                    dark=QApplication.palette().base().color().lightness()<128
                    return QBrush(git_color("unsaved" if dirty else git_kind(code),dark))
                return tr("Unsaved")+(f" · Git {code}" if code else "") if dirty else f"Git {code}"
        return super().data(index,role)
class GitMonitor(QObject):
    changed=pyqtSignal(object,object)
    def __init__(self,parent=None):
        super().__init__(parent)
        self.folder=None
        self.repo=None
        self.statuses={}
        self.process=None
        self.generation=0
        self.git=shutil.which("git")
        self.timer=QTimer(self)
        self.timer.setInterval(2000)
        self.timer.timeout.connect(self.refresh)
    def set_folder(self,folder):
        self.generation+=1
        self.cancel()
        self.folder=Path(folder) if folder else None
        self.repo=None
        self.statuses={}
        self.changed.emit(None,{})
        if self.folder and self.git:
            self.timer.start()
            self.refresh()
        else:
            self.timer.stop()
    def refresh(self):
        if not self.git or self.folder is None or self.process is not None:
            return
        if self.repo is None:
            self.run(["rev-parse","--show-toplevel"],self.discovered)
        else:
            self.run(["status","--porcelain=v1","-z","--untracked-files=all","--","."],self.received)
    def run(self,args,callback):
        process=QProcess(self)
        self.process=process
        generation=self.generation
        process.setWorkingDirectory(str(self.folder))
        timeout=QTimer(process)
        timeout.setSingleShot(True)
        timeout.timeout.connect(process.kill)
        def done(ok):
            if self.process is not process:
                process.deleteLater()
                return
            timeout.stop()
            self.process=None
            data=bytes(process.readAllStandardOutput())
            process.deleteLater()
            if generation==self.generation:
                callback(data if ok else None)
        process.finished.connect(lambda code,status:done(code==0 and status==QProcess.ExitStatus.NormalExit))
        process.errorOccurred.connect(lambda error:done(False) if error==QProcess.ProcessError.FailedToStart else None)
        process.start(self.git,["--no-optional-locks"]+args)
        timeout.start(8000)
    def discovered(self,data):
        if data:
            self.repo=Path(os.fsdecode(data.rstrip(b"\r\n")))
            self.refresh()
        else:
            self.changed.emit(None,{})
    def received(self,data):
        if data is None:
            self.repo=None
            self.statuses={}
        else:
            self.statuses=porcelain_status(data,self.repo)
        self.changed.emit(self.repo,self.statuses.copy())
    def cancel(self):
        if self.process is not None:
            process=self.process
            self.process=None
            process.kill()
    def shutdown(self):
        self.generation+=1
        self.timer.stop()
        if self.process is not None:
            process=self.process
            self.process=None
            process.kill()
            process.waitForFinished(300)
class ProjectProxy(QSortFilterProxyModel):
    def filterAcceptsRow(self,row,parent):
        index=self.sourceModel().index(row,0,parent)
        return self.sourceModel().fileName(index)!=".git"
    def filePath(self,index):
        return self.sourceModel().filePath(self.mapToSource(index))
