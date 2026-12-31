from dialogs import dialogs_information,dialogs_text
import sys
import importlib.util
from pathlib import Path
from PyQt6.QtCore import Qt
from PyQt6.QtGui import QKeySequence
from PyQt6.QtWidgets import QInputDialog,QMessageBox
from i18n import i18n_app
from ui.tabs import CoubicalsTabs
from windows import WindowsFrame,windows_manager
i18n_text=i18n_app('utility/terminal')
def terminal_helper(name):
    key = f"terminal_{name}"
    if key not in sys.modules:
        path = Path(__file__).parent / "terminal" / f"{name}.py"
        spec=importlib.util.spec_from_file_location(key,path)
        module=importlib.util.module_from_spec(spec)
        sys.modules[key]=module
        try:
            spec.loader.exec_module(module)
        except Exception:
            sys.modules.pop(key,None)
            raise
    return sys.modules[key]
def terminal_folder(path=None):
    if path:
        path=Path(path).expanduser()
        if path.is_file():
            path=path.parent
        if path.is_dir():
            return path.resolve()
    return Path.home()
class TerminalWindow(WindowsFrame):
    icon_name= "computer"
    def __init__(self,path=None):
        super().__init__(i18n_text("Terminal"))
        self.folder=terminal_folder(path)
        self.sequence=0
        self.tabs=CoubicalsTabs(new_label="New tab")
        self.tabs.newRequested.connect(lambda:self.new_tab())
        self.tabs.tabCloseRequested.connect(self.close_tab)
        self.tabs.currentChanged.connect(self.focus_tab)
        self.tabs.tabBarDoubleClicked.connect(self.rename_tab)
        self.set_work(self.tabs)
        self.build_actions()
        self.closed.connect(self.shutdown)
        self.shutting_down=False
        self.new_tab(self.folder)
    def action(self,menu,name,callback,keys=None):
        action=self.add_action(menu,name,callback)
        if keys is not None:
            action.setShortcut(QKeySequence(keys))
        return action
    def build_actions(self):
        self.action("File", "New tab",self.new_tab, "Ctrl+Shift+T")
        self.action("File", "New window",self.new_window,
                    "Ctrl+Shift+N")
        self.action("File", "Close",self.close_current, "Ctrl+Shift+W")
        self.action("File", "Close pane",self.close_pane, "Ctrl+Shift+X")
        self.action("File", "Exit",self.close_window, "")
        self.action("Edit", "Set tab title",self.rename_tab)
        self.action("Edit", "Copy",self.copy, "Ctrl+Shift+C")
        self.action("Edit", "Paste",self.paste, "Ctrl+Shift+V")
        self.action("Edit", "Select all",self.select_all,
                    "Ctrl+Shift+A")
        self.action("View", "Split horizontally (top/bottom)",
                    lambda:self.split(Qt.Orientation.Vertical), "Ctrl+Shift+O")
        self.action("View", "Split vertically (left/right)",
                    lambda:self.split(Qt.Orientation.Horizontal), "Ctrl+Shift+E")
        self.action("View", "Zoom ++",lambda:self.zoom(1))
        self.action("View", "Zoom --",lambda:self.zoom(-1))
        self.action("View", "Zoom reset",self.reset_zoom)
        for label,direction,key in (
            ("Next tab",1, "Ctrl+Tab"),
            ("Previous tab",-1, "Ctrl+Shift+Tab"),
        ):
            action=self.action("View",label,lambda step=direction:self.tabs.step(step),key)
            action.setShortcutContext(Qt.ShortcutContext.WidgetWithChildrenShortcut)
    def current_tab(self):
        return self.tabs.currentWidget()
    def current(self):
        tab=self.current_tab()
        return tab.current() if tab is not None else None
    def create_view(self,folder):
        backend=terminal_helper("backend").TerminalBackend(folder)
        view=terminal_helper("view").TerminalView(backend)
        backend.setParent(view)
        view.folder=folder
        backend.finished.connect(
            lambda:self.shell_finished(view)
        )
        return view
    def shell_finished(self,view):
        if not self.shutting_down and self.current() is view:
            self.status_bar.showMessage(i18n_text("Shell exited"))
    def new_tab(self,path=None):
        if self.shutting_down:
            return None
        self.sequence += 1
        folder=terminal_folder(path or self.folder)
        tab=terminal_helper("splits").TerminalTab(self.create_view,folder)
        tab.coubicals_default_title_number=self.sequence
        label = f"{i18n_text('Terminal')} {self.sequence}"
        index=self.tabs.addTab(tab,label)
        self.tabs.setCurrentIndex(index)
        self.focus_tab(index)
        return tab.current()
    def new_window(self):
        return terminal_launch(self.folder)
    def focus_tab(self,index):
        if index < 0:
            return
        self.set_title(self.tabs.tabText(index))
        self.tabs.widget(index).focus_current()
    def split(self,orientation):
        tab=self.current_tab()
        if tab is not None:
            return tab.split(orientation)
    def close_pane(self):
        tab=self.current_tab()
        if tab is not None and not tab.close_current():
            self.close_current()
    def rename_tab(self,index=None):
        if index is None or index < 0:
            index=self.tabs.currentIndex()
        if index < 0:
            return
        view=self.tabs.widget(index)
        text,accepted=dialogs_text(
            self,
            i18n_text("Set tab title"),
            i18n_text("Set tab title"),
            text=self.tabs.tabText(index),
        )
        index=self.tabs.indexOf(view)
        if accepted and text.strip() and index >= 0:
            view.coubicals_default_title_number=None
            self.tabs.setTabText(index,text.strip())
            if index == self.tabs.currentIndex():
                self.focus_tab(index)
    def close_current(self):
        self.close_tab(self.tabs.currentIndex())
    def close_tab(self,index):
        if index < 0:
            return
        if self.tabs.count() == 1:
            self.close_window()
            return
        tab=self.tabs.widget(index)
        tab.shutdown()
        self.tabs.removeTab(index)
        tab.deleteLater()
    def shutdown(self):
        if self.shutting_down:
            return
        self.shutting_down=True
        for index in range(self.tabs.count()):
            self.tabs.widget(index).shutdown()
    def copy(self):
        if self.current() is not None:
            self.current().copy()
    def paste(self):
        if self.current() is not None:
            self.current().paste_terminal()
    def select_all(self):
        if self.current() is not None:
            self.current().selectAll()
    def zoom(self,step):
        if self.current() is not None:
            self.current().step_zoom(step)
    def reset_zoom(self):
        if self.current() is not None:
            self.current().reset_zoom()
    def show_about(self):
        dialogs_information(
            self,i18n_text("Terminal"),
            i18n_text("Tabbed terminal with independently resizable split panes"),
        )
def terminal_launch(path=None):
    return windows_manager().open(TerminalWindow(path))
