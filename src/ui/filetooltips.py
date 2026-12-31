import os
import stat
import threading
import time
from pathlib import Path
from PyQt6 import sip
from PyQt6.QtCore import QEvent,QObject,QRunnable,QThreadPool,Qt,pyqtSignal
from PyQt6.QtGui import QCursor
from PyQt6.QtWidgets import QApplication,QAbstractItemView,QToolTip,QWidget
from i18n import i18n_text
def file_details(path,cancel=None):
    path=Path(path)
    try:
        info=path.lstat()
    except OSError:
        return None
    if not stat.S_ISDIR(info.st_mode):
        return info.st_size,None,False
    total=count=0
    partial=False
    stack=[path]
    while stack:
        if cancel is not None and cancel.is_set():
            return None
        try:
            with os.scandir(stack.pop()) as entries:
                for entry in entries:
                    if cancel is not None and cancel.is_set():
                        return None
                    try:
                        if getattr(entry,"is_junction",lambda:False)():
                            continue
                        if entry.is_dir(follow_symlinks=False):
                            stack.append(entry.path)
                        elif entry.is_file(follow_symlinks=False):
                            total+=entry.stat(follow_symlinks=False).st_size
                            count+=1
                    except OSError:
                        partial=True
        except OSError:
            partial=True
    return total,count,partial
class DetailsSignals(QObject):
    done=pyqtSignal(object,object)
class DetailsJob(QRunnable):
    def __init__(self,path,cancel,signals):
        super().__init__()
        self.path,self.cancel,self.signals=path,cancel,signals
    def run(self):
        result=file_details(self.path,self.cancel)
        if not self.cancel.is_set():
            self.signals.done.emit(self.path,result)
class FileTooltip(QObject):
    def __init__(self,widget,lookup):
        super().__init__(widget)
        self.widget,self.lookup=widget,lookup
        self.path=None
        self.cancel=None
        self.cache={}
        self.signals=DetailsSignals()
        self.signals.done.connect(self.completed)
        self.pool=QThreadPool.globalInstance()
        widget.setMouseTracking(True)
        widget.installEventFilter(self)
        widget.destroyed.connect(self.stop)
    def stop(self,*args):
        if self.cancel:
            self.cancel.set()
        self.path=None
    def text(self,result):
        if result is None:
            return i18n_text("Size unavailable")
        size,count,partial=result
        text=f"{i18n_text('Size')}: {size/1024:,.2f} KiB"
        if count is not None:
            text+=f"\n{i18n_text('Files')}: {count:,}"
        if partial:
            text+="\n"+i18n_text("Some items could not be read")
        return text
    def completed(self,path,result):
        if len(self.cache)>=64:
            self.cache.pop(next(iter(self.cache)))
        self.cache[path]=(time.monotonic(),result)
        if self.path!=path or self.widget.isHidden():
            return
        self.path=None
        point=self.widget.mapFromGlobal(QCursor.pos())
        hovered=self.lookup(point) if self.widget.rect().contains(point) else None
        if hovered is not None and Path(hovered)==path:
            QToolTip.showText(QCursor.pos(),self.text(result),self.widget)
    def eventFilter(self,watched,event):
        if event.type()==QEvent.Type.ToolTip:
            target=self.lookup(event.pos())
            if target is None:
                self.stop()
                return False
            path=Path(target)
            cached=self.cache.get(path)
            if cached and time.monotonic()-cached[0]<10:
                QToolTip.showText(event.globalPos(),self.text(cached[1]),self.widget)
                return True
            if self.path!=path:
                self.stop()
                self.path=path
                self.cancel=threading.Event()
                self.pool.start(DetailsJob(path,self.cancel,self.signals))
            QToolTip.showText(event.globalPos(),i18n_text("Calculating size…"),self.widget)
            return True
        if event.type()==QEvent.Type.MouseMove and self.path is not None:
            target=self.lookup(event.position().toPoint())
            if target is None or Path(target)!=self.path:
                self.stop()
                QToolTip.hideText()
        if event.type() in (QEvent.Type.Leave,QEvent.Type.Hide,QEvent.Type.MouseButtonPress):
            self.stop()
        return False
def attach_file_tooltip(widget,lookup):
    if not hasattr(widget,"_coubicals_file_tooltip"):
        widget._coubicals_file_tooltip=FileTooltip(widget,lookup)
def attach_model_tooltip(view):
    def lookup(point):
        index=view.indexAt(point)
        model=view.model()
        if index.isValid() and model is not None and callable(getattr(model,"filePath",None)):
            return model.filePath(index.siblingAtColumn(0))
        return None
    attach_file_tooltip(view.viewport(),lookup)
class FileTooltipSetup(QObject):
    """Attach to existing desktop/explorer views without replacing their code."""
    def inspect(self,widget):
        if not isinstance(widget,QWidget) or sip.isdeleted(widget):
            return
        if type(widget).__name__=="Desktop" and callable(getattr(widget,"item_at",None)):
            attach_file_tooltip(widget,widget.item_at)
        elif isinstance(widget,QAbstractItemView):
            if type(widget).__name__ in ("FilemanagerIconView","FilemanagerDetailView"):
                attach_model_tooltip(widget)
            elif type(widget).__name__=="FilemanagerSidebar":
                def lookup(point,view=widget):
                    item=view.itemAt(point)
                    return item.data(Qt.ItemDataRole.UserRole) if item is not None else None
                attach_file_tooltip(widget.viewport(),lookup)
            else:
                parent=widget.parentWidget()
                while parent is not None:
                    if type(parent).__name__=="FilemanagerTab":
                        if getattr(parent,"results",None) is widget:
                            def lookup(point,view=widget):
                                item=view.itemAt(point)
                                return item.text() if item is not None else None
                            attach_file_tooltip(widget.viewport(),lookup)
                        break
                    parent=parent.parentWidget()
    def eventFilter(self,watched,event):
        if event.type() in (QEvent.Type.Show,QEvent.Type.Polish):
            self.inspect(watched)
        return False
def filetooltips_setup():
    app=QApplication.instance()
    if app is None:
        return
    if not hasattr(filetooltips_setup,"filter"):
        filetooltips_setup.filter=FileTooltipSetup(app)
        app.installEventFilter(filetooltips_setup.filter)
    for widget in app.allWidgets():
        filetooltips_setup.filter.inspect(widget)
