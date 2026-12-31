import os
import shutil
import tempfile
from pathlib import Path
from PyQt6.QtGui import QKeySequence
from PyQt6.QtWidgets import QLabel
from dialogs import DialogsFile,DialogsMessage,dialogs_print
from i18n import i18n_text
from icons import icons_get
from log import log_warning
from windows import WindowsFrame,windows_manager
def document_read(path,limit):
    path=Path(path)
    if not path.is_file():
        raise ValueError(f"not a file: {path}")
    with path.open("rb") as stream:
        data=stream.read(limit + 1)
    if len(data) > limit:
        raise ValueError(f"file too large: {path.name}")
    return data
def document_temporary(target):
    handle,name=tempfile.mkstemp(
        dir=target.parent,suffix=target.suffix
    )
    os.close(handle)
    return Path(name)
def document_mode(target,temporary):
    if target.exists():
        shutil.copymode(target,temporary)
        return
    mask=os.umask(0)
    os.umask(mask)
    os.chmod(temporary,0o666 & ~mask)
def document_replace(path,writer):
    target=Path(path).resolve()
    temporary=document_temporary(target)
    try:
        writer(temporary)
        document_mode(target,temporary)
        os.replace(temporary,target)
    finally:
        temporary.unlink(missing_ok=True)
def document_open(window,path):
    windows_manager().open(window)
    if path:
        window.load_path(Path(path))
    return window
class DocumentWindow(WindowsFrame):
    title_key= ""
    filters=None
    def __init__(self):
        super().__init__(i18n_text(self.title_key))
        self.path=None
        self.file_path=None
        self.modified=False
        self.discarding=False
        self.host_was_full=False
        self.status_label=QLabel()
        self.status_bar.addPermanentWidget(self.status_label)
    def add_file_actions(self,new_name=None,search=False):
        entries=[]
        if new_name:
            entries.append((new_name,self.new_file, "file"))
        entries += [
            ("Open",self.open_file, "open"),
            ("Save",self.save_file, "save"),
            ("Save as",self.save_file_as,None),
        ]
        if search:
            entries.append(("Search",self.search,None))
        entries += [
            ("Close",self.close_file,None),
            ("Print",self.print_file,None),
            ("Exit",self.close_window,None),
        ]
        for name,callback,icon in entries:
            image=icons_get(icon) if icon else None
            self.add_action("File",name,callback,image)
    def add_edit_actions(self,target):
        for name,callback in (
            ("Copy",target.copy),
            ("Cut",target.cut),
            ("Paste",target.paste),
            ("Undo",target.undo),
            ("Redo",target.redo),
        ):
            self.add_action("Edit",name,callback)
    def add_keyed_action(self,menu,name,callback,keys):
        action=self.add_action(menu,name,callback)
        action.setShortcuts([QKeySequence(key) for key in keys])
        return action
    def add_zoom_actions(self,step,reset):
        self.add_keyed_action(
            "View", "Zoom ++",lambda:step(1),["Ctrl+=", "Ctrl++"]
        )
        self.add_keyed_action(
            "View", "Zoom --",lambda:step(-1),["Ctrl+-"]
        )
        self.add_keyed_action("View", "Zoom reset",reset,["Ctrl+0"])
    def add_fullscreen_action(self):
        self.add_action("View", "Fullscreen",self.toggle_fullscreen)
    def enter_fullscreen(self,host):
        self.host_was_full=host.isFullScreen()
        host.showFullScreen()
        if not self.maximized:
            self.toggle_maximize()
    def leave_fullscreen(self,host):
        if not self.host_was_full:
            host.showMaximized()
        if self.maximized:
            self.toggle_maximize()
    def toggle_fullscreen(self):
        host=self.window()
        if self.maximized and host.isFullScreen():
            self.leave_fullscreen(host)
        else:
            self.enter_fullscreen(host)
    def refresh_title(self):
        name=self.path.name if self.path else None
        title=name or i18n_text(self.title_key)
        self.file_path=self.path
        self.set_title(f"• {title}" if self.modified else title)
    def mark(self,modified=True):
        self.modified=modified
        self.refresh_title()
    def warn(self,error):
        log_warning(i18n_text(self.title_key),str(error))
    def confirm(self,action):
        if not self.modified:
            action()
            return
        DialogsMessage(
            self,
            i18n_text(self.title_key),
            i18n_text("Discard changes?"),
            True,
        ).launch(lambda accepted:accepted and action())
    def can_close(self):
        if self.discarding or not self.modified:
            return True
        self.confirm(self.discard_close)
        return False
    def discard_close(self):
        self.discarding=True
        self.close_window()
    def reset_document(self):
        self.clear()
        self.path=None
        self.mark(False)
    def new_file(self):
        self.confirm(self.reset_document)
    def close_file(self):
        if self.path is None and not self.modified:
            self.close_window()
            return
        self.confirm(self.reset_document)
    def load_path(self,path):
        try:
            self.load(path)
        except (OSError,ValueError) as error:
            self.warn(error)
            return False
        self.path=path
        self.mark(False)
        return True
    def choose_open(self):
        dialog=DialogsFile(
            self,
            i18n_text("Open"),
            filters=self.filters,
            folder=self.path.parent if self.path else None,
        )
        dialog.launch(lambda path:path and self.load_path(path))
    def open_file(self):
        self.confirm(self.choose_open)
    def store_path(self,path):
        try:
            self.store(path)
        except (OSError,ValueError) as error:
            self.warn(error)
            return False
        self.path=path
        self.mark(False)
        return True
    def save_file(self):
        if self.path is None:
            self.save_file_as()
            return
        self.store_path(self.path)
    def save_file_as(self):
        dialog=DialogsFile(
            self,
            i18n_text("Save as"),
            "save",
            folder=self.path.parent if self.path else None,
        )
        if self.path:
            dialog.name.setText(self.path.name)
        dialog.launch(lambda path:path and self.store_path(path))
    def print_file(self):
        dialogs_print(self,self.render_page)
