import importlib.util
import sys
import tarfile
import zipfile
from pathlib import Path
from PyQt6.QtCore import Qt
from PyQt6.QtGui import QKeySequence
from PyQt6.QtWidgets import (
    QAbstractItemView,QComboBox,QHBoxLayout,QHeaderView,QLabel,
    QLineEdit,QPushButton,QTableWidget,QTableWidgetItem,QVBoxLayout,QWidget,
)
from ui.dialogpaths import dialogs_default_folder
from dialogs import DialogsFile,DialogsMessage
from files import files_register
from i18n import i18n_app,i18n_subscribe
from windows import WindowsFrame,windows_manager
i18n_text=i18n_app("utility/archive")
def archive_codec():
    name= "coubicals_archive_codec"
    if name not in sys.modules:
        path=Path(__file__).with_name("archive") / "codec.py"
        spec=importlib.util.spec_from_file_location(name,path)
        module=importlib.util.module_from_spec(spec)
        sys.modules[name]=module
        try:
            spec.loader.exec_module(module)
        except Exception:
            sys.modules.pop(name,None)
            raise
    return sys.modules[name]
codec=archive_codec()
ARCHIVE_FILTERS=codec.FILTERS
ARCHIVE_ERRORS=(OSError,ValueError,RuntimeError,tarfile.TarError,zipfile.BadZipFile)
class ArchiveFilesDialog(DialogsFile):
    def __init__(self,owner,folder):
        super().__init__(owner,i18n_text("Add files"), "open",folder=folder)
        self.view.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
    def value(self):
        return [Path(self.model.filePath(index)) for index in
                self.view.selectionModel().selectedRows(0)
                if Path(self.model.filePath(index)).is_file()]
    def check_open(self):
        return bool(self.value())
class ArchiveWindow(WindowsFrame):
    icon_name= "folder"
    def __init__(self,path=None):
        super().__init__(i18n_text("Archive manager"))
        self.path=None
        self.kind= "zip"
        self.source_password=None
        self.source_hidden=False
        self.source_encrypted=False
        self.locked_path=None
        self.locked_hidden=False
        self.loading=False
        self.entries=[]
        self.pending={}
        self.dirty=False
        self.discard_close=False
        self.confirming=False
        self.setAcceptDrops(True)
        self.table=QTableWidget(0,3)
        self.table.setHorizontalHeaderLabels([
            i18n_text("Name"),i18n_text("Size"),i18n_text("Compressed size"),
        ])
        self.table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        header=self.table.horizontalHeader()
        header.setStretchLastSection(False)
        header.setSectionResizeMode(QHeaderView.ResizeMode.Interactive)
        header.resizeSection(0,320)
        header.resizeSection(1,100)
        header.resizeSection(2,130)
        self.table.setHorizontalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
        panel=QWidget()
        layout=QVBoxLayout(panel)
        layout.setContentsMargins(2,2,2,2)
        layout.addWidget(self.build_options())
        layout.addWidget(self.build_unlock())
        layout.addWidget(self.table,1)
        self.set_work(panel)
        self.add_action("File", "New archive",self.new_archive)
        self.add_action("File", "Open",self.open_archive)
        self.add_action("File", "Add files",self.add_files)
        self.add_action("File", "Save",self.save).setShortcut(QKeySequence("Ctrl+S"))
        self.add_action("File", "Save as",self.save_as).setShortcut(QKeySequence("Ctrl+Shift+S"))
        self.add_action("File", "Extract all",self.extract_all)
        self.add_action("File", "Extract selected",self.extract_selected)
        self.add_action("File", "Close",self.close_window)
        self.refresh()
        i18n_subscribe(self.retranslate)
        if path:
            self.load(path)
    def build_options(self):
        panel=QWidget()
        layout=QVBoxLayout(panel)
        layout.setContentsMargins(2,2,2,2)
        row=QHBoxLayout()
        self.format_label=QLabel(i18n_text("Archive format"))
        row.addWidget(self.format_label)
        self.format_box=QComboBox()
        for key,label in (("zip","ZIP (.zip)"),("7z","7-Zip (.7z)"),
                           ("tar","TAR (.tar)"),("tar.gz","TAR.GZ (.tar.gz)")):
            self.format_box.addItem(label,key)
        row.addWidget(self.format_box)
        self.encryption_label=QLabel(i18n_text("Protection"))
        row.addWidget(self.encryption_label)
        self.protection=QComboBox()
        for key,label in (("none","No password"),("password","Password protected"),
                          ("hidden","Password + hide filenames (7z only)")):
            self.protection.addItem(i18n_text(label),key)
        row.addWidget(self.protection)
        row.addStretch(1)
        layout.addLayout(row)
        self.password_panel=QWidget()
        password_row=QHBoxLayout(self.password_panel)
        password_row.setContentsMargins(0,0,0,0)
        self.password_label=QLabel(i18n_text("Password"))
        self.password=QLineEdit()
        self.password.setEchoMode(QLineEdit.EchoMode.Password)
        self.password_confirm_label=QLabel(i18n_text("Confirm password"))
        self.password_confirm=QLineEdit()
        self.password_confirm.setEchoMode(QLineEdit.EchoMode.Password)
        password_row.addWidget(self.password_label)
        password_row.addWidget(self.password,1)
        password_row.addWidget(self.password_confirm_label)
        password_row.addWidget(self.password_confirm,1)
        layout.addWidget(self.password_panel)
        self.protection_hint=QLabel()
        self.protection_hint.setWordWrap(True)
        layout.addWidget(self.protection_hint)
        self.format_box.currentIndexChanged.connect(self.format_changed)
        self.protection.currentIndexChanged.connect(self.protection_changed)
        self.password.textChanged.connect(self.options_changed)
        self.password_confirm.textChanged.connect(self.options_changed)
        self.format_changed()
        return panel
    def build_unlock(self):
        panel=QWidget()
        row=QHBoxLayout(panel)
        row.setContentsMargins(2,2,2,2)
        self.unlock_label=QLabel(i18n_text("Archive password required"))
        self.unlock_password=QLineEdit()
        self.unlock_password.setEchoMode(QLineEdit.EchoMode.Password)
        self.unlock_button=QPushButton(i18n_text("Unlock"))
        self.unlock_cancel=QPushButton(i18n_text("Cancel"))
        self.unlock_password.returnPressed.connect(self.unlock_archive)
        self.unlock_button.clicked.connect(self.unlock_archive)
        self.unlock_cancel.clicked.connect(self.cancel_unlock)
        row.addWidget(self.unlock_label)
        row.addWidget(self.unlock_password,1)
        row.addWidget(self.unlock_button)
        row.addWidget(self.unlock_cancel)
        panel.hide()
        self.unlock_panel=panel
        return panel
    def format_changed(self,*_):
        kind=self.format_box.currentData()
        model=self.protection.model()
        password_allowed=kind in ("zip","7z")
        model.item(1).setEnabled(password_allowed)
        model.item(2).setEnabled(kind == "7z")
        if not password_allowed:
            self.protection.setCurrentIndex(0)
        elif kind == "zip" and self.protection.currentData() == "hidden":
            self.protection.setCurrentIndex(1)
        self.protection.setEnabled(password_allowed)
        self.protection_changed()
    def protection_changed(self,*_):
        protection=self.protection.currentData()
        self.password_panel.setVisible(protection != "none")
        kind=self.format_box.currentData()
        hint= ""
        if kind == "zip" and protection == "password":
            hint=i18n_text("ZIP encrypts file data; filenames remain visible.")
        elif kind == "7z" and protection == "hidden":
            hint=i18n_text("7z encrypts file data and hides filenames.")
        self.protection_hint.setText(hint)
        self.protection_hint.setVisible(bool(hint))
        self.options_changed()
    def options_changed(self,*_):
        if self.loading or not hasattr(self,"unlock_panel"):
            return
        self.refresh()
    def options_dirty(self):
        if self.path is None:
            return False
        expected=self.kind if self.kind in codec.FORMATS else "tar.gz"
        protection= "hidden" if self.source_hidden else "password" if self.source_encrypted else "none"
        return (self.format_box.currentData() != expected or self.protection.currentData() != protection
                or (protection != "none" and self.password.text() != (self.source_password or "")))
    def retranslate(self):
        for widget,key in ((self.format_label,"Archive format"),(self.encryption_label,"Protection"),
                           (self.password_label,"Password"),(self.password_confirm_label,"Confirm password"),
                           (self.unlock_label,"Archive password required"),(self.unlock_button,"Unlock"),
                           (self.unlock_cancel,"Cancel")):
            widget.setText(i18n_text(key))
        for index,key in enumerate(("No password","Password protected","Password + hide filenames (7z only)")):
            self.protection.setItemText(index,i18n_text(key))
        self.table.setHorizontalHeaderLabels([i18n_text("Name"),i18n_text("Size"),i18n_text("Compressed size")])
        self.protection_changed()
        self.refresh()
    def error(self,error):
        if isinstance(error,(tarfile.TarError,zipfile.BadZipFile)):
            message= "Unsupported or damaged archive"
        elif isinstance(error,OSError):
            message=error.strerror or "Cannot save archive"
        else:
            message=str(error)
        DialogsMessage(self,i18n_text("Archive manager"),i18n_text(message or "Unsupported or damaged archive")).launch()
    def refresh(self):
        entries=list(self.entries)
        for name,path in self.pending.items():
            try:
                size=path.stat().st_size
            except OSError:
                size=0
            entries.append((name,size,None))
        name=self.path.name if self.path else i18n_text("Untitled archive")
        self.set_title(f"{'*' if self.dirty or self.options_dirty() else ''}{name} — {i18n_text('Archive manager')}")
        self.table.setRowCount(len(entries))
        for row,(name,size,compressed) in enumerate(entries):
            for column,value in enumerate((name,str(size), "—" if compressed is None else str(compressed))):
                self.table.setItem(row,column,QTableWidgetItem(value))
        self.status_bar.showMessage(f"{len(entries)} {i18n_text('items')}")
    def load(self,path,password=None,hidden=False):
        path=Path(path)
        try:
            info=codec.archive_inspect(path,password,hidden,verify_password=password is not None)
        except codec.PasswordRequired as error:
            self.locked_path=path
            self.locked_hidden=error.hidden
            self.unlock_password.clear()
            self.unlock_panel.show()
            self.unlock_password.setFocus()
            return False
        except ARCHIVE_ERRORS as error:
            self.error(error)
            return False
        self.apply_info(path,info,password)
        return True
    def apply_info(self,path,info,password):
        self.path,self.kind=Path(path),info.kind
        self.entries=[(e.name,e.size,e.compressed) for e in info.entries]
        self.source_password=password if info.encrypted else None
        self.source_encrypted=info.encrypted
        self.source_hidden=info.hidden
        self.pending.clear()
        self.dirty=False
        self.loading=True
        try:
            kind=info.kind if info.kind in codec.FORMATS else "tar.gz"
            self.format_box.setCurrentIndex(self.format_box.findData(kind))
            protection= "hidden" if info.hidden else "password" if info.encrypted else "none"
            self.protection.setCurrentIndex(self.protection.findData(protection))
            self.password.setText(self.source_password or "")
            self.password_confirm.setText(self.source_password or "")
            self.format_changed()
        finally:
            self.loading=False
        self.cancel_unlock()
        self.refresh()
    def unlock_archive(self,*_):
        if self.locked_path is None:
            return
        password=self.unlock_password.text()
        if not password:
            return
        path,hidden=self.locked_path,self.locked_hidden
        if not self.load(path,password,hidden):
            self.unlock_password.clear()
            self.unlock_password.setFocus()
    def cancel_unlock(self,*_):
        self.locked_path=None
        self.locked_hidden=False
        self.unlock_password.clear()
        self.unlock_panel.hide()
    def after_discard(self,callback):
        if not self.dirty and not self.options_dirty():
            callback()
            return
        if self.confirming:
            return
        self.confirming=True
        def finished(accepted):
            self.confirming=False
            if accepted:
                callback()
        DialogsMessage(self,i18n_text("Archive manager"),
                       i18n_text("Discard unsaved archive changes?"),cancel=True).launch(finished)
    def can_close(self):
        if (not self.dirty and not self.options_dirty()) or self.discard_close:
            return True
        def close():
            self.discard_close=True
            self.close_window()
        self.after_discard(close)
        return False
    def open_archive(self):
        def choose():
            DialogsFile(self,i18n_text("Open"), "open",ARCHIVE_FILTERS,
                        folder=self.path.parent if self.path else dialogs_default_folder()).launch(
                            lambda path:path and self.load(path))
        self.after_discard(choose)
    def new_archive(self):
        def reset():
            self.path,self.kind,self.entries=None, "zip",[]
            self.source_password=None
            self.source_encrypted=self.source_hidden=False
            self.pending.clear()
            self.cancel_unlock()
            self.loading=True
            try:
                self.format_box.setCurrentIndex(self.format_box.findData("zip"))
                self.protection.setCurrentIndex(0)
                self.password.clear()
                self.password_confirm.clear()
                self.format_changed()
            finally:
                self.loading=False
            self.dirty=True
            self.refresh()
        self.after_discard(reset)
    def add_files(self):
        ArchiveFilesDialog(self,self.path.parent if self.path else dialogs_default_folder()).launch(
            lambda paths:paths and self.add_paths(paths))
    def add_paths(self,paths):
        existing={name for name,*_ in self.entries} | set(self.pending)
        skipped=[]
        added=0
        for path in paths:
            path=Path(path)
            try:
                if path.is_symlink() or not path.is_file() or path.name.casefold() in {n.casefold() for n in existing} or (
                        self.path and path.resolve() == self.path.resolve()):
                    skipped.append(path.name)
                    continue
                codec.name_parts(path.name)
                self.pending[path.name]=path.resolve()
                existing.add(path.name)
                added += 1
            except (OSError,ValueError):
                skipped.append(path.name)
        if added:
            self.dirty=True
            self.refresh()
        if skipped:
            self.status_bar.showMessage(i18n_text("Skipped missing, duplicate or non-file entries") + ": " + ", ".join(skipped))
    def save(self):
        kind=self.format_box.currentData()
        if self.path is None or kind!=self.kind:
            self.save_as()
        elif self.dirty or self.options_dirty():
            self.save_to(self.path)
    def save_as(self):
        kind=self.format_box.currentData()
        DialogsFile(self,i18n_text("Save as"), "save",
                    ["*"+codec.FORMATS[kind]],
                    folder=self.path.parent if self.path else dialogs_default_folder()).launch(
                        lambda path:path and self.save_to(path))
    def save_to(self,path,confirmed=False):
        kind=self.format_box.currentData()
        protection=self.protection.currentData()
        password=None if protection=="none" else self.password.text()
        hide=protection=="hidden"
        if protection!="none" and not password:
            self.error("Enter a password")
            return False
        if password is not None and password!=self.password_confirm.text():
            self.error("Passwords do not match")
            return False
        original=Path(path)
        target=codec.archive_target(original,kind)
        if target!=original and target.exists() and not confirmed:
            DialogsMessage(self,i18n_text("Save as"),i18n_text("Replace existing file?"),
                           cancel=True).launch(lambda accepted:accepted and self.save_to(target,True))
            return False
        try:
            info=codec.archive_save(target,kind,self.path,self.pending,password,hide,
                                    self.source_password,self.source_hidden)
        except ARCHIVE_ERRORS as error:
            self.error(error)
            return False
        except Exception:
            self.error("Cannot save archive")
            return False
        self.apply_info(target,info,password)
        return True
    def extract(self,selected=None):
        if self.dirty or self.path is None:
            self.error(i18n_text("Save the archive before extracting."))
            return
        def choose(folder):
            if not folder:
                return
            try:
                codec.archive_extract(self.path,folder,selected,self.source_password,self.source_hidden)
                self.status_bar.showMessage(i18n_text("Extraction complete"))
            except ARCHIVE_ERRORS as error:
                self.error(error)
            except Exception:
                self.error("Wrong password or damaged archive")
        DialogsFile(self,i18n_text("Extract to"), "folder",
                    folder=self.path.parent).launch(choose)
    def extract_all(self):
        self.extract()
    def extract_selected(self):
        rows=self.table.selectionModel().selectedRows()
        if rows:
            self.extract([self.table.item(row.row(),0).text() for row in rows])
    def show_about(self):
        from appabout import appabout_show
        appabout_show(self, "utility/archive")
def archive_launch(path=None):
    manager=windows_manager()
    if manager is None:
        return None
    window=manager.open(ArchiveWindow())
    if path:
        window.load(path)
    return window
files_register("archive",archive_launch)
