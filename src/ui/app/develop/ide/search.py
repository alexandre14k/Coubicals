from dialogs import dialogs_question,dialogs_warning
import os
import time
from pathlib import Path
from PyQt6.QtCore import QTimer
from PyQt6.QtGui import QTextCursor
from PyQt6.QtWidgets import (QDialog,QVBoxLayout,QHBoxLayout,QLineEdit,QPushButton,
                             QListWidget,QLabel,QMessageBox)
from i18n import i18n_app
tr=i18n_app("develop/ide")
MAX_MATCHES=10000
def source_paths(folder):
    if folder is not None:
        for root,dirs,files in os.walk(folder,followlinks=False):
            dirs[:]=[d for d in dirs if d!=".git" and not (Path(root)/d).is_symlink()]
            for name in files:
                path=Path(root)/name
                if not path.is_symlink():
                    yield path
def positions(text,pattern):
    start=0
    while pattern:
        index=text.find(pattern,start)
        if index<0:break
        yield index,index+len(pattern)
        start=index+len(pattern)
def qt_offset(text,index):
    return len(text[:index].encode("utf-16-le"))//2
class SearchDialog(QDialog):
    def __init__(self,owner):
        super().__init__(owner)
        self.owner=owner
        self.setWindowTitle(tr("Search and replace"))
        self.resize(760,440)
        layout=QVBoxLayout(self)
        self.pattern=QLineEdit()
        self.pattern.setPlaceholderText(tr("Search pattern"))
        self.replacement=QLineEdit()
        self.replacement.setPlaceholderText(tr("Replacement"))
        layout.addWidget(self.pattern)
        layout.addWidget(self.replacement)
        buttons=QHBoxLayout()
        for label,callback in (("Search",self.scan),("Replace selected",self.replace_selected),
                               ("Replace all",self.replace_all),("Close",self.reject)):
            button=QPushButton(tr(label))
            button.clicked.connect(lambda _,fn=callback:fn())
            buttons.addWidget(button)
        layout.addLayout(buttons)
        self.results=QListWidget()
        self.results.itemDoubleClicked.connect(lambda _:self.navigate())
        layout.addWidget(self.results)
        self.status=QLabel()
        layout.addWidget(self.status)
        self.pattern.returnPressed.connect(self.scan)
        self.timer=QTimer(self)
        self.timer.timeout.connect(self.step)
        self.matches=[]
        self.sources={}
        self.jobs=None
        self.truncated=False
        self.finished.connect(lambda _:self.timer.stop())
        self.pattern.setFocus()
    def candidates(self):
        seen=set()
        for page in self.owner.pages():
            if self.owner.is_source(page):
                seen.add(page.path)
                yield page,page.path
        for path in source_paths(self.owner.folder):
            if path not in seen:
                yield None,path
    def scan(self):
        self.timer.stop()
        self.results.clear()
        self.matches.clear()
        self.sources.clear()
        self.query=self.pattern.text()
        self.truncated=False
        if not self.query:return
        self.jobs=self.candidates()
        self.timer.start(0)
    def step(self):
        deadline=time.monotonic()+.018
        while time.monotonic()<deadline:
            job=next(self.jobs,None)
            if job is None or self.truncated:
                self.timer.stop()
                self.status.setText(f"{len(self.matches)} {tr('Matches')}"+(" — "+tr("Result limit reached") if self.truncated else ""))
                return
            page,path=job
            try:
                if page is not None:
                    text=page.toPlainText()
                else:
                    text=self.owner.editor_module.read_source(path)[0]
            except (OSError,ValueError,RuntimeError,UnicodeError):
                continue
            key=page if page is not None else path
            for a,b in positions(text,self.query):
                if len(self.matches)>=MAX_MATCHES:
                    self.truncated=True
                    break
                self.sources[key]=(page,path,text)
                line=text.count("\n",0,a)+1
                first=text.rfind("\n",0,a)+1
                last=text.find("\n",b)
                self.matches.append((key,a,b))
                self.results.addItem(f"{self.owner.relative_name(path) if path else tr('Untitled')}:{line}: {text[first:last if last>=0 else len(text)][:240]}")
        self.status.setText(f"{len(self.matches)} {tr('Matches')}…")
    def get_page(self,key):
        page,path,original=self.sources[key]
        if page is None:
            if not self.owner.open_path(path):return None
            page=self.owner.current()
        if not self.owner.has_page(page) or not self.owner.is_source(page):return None
        if page.toPlainText()!=original:
            return None
        return page
    def navigate(self):
        row=self.results.currentRow()
        if row<0:return
        key,a,b=self.matches[row]
        page=self.get_page(key)
        if page is None:return
        self.owner.tabs.setCurrentWidget(page)
        text=page.toPlainText()
        cursor=page.textCursor()
        cursor.setPosition(qt_offset(text,a))
        cursor.setPosition(qt_offset(text,b),QTextCursor.MoveMode.KeepAnchor)
        page.setTextCursor(cursor)
        page.centerCursor()
    def apply(self,rows):
        if self.timer.isActive() or getattr(self,"query",None)!=self.pattern.text():return
        groups={}
        for row in rows:
            key,a,b=self.matches[row]
            groups.setdefault(key,[]).append((a,b))
        skipped=0
        for key,spans in groups.items():
            page=self.get_page(key)
            if page is None:
                skipped+=1
                continue
            text=page.toPlainText()
            cursor=page.textCursor()
            cursor.beginEditBlock()
            try:
                for a,b in sorted(spans,reverse=True):
                    cursor.setPosition(qt_offset(text,a))
                    cursor.setPosition(qt_offset(text,b),QTextCursor.MoveMode.KeepAnchor)
                    cursor.insertText(self.replacement.text())
            finally:
                cursor.endEditBlock()
        if skipped:
            dialogs_warning(self,tr("Search"),tr("Changed or unreadable files were skipped"))
        self.scan()
    def replace_selected(self):
        row=self.results.currentRow()
        if row>=0:self.apply([row])
    def replace_all(self):
        if not self.matches or self.timer.isActive() or self.truncated:return
        if dialogs_question(self,tr("Replace all"),tr("Apply replacements in editor tabs? Save the tabs to write changes to disk."))==QMessageBox.StandardButton.Yes:
            self.apply(range(len(self.matches)))
