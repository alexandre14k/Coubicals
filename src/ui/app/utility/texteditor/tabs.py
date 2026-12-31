from dialogs import dialogs_information,dialogs_question,dialogs_warning
import codecs
import os
import tempfile
from pathlib import Path
from PyQt6.QtCore import QTimer,Qt
from PyQt6.QtGui import QKeySequence
from PyQt6.QtWidgets import (
    QLabel,QMessageBox,QPlainTextEdit,QVBoxLayout,QWidget,
)
from ui.dialogpaths import dialogs_default_folder
from dialogs import DialogsFile
from i18n import i18n_app
from icons import icons_get
from iconstyle import action_icon
from windows import WindowsFrame,windows_manager
from fonts import fonts_fixed
from ui.tabs import CoubicalsTabBar,CoubicalsTabs
i18n_text=i18n_app('utility/texteditor')
TEXT_LIMIT=10 * 2**20
def texteditor_read(path):
    path=Path(path)
    if not path.is_file():
        raise ValueError("Not a text file")
    with path.open("rb") as stream:
        data=stream.read(TEXT_LIMIT + 1)
    if len(data) > TEXT_LIMIT or data.startswith((codecs.BOM_UTF32_LE,codecs.BOM_UTF32_BE)):
        raise ValueError("Not a text file")
    encoding= "utf-8"
    if data.startswith((codecs.BOM_UTF16_LE,codecs.BOM_UTF16_BE)):
        encoding= "utf-16-le" if data.startswith(codecs.BOM_UTF16_LE) else "utf-16-be"
        data=data[2:]
    elif data.startswith(codecs.BOM_UTF8):
        encoding= "utf-8-sig"
    try:
        text=data.decode(encoding)
    except UnicodeError as error:
        raise ValueError("Not a text file") from error
    if any((ord(char) < 32 or 127 <= ord(char) <= 159)
           and char not in "\t\r\n\f\v" for char in text):
        raise ValueError("Not a text file")
    newline= "\r\n" if "\r\n" in text else "\r" if "\r" in text and "\n" not in text else "\n"
    return text.replace("\r\n", "\n").replace("\r", "\n"),encoding,newline
def texteditor_write(path,text,encoding,newline):
    path=Path(path).resolve()
    data=text.replace("\n",newline).encode(encoding)
    if encoding == "utf-16-le":
        data=codecs.BOM_UTF16_LE + data
    elif encoding == "utf-16-be":
        data=codecs.BOM_UTF16_BE + data
    fd,temporary=tempfile.mkstemp(prefix=".texteditor-",dir=path.parent)
    try:
        with os.fdopen(fd, "wb") as stream:
            stream.write(data)
        if path.exists():
            os.chmod(temporary,path.stat().st_mode & 0o777)
        os.replace(temporary,path)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)
    return path
class DocumentTabBar(CoubicalsTabBar):
    pass
class TexteditorTabBar(DocumentTabBar):
    pass
class DocumentTabs(CoubicalsTabs):
    """Generic document tabs; retain the image viewer compatibility API."""
    bar_type=DocumentTabBar
    def __init__(self,parent=None):
        super().__init__(parent,new_label="Open")
class DocumentTab(QWidget):
    """Shared legacy page base used by image viewer tabs."""
    def __init__(self,parent=None):
        super().__init__(parent)
        self.path=None
        self.modified=False
class TabbedDocumentWindow(WindowsFrame):
    """Compatibility window for document apps using the shared tab API."""
    title_key= ""
    filters=None
    def __init__(self):
        super().__init__(i18n_text(self.title_key))
        self.path=None
        self.file_path=None
        self.modified=False
        self.last_folder=dialogs_default_folder()
        self.status_label=QLabel()
        self.status_bar.addPermanentWidget(self.status_label)
        self.tabs=DocumentTabs()
        self.tabs.setAcceptDrops(True)
        self.setAcceptDrops(True)
        self.tabs.currentChanged.connect(self._selection_changed)
        self.tabs.tabCloseRequested.connect(self.close_tab)
        self.tabs.newRequested.connect(self.open_file)
        self.set_work(self.tabs)
        for label,direction,key in (
            ("Next tab",1, "Ctrl+Tab"),
            ("Previous tab",-1, "Ctrl+Shift+Tab"),
        ):
            action=self.add_action("View",label,lambda step=direction:self.tabs.step(step))
            action.setShortcuts([QKeySequence(key)])
            action.setShortcutContext(Qt.ShortcutContext.WidgetWithChildrenShortcut)
    def pages(self):
        return [self.tabs.widget(index) for index in range(self.tabs.count())]
    def current_page(self):
        return self.tabs.currentWidget()
    def select_page(self,page):
        index=self.tabs.indexOf(page)
        if index < 0:
            return False
        self.tabs.setCurrentIndex(index)
        return True
    def create_tab(self):
        return DocumentTab()
    def tab_changed(self,page):
        pass
    def _selection_changed(self,*args):
        self.refresh_title()
        self.tab_changed(self.current_page())
    def refresh_title(self):
        for index,page in enumerate(self.pages()):
            name=page.path.name if page.path else i18n_text("Untitled")
            self.tabs.setTabText(index,("* " if page.modified else "") + name)
            self.tabs.setTabToolTip(index,str(page.path) if page.path else name)
        page=self.current_page()
        self.path=self.file_path=page.path if page else None
        self.modified=bool(page and page.modified)
        title=self.path.name if self.path else i18n_text(self.title_key)
        self.set_title(("* " if self.modified else "") + title)
    def mark(self,modified=True):
        page=self.current_page()
        if page is not None:
            page.modified=bool(modified)
        self.refresh_title()
    def new_tab(self):
        page=self.create_tab()
        self.tabs.addTab(page,i18n_text("Untitled"))
        self.tabs.setCurrentWidget(page)
        self._selection_changed()
        return page
    def error(self,error):
        message=error.strerror if isinstance(error,OSError) else str(error)
        dialogs_warning(self,i18n_text(self.title_key),message or i18n_text("Open"))
    def add_file_actions(self,new_name=None,search=False):
        entries=[]
        if new_name:
            entries.append((new_name,self.new_tab, "file"))
        entries.extend((
            ("Open",self.open_file, "open"),
            ("Save",self.save_file, "save"),
            ("Save as",self.save_file_as,None),
        ))
        if search and callable(getattr(self, "search",None)):
            entries.append(("Search",self.search,None))
        entries.extend((
            ("Close",self.close_file,None),
            ("Print",self.print_file,None),
            ("Exit",self.close_window,None),
        ))
        for label,callback,icon in entries:
            image=action_icon(icons_get(icon)) if icon else None
            self.add_action("File",label,callback,image)
    def add_zoom_actions(self,step,reset):
        for label,callback,keys in (
            ("Zoom ++",lambda:step(1),["Ctrl++", "Ctrl+="]),
            ("Zoom --",lambda:step(-1),["Ctrl+-"]),
            ("Zoom reset",reset,["Ctrl+0"]),
        ):
            action=self.add_action("View",label,callback)
            action.setShortcuts([QKeySequence(key) for key in keys])
    def open_file(self):
        DialogsFile(self,i18n_text("Open"), "open",self.filters,
                    self.last_folder).launch(lambda path:path and self.load_path(path))
    def load_path(self,path):
        path=Path(path).resolve()
        for page in self.pages():
            if page.path == path:
                self.select_page(page)
                return True
        previous=self.current_page()
        reuse=previous is not None and previous.path is None and not previous.modified
        page=previous if reuse else self.new_tab()
        self.select_page(page)
        try:
            self.load(path)
        except (OSError,ValueError) as error:
            if not reuse:
                self._remove_page(page,ensure_page=True)
                if previous is not None:
                    self.select_page(previous)
            self.error(error)
            return False
        page.path=path
        page.modified=False
        self.last_folder=path.parent
        self._selection_changed()
        return True
    def load(self,path):
        self.current_page().load(path)
    def store(self,path):
        self.current_page().store(path)
    def _save_dialog(self,page,after=None):
        folder=page.path.parent if page.path else self.last_folder
        DialogsFile(self,i18n_text("Save as"), "save",self.filters,
                    folder).launch(lambda path:path and self.save_page(page,path,after))
    def save_file(self):
        page=self.current_page()
        if page is not None:
            self.save_page(page,page.path)
    def save_file_as(self):
        page=self.current_page()
        if page is not None:
            self._save_dialog(page)
    def save_page(self,page,path=None,after=None):
        if self.tabs.indexOf(page) < 0:
            return False
        if path is None:
            self._save_dialog(page,after)
            return False
        path=Path(path).resolve()
        if any(other is not page and other.path == path for other in self.pages()):
            self.error(i18n_text("File is already open in another tab"))
            return False
        try:
            page.store(path)
        except (OSError,ValueError) as error:
            self.error(error)
            return False
        page.path=path
        page.modified=False
        self.last_folder=path.parent
        self.refresh_title()
        if after is not None:
            after()
        return True
    def confirm_page(self,page):
        buttons=QMessageBox.StandardButton
        return dialogs_question(
            self,i18n_text("Save changes?"),
            page.path.name if page.path else i18n_text("Untitled"),
            buttons.Save | buttons.Discard | buttons.Cancel,
            buttons.Cancel,
        )
    def _remove_page(self,page,ensure_page=True):
        index=self.tabs.indexOf(page)
        if index >= 0:
            self.tabs.removeTab(index)
            page.deleteLater()
        if ensure_page and not self.tabs.count():
            self.new_tab()
        self._selection_changed()
    def close_file(self):
        self.close_tab(self.tabs.currentIndex())
    def close_tab(self,index):
        page=self.tabs.widget(index)
        if page is None:
            return
        if page.modified:
            choice=self.confirm_page(page)
            if choice == QMessageBox.StandardButton.Save:
                self.save_page(page,page.path,lambda:self._remove_page(page))
                return
            if choice != QMessageBox.StandardButton.Discard:
                return
        self._remove_page(page)
    def can_close(self):
        for page in self.pages():
            if not page.modified:
                continue
            choice=self.confirm_page(page)
            if choice == QMessageBox.StandardButton.Save:
                self.save_page(page,page.path,lambda:QTimer.singleShot(0,self.close_window))
                return False
            if choice != QMessageBox.StandardButton.Discard:
                return False
        return True
    def print_file(self):
        pass
    def show_about(self):
        dialogs_information(self,i18n_text(self.title_key),
                                i18n_text("Polyvalent image viewer")
                                if self.title_key == "Image viewer" else i18n_text(self.title_key))
def document_tabs_launch(window_class,path=None):
    manager=windows_manager()
    if manager is None:
        return None
    for window in list(manager.windows):
        if isinstance(window,window_class):
            manager.activate(window)
            if path:
                window.load_path(path)
            return window
    window=manager.open(window_class())
    if path:
        window.load_path(path)
    return window
class TexteditorTabs(CoubicalsTabs):
    bar_type=TexteditorTabBar
    def __init__(self,parent=None):
        super().__init__(parent,new_label="New tab")
class TexteditorFallbackView(QPlainTextEdit):
    """Keep the editor usable if the optional gutter helper is absent."""
    def __init__(self):
        super().__init__()
        self.zoom=0
        self.setProperty("coubicalsFixedFont",True)
        self.apply_font()
    def apply_font(self):
        font=fonts_fixed()
        font.setPointSize(max(6,min(48,font.pointSize() + self.zoom)))
        self.setFont(font)
        self.document().setDefaultFont(font)
        self.setTabStopDistance(self.fontMetrics().horizontalAdvance(" ") * 4)
    def step_zoom(self,direction):
        self.zoom=max(6,min(48,fonts_fixed().pointSize() + self.zoom + direction)) - fonts_fixed().pointSize()
        self.apply_font()
    def reset_zoom(self):
        self.zoom=0
        self.apply_font()
    def raw_text(self):
        return self.document().toRawText().replace("\u2029", "\n")
    def wheelEvent(self,event):
        if event.modifiers() & Qt.KeyboardModifier.ControlModifier:
            if event.angleDelta().y():
                self.step_zoom(1 if event.angleDelta().y() > 0 else -1)
            event.accept()
            return
        super().wheelEvent(event)
class TexteditorTab(QWidget):
    def __init__(self,view_class,syntax_module):
        super().__init__()
        self.path=None
        self.encoding= "utf-8"
        self.newline= "\n"
        self.view=view_class()
        self.syntax_module=syntax_module
        self.highlighter=syntax_module.TexteditorSyntax(self.view.document())
        layout=QVBoxLayout(self)
        layout.setContentsMargins(0,0,0,0)
        layout.addWidget(self.view)
    def text(self):
        raw=getattr(self.view, "raw_text",None)
        return raw() if callable(raw) else self.view.toPlainText()
    def modified(self):
        return self.view.document().isModified()
    def update_language(self):
        text=self.text()
        language=(self.syntax_module.texteditor_syntax_language(self.path,text)
                    if len(text) <= 2**20 else None)
        self.highlighter.set_language(language)
    def set_content(self,path,text,encoding,newline):
        self.path=Path(path).resolve()
        self.encoding=encoding
        self.newline=newline
        self.highlighter.set_language(None)
        self.view.setPlainText(text)
        self.update_language()
        self.view.document().setModified(False)
    def save(self,path):
        self.path=texteditor_write(path,self.text(),self.encoding,self.newline)
        self.update_language()
        self.view.document().setModified(False)
