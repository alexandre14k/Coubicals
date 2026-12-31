from dialogs import dialogs_information,dialogs_question,dialogs_warning
import importlib.util
import sys
from pathlib import Path
from PyQt6.QtCore import QEvent,QTimer,Qt
from PyQt6.QtGui import QKeySequence,QShortcut,QTextCursor
from PyQt6.QtWidgets import QLabel,QMessageBox,QVBoxLayout,QWidget
from ui.dialogpaths import dialogs_default_folder
from dialogs import DialogsFile,DialogsInput
from files import files_register
from i18n import i18n_app
from iconstyle import action_icon
from icons import icons_get
from windows import WindowsFrame,windows_manager
i18n_text=i18n_app('utility/texteditor')
def texteditor_helper(name):
    key= "coubicals_texteditor_" + name
    if key not in sys.modules:
        path=Path(__file__).parent / "texteditor" / (name + ".py")
        spec=importlib.util.spec_from_file_location(key,path)
        module=importlib.util.module_from_spec(spec)
        sys.modules[key]=module
        try:
            spec.loader.exec_module(module)
        except Exception:
            sys.modules.pop(key,None)
            raise
    return sys.modules[key]
class TexteditorWindow(WindowsFrame):
    icon_name= "file"
    def __init__(self):
        super().__init__(i18n_text("Text editor"))
        self.file_path=None
        self.last_folder=dialogs_default_folder()
        self.term= ""
        self.overlay=None
        self.tab_module=texteditor_helper("tabs")
        self.syntax=texteditor_helper("syntax")
        self.printing=texteditor_helper("printing")
        try:
            self.view_class=texteditor_helper("codeview").TexteditorCodeview
        except (FileNotFoundError,ImportError,AttributeError):
            self.view_class=self.tab_module.TexteditorFallbackView
        self.tabs=self.tab_module.TexteditorTabs()
        self.tabs.setAcceptDrops(True)
        self.setAcceptDrops(True)
        self.tabs.currentChanged.connect(self.refresh)
        self.tabs.tabCloseRequested.connect(self.close_tab)
        self.tabs.newRequested.connect(self.new_tab)
        self.set_work(self.tabs)
        self.status_label=QLabel()
        self.status_bar.addPermanentWidget(self.status_label)
        self.build_actions()
        self.new_tab()
        self.resize(820,610)
    @property
    def view(self):
        tab=self.tab()
        return tab.view if tab else None
    def tab(self):
        return self.tabs.currentWidget()
    def editor_action(self,menu,name,callback,icon=None,keys=None):
        image=action_icon(icons_get(icon)) if icon else None
        action=self.add_action(menu,name,callback,image)
        if keys is not None:
            action.setShortcuts([QKeySequence(key) for key in keys])
        return action
    def build_actions(self):
        self.editor_action("File", "New tab",self.new_tab, "file",["Ctrl+N", "Ctrl+T"])
        self.editor_action("File", "Open",self.open_file, "open",["Ctrl+O"])
        self.editor_action("File", "Save",self.save, "save",["Ctrl+S"])
        self.editor_action("File", "Save as",self.save_as,keys=["Ctrl+Shift+S"])
        self.editor_action("File", "Search",self.search,keys=["Ctrl+F"])
        self.editor_action("File", "Close",self.close_current,keys=["Ctrl+W"])
        self.editor_action("File", "Print preview",self.print_document)
        self.editor_action("File", "Print",self.print_document,keys=["Ctrl+P"])
        self.editor_action("File", "Exit",self.close_window)
        for label,method,keys in (
            ("Copy", "copy",["Ctrl+C"]),("Cut", "cut",["Ctrl+X"]),
            ("Paste", "paste",["Ctrl+V"]),("Undo", "undo",["Ctrl+Z"]),
            ("Redo", "redo",["Ctrl+Y", "Ctrl+Shift+Z"]),
            ("Select all", "selectAll",["Ctrl+A"]),
        ):
            self.editor_action("Edit",label,lambda method=method:self.call_view(method),keys=keys)
        self.editor_action("View", "Zoom ++",lambda:self.zoom_step(1),keys=["Ctrl++", "Ctrl+="])
        self.editor_action("View", "Zoom --",lambda:self.zoom_step(-1),keys=["Ctrl+-"])
        self.editor_action("View", "Zoom reset",self.zoom_reset,keys=["Ctrl+0"])
        self.full_action=self.editor_action("View", "Fullscreen",self.toggle_fullscreen,keys=["F11"])
        for label,direction,key in (
            ("Next tab",1, "Ctrl+Tab"),
            ("Previous tab",-1, "Ctrl+Shift+Tab"),
        ):
            action=self.editor_action("View",label,lambda step=direction:self.cycle_tab(step),keys=[key])
            action.setShortcutContext(Qt.ShortcutContext.WidgetWithChildrenShortcut)
    def call_view(self,method):
        if self.view is not None:
            getattr(self.view,method)()
    def new_tab(self):
        tab=self.tab_module.TexteditorTab(self.view_class,self.syntax)
        tab.view.document().modificationChanged.connect(self.refresh)
        tab.view.cursorPositionChanged.connect(self.refresh)
        tab.view.selectionChanged.connect(self.refresh)
        self.tabs.addTab(tab,i18n_text("Untitled"))
        self.tabs.setCurrentWidget(tab)
        tab.view.setFocus()
        self.refresh()
        return tab
    def cycle_tab(self,delta):
        self.tabs.step(delta)
    def tab_name(self,tab):
        return tab.path.name if tab.path else (
            getattr(tab, "coubicals_text_title",None) or i18n_text("Untitled"))
    def open_text(self,title,text):
        tab=self.tab()
        if not (tab and tab.path is None and not tab.modified() and not tab.text()
                and not getattr(tab, "coubicals_text_title",None)):
            tab=self.new_tab()
        tab.coubicals_text_title=str(title).strip() or i18n_text("Notification")
        tab.view.setPlainText(str(text))
        tab.view.document().setModified(True)
        tab.view.moveCursor(QTextCursor.MoveOperation.Start)
        tab.view.setFocus()
        self.refresh()
        return tab
    def refresh(self,*args):
        for index in range(self.tabs.count()):
            tab=self.tabs.widget(index)
            name=self.tab_name(tab)
            self.tabs.setTabText(index,("* " if tab.modified() else "") + name)
            self.tabs.setTabToolTip(index,str(tab.path) if tab.path else name)
        tab=self.tab()
        self.file_path=tab.path if tab else None
        title=self.tab_name(tab) if tab else i18n_text("Untitled")
        self.set_title(f"{'* ' if tab and tab.modified() else ''}{title} — {i18n_text('Text editor')}")
        if tab:
            cursor=tab.view.textCursor()
            self.status_label.setText(
                f"{i18n_text('Chars')} {len(cursor.selectedText())}   "
                f"{i18n_text('Line')} {cursor.blockNumber() + 1}   "
                f"{i18n_text('Col')} {cursor.positionInBlock() + 1}")
        else:
            self.status_label.clear()
    def open_file(self):
        DialogsFile(self,i18n_text("Open"), "open",None,self.last_folder).launch(
            lambda path:path and self.open_path(path))
    def error(self,error):
        message=error.strerror if isinstance(error,OSError) else str(error)
        dialogs_warning(self,i18n_text("Text editor"),i18n_text(message or "Not a text file"))
    def open_path(self,path):
        path=Path(path).resolve()
        for index in range(self.tabs.count()):
            if self.tabs.widget(index).path == path:
                self.tabs.setCurrentIndex(index)
                return True
        try:
            text,encoding,newline=self.tab_module.texteditor_read(path)
        except (OSError,ValueError) as error:
            self.error(error)
            return False
        tab=self.tab()
        if not (tab and tab.path is None and not tab.modified() and not tab.text()
                and not getattr(tab, "coubicals_text_title",None)):
            tab=self.new_tab()
        tab.set_content(path,text,encoding,newline)
        self.last_folder=path.parent
        self.refresh()
        return True
    def open_dropped(self,paths):
        for path in paths:
            self.open_path(path)
    def save(self):
        if self.tab():
            self.save_tab(self.tab())
    def save_as(self):
        if self.tab():
            self.save_tab(self.tab(),save_as=True)
    def save_tab(self,tab,save_as=False,after=None):
        if tab.path is None or save_as:
            DialogsFile(self,i18n_text("Save as"), "save",None,self.last_folder).launch(
                lambda path:path and self.save_to(tab,path,after))
        else:
            self.save_to(tab,tab.path,after)
    def save_to(self,tab,path,after=None):
        if self.tabs.indexOf(tab) < 0:
            return
        path=Path(path).resolve()
        for index in range(self.tabs.count()):
            other=self.tabs.widget(index)
            if other is not tab and other.path == path:
                self.error("File is already open in another tab")
                return
        try:
            tab.save(path)
        except (OSError,UnicodeError) as error:
            self.error(error)
            return
        self.last_folder=path.parent
        self.refresh()
        if after is not None:
            after()
    def confirm_tab(self,tab):
        buttons=QMessageBox.StandardButton
        return dialogs_question(self,i18n_text("Save changes?"),
                                    self.tab_name(tab),
                                    buttons.Save | buttons.Discard | buttons.Cancel,
                                    buttons.Cancel)
    def remove_tab(self,tab):
        index=self.tabs.indexOf(tab)
        if index >= 0:
            self.tabs.removeTab(index)
            tab.deleteLater()
        if not self.tabs.count():
            self.new_tab()
        self.refresh()
    def close_current(self):
        self.close_tab(self.tabs.currentIndex())
    def close_tab(self,index):
        tab=self.tabs.widget(index)
        if tab is None:
            return
        if tab.modified():
            choice=self.confirm_tab(tab)
            if choice == QMessageBox.StandardButton.Save:
                self.save_tab(tab,after=lambda:self.remove_tab(tab))
                return
            if choice != QMessageBox.StandardButton.Discard:
                return
        self.remove_tab(tab)
    def can_close(self):
        for index in range(self.tabs.count()):
            tab=self.tabs.widget(index)
            if tab.modified():
                choice=self.confirm_tab(tab)
                if choice == QMessageBox.StandardButton.Save:
                    self.save_tab(tab,after=lambda:QTimer.singleShot(0,self.close_window))
                    return False
                if choice != QMessageBox.StandardButton.Discard:
                    return False
        self.leave_fullscreen(focus=False)
        return True
    def search(self):
        if self.view is None:
            return
        selected=self.view.textCursor().selectedText()
        DialogsInput(self,i18n_text("Search"),initial=selected or self.term).launch(self.find_term)
    def find_term(self,term):
        if not term or self.view is None:
            return
        self.term=term
        if self.view.find(term):
            return
        previous=self.view.textCursor()
        self.view.moveCursor(QTextCursor.MoveOperation.Start)
        if not self.view.find(term):
            self.view.setTextCursor(previous)
    def zoom_step(self,delta):
        if self.view is not None:
            self.view.step_zoom(delta)
    def zoom_reset(self):
        if self.view is not None:
            self.view.reset_zoom()
    def print_document(self):
        self.printing.printing_preview(self)
    def toggle_fullscreen(self):
        if self.overlay is not None:
            self.leave_fullscreen()
            return
        host=self.window()
        root=host.centralWidget() if hasattr(host, "centralWidget") else host
        self.overlay=QWidget(root)
        self.overlay.setGeometry(root.rect())
        layout=QVBoxLayout(self.overlay)
        layout.setContentsMargins(0,0,0,0)
        self.work_layout.removeWidget(self.tabs)
        layout.addWidget(self.tabs)
        self.tabs._coubicals_drop_owner=self
        self.full_action.setShortcut(QKeySequence())
        self.overlay_keys=[]
        for key in ("F11", "Escape"):
            shortcut=QShortcut(QKeySequence(key),self.overlay)
            shortcut.setContext(Qt.ShortcutContext.WidgetWithChildrenShortcut)
            shortcut.activated.connect(self.leave_fullscreen)
            self.overlay_keys.append(shortcut)
        root.installEventFilter(self)
        self.overlay.show()
        self.overlay.raise_()
        self.tabs.show()
        if self.view:
            self.view.setFocus()
    def leave_fullscreen(self,focus=True):
        if self.overlay is None:
            return
        overlay,self.overlay=self.overlay,None
        overlay.parentWidget().removeEventFilter(self)
        for shortcut in self.overlay_keys:
            shortcut.setEnabled(False)
        self.overlay_keys=[]
        overlay.layout().removeWidget(self.tabs)
        self.work_layout.addWidget(self.tabs)
        self.tabs.show()
        overlay.hide()
        overlay.deleteLater()
        self.full_action.setShortcut(QKeySequence("F11"))
        if focus and self.view:
            self.view.setFocus()
    def set_active(self,active):
        super().set_active(active)
        if not active and getattr(self, "overlay",None) is not None:
            self.leave_fullscreen(focus=False)
    def eventFilter(self,watched,event):
        if (getattr(self, "overlay",None) is not None and
                watched is self.overlay.parentWidget() and event.type() == QEvent.Type.Resize):
            self.overlay.setGeometry(watched.rect())
            self.overlay.raise_()
        return super().eventFilter(watched,event)
    def show_about(self):
        dialogs_information(self,i18n_text("Text editor"),i18n_text("Polyvalent text editor"))
def texteditor_launch(path=None):
    manager=windows_manager()
    if manager is None:
        return None
    for window in list(manager.windows):
        if isinstance(window,TexteditorWindow):
            manager.activate(window)
            if path:
                window.open_path(path)
            return window
    window=manager.open(TexteditorWindow())
    if path:
        window.open_path(path)
    return window
files_register("text",texteditor_launch)
