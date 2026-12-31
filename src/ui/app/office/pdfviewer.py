from dialogs import dialogs_question
import importlib.util
import sys
from pathlib import Path
from PyQt6.QtCore import Qt
from PyQt6.QtGui import QKeySequence
from PyQt6.QtWidgets import QMessageBox,QStyle
from ui.dialogpaths import dialogs_default_folder
from dialogs import DialogsFile,DialogsMessage
from files import files_register
from i18n import i18n_app
from iconstyle import action_icon,pdf_icon
from ui.tabs import CoubicalsTabs
from windows import WindowsFrame,windows_manager
i18n_text=i18n_app('office/pdfviewer')
def pdfviewer_helper(name):
    key= "coubicals_pdfviewer_" + name
    if key not in sys.modules:
        path=Path(__file__).parent / "pdfviewer" / (name + ".py")
        if not path.is_file():
            raise FileNotFoundError(f"src/ui/app/office/pdfviewer/{name}.py")
        spec=importlib.util.spec_from_file_location(key,path)
        module=importlib.util.module_from_spec(spec)
        sys.modules[key]=module
        try:
            spec.loader.exec_module(module)
        except Exception:
            sys.modules.pop(key,None)
            raise
    return sys.modules[key]
def pdfviewer_filters():
    return ["*.pdf", "*.PDF"]
class PdfViewerWindow(WindowsFrame):
    icon_name= "pdf"
    def __init__(self):
        super().__init__(i18n_text("PDF viewer"))
        self.setWindowIcon(pdf_icon())
        self.file_path=None
        self.last_folder=dialogs_default_folder()
        self.tabs=CoubicalsTabs(new_label="Open")
        self.tabs.newRequested.connect(self.open_file)
        self.tabs.setAcceptDrops(True)
        self.setAcceptDrops(True)
        self.set_work(self.tabs)
        self.tabs.currentChanged.connect(self.refresh)
        self.tabs.tabCloseRequested.connect(self.close_tab)
        self.closed.connect(self.close_documents)
        self.page_actions=[]
        self.build_actions()
        self.resize(820,620)
        self.refresh()
    def pdf_action(self,menu,name,callback,icon=None,document=True):
        image=None
        if icon:
            image=action_icon(self.style().standardIcon(getattr(QStyle.StandardPixmap,icon)))
        action=self.add_action(menu,name,callback,image)
        if document:
            self.page_actions.append(action)
        return action
    def build_actions(self):
        self.pdf_action("File", "Open",self.open_file, "SP_DialogOpenButton",False)
        self.pdf_action("File", "Save as",self.save_as, "SP_DialogSaveButton")
        self.pdf_action("File", "Close",self.close_current,None)
        self.pdf_action("Edit", "Rotate left",lambda:self.rotate(-1))
        self.pdf_action("Edit", "Rotate right",lambda:self.rotate(1))
        self.pdf_action("Edit", "Delete pages",self.delete_pages, "SP_TrashIcon")
        self.pdf_action("Edit", "Add blank page",self.add_blank)
        self.pdf_action("Edit", "Insert PDF",self.insert_pdf)
        self.pdf_action("Edit", "Extract pages",self.extract_pages)
        self.pdf_action("View", "Previous page",lambda:self.step_page(-1), "SP_ArrowLeft")
        self.pdf_action("View", "Next page",lambda:self.step_page(1), "SP_ArrowRight")
        self.pdf_action("View", "Zoom ++",lambda:self.zoom_step(1))
        self.pdf_action("View", "Zoom --",lambda:self.zoom_step(-1))
        self.pdf_action("View", "Zoom reset",lambda:self.tab().set_zoom(1.0) if self.tab() else None)
        self.pdf_action("View", "Fit width",lambda:self.tab().fit_width() if self.tab() else None)
        self.pdf_action("View", "Fullscreen",self.toggle_maximize,None,False)
        for label,direction,key in (
            ("Next tab",1, "Ctrl+Tab"),
            ("Previous tab",-1, "Ctrl+Shift+Tab"),
        ):
            action=self.pdf_action("View",label,
                                     lambda step=direction:self.tabs.step(step),
                                     document=False)
            action.setShortcuts([QKeySequence(key)])
            action.setShortcutContext(Qt.ShortcutContext.WidgetWithChildrenShortcut)
    def tab(self):
        return self.tabs.currentWidget()
    def refresh(self,*args):
        tab=self.tab()
        for action in getattr(self, "page_actions",()):
            action.setEnabled(tab is not None)
        for index in range(self.tabs.count()):
            item=self.tabs.widget(index)
            marker= "* " if item.model.dirty else ""
            self.tabs.setTabText(index,marker + item.model.path.name)
            self.tabs.setTabToolTip(index,str(item.model.path))
        if tab is None:
            self.file_path=None
            self.set_title(i18n_text("PDF viewer"))
            self.status_bar.clearMessage()
            return
        self.file_path=tab.model.path
        marker= "* " if tab.model.dirty else ""
        self.set_title(f"{marker}{tab.model.path.name} — {i18n_text('PDF viewer')}")
        self.status_bar.showMessage(
            f"{i18n_text('Page')} {tab.page_index + 1}/{tab.model.count}  |  {tab.zoom:.0%}"
        )
    def error(self,message):
        root=Path(__file__).resolve().parents[4]
        text=i18n_text(str(message))
        for prefix in (str(root) + "/",str(root) + "\\",root.as_posix() + "/"):
            text=text.replace(prefix, "")
        DialogsMessage(self,i18n_text("PDF viewer"),text).launch()
    def open_file(self):
        DialogsFile(self,i18n_text("Open"), "open",pdfviewer_filters(),
                    self.last_folder).launch(lambda path:path and self.open_path(path))
    def open_path(self,path):
        model=None
        try:
            path=Path(path).resolve()
            for index in range(self.tabs.count()):
                if self.tabs.widget(index).model.path == path:
                    self.tabs.setCurrentIndex(index)
                    return True
            document=pdfviewer_helper("document")
            try:
                model=document.PdfDocument(path)
            except document.PdfBackendError as error:
                self.error(i18n_text(str(error)) + "\n" + error.detail + "\n> s\n> b")
                return False
            tab=pdfviewer_helper("view").PdfTab(model)
            tab.changed.connect(self.refresh)
            tab.error.connect(self.error)
            self.tabs.addTab(tab,pdf_icon(),path.name)
            self.tabs.setCurrentWidget(tab)
            self.last_folder=path.parent
            self.refresh()
            return True
        except ModuleNotFoundError as error:
            if model is not None:
                model.close()
            self.error(i18n_text("PDF viewer component missing") + ": " + str(error))
        except Exception as error:
            if model is not None:
                model.close()
            self.error(error)
        return False
    def open_dropped(self,paths):
        for path in paths:
            if Path(path).suffix.casefold() == ".pdf" and Path(path).is_file():
                self.open_path(path)
            else:
                self.error(i18n_text("Unsupported PDF file") + ": " + Path(path).name)
    def dragEnterEvent(self,event):
        if event.mimeData().hasUrls() and event.possibleActions() & Qt.DropAction.CopyAction:
            event.setDropAction(Qt.DropAction.CopyAction)
            event.accept()
        else:
            event.ignore()
    dragMoveEvent=dragEnterEvent
    def dropEvent(self,event):
        if not event.mimeData().hasUrls() or not event.possibleActions() & Qt.DropAction.CopyAction:
            event.ignore()
            return
        urls=event.mimeData().urls()
        event.setDropAction(Qt.DropAction.CopyAction)
        event.accept()
        if any(not url.isLocalFile() for url in urls):
            self.error("Drop local files only")
        self.open_dropped([Path(url.toLocalFile()) for url in urls if url.isLocalFile()])
    def step_page(self,delta):
        if self.tab():
            self.tab().step_page(delta)
    def zoom_step(self,delta):
        if self.tab():
            self.tab().zoom_step(delta)
    def rotate(self,direction):
        tab=self.tab()
        if tab:
            try:
                tab.model.rotate(tab.page_index,direction)
                tab.render()
            except Exception as error:
                self.error(error)
    def delete_pages(self):
        tab=self.tab()
        if not tab:
            return
        selected=tab.selected_pages()
        if len(selected) >= tab.model.count:
            self.error("Keep at least one PDF page")
            return
        if dialogs_question(self,i18n_text("PDF viewer"),
                               i18n_text("Delete selected pages?")) != QMessageBox.StandardButton.Yes:
            return
        try:
            tab.model.delete(selected)
            tab.reload_pages(min(selected))
        except Exception as error:
            self.error(error)
    def add_blank(self):
        tab=self.tab()
        if tab:
            try:
                tab.reload_pages(tab.model.blank(tab.page_index))
            except Exception as error:
                self.error(error)
    def insert_pdf(self):
        tab=self.tab()
        if tab:
            DialogsFile(self,i18n_text("Insert PDF"), "open",pdfviewer_filters(),
                        self.last_folder).launch(lambda path:self.insert_from(tab,path) if path else None)
    def insert_from(self,tab,path):
        if self.tabs.indexOf(tab) < 0:
            return
        try:
            tab.reload_pages(tab.model.insert(path,tab.page_index))
            self.last_folder=Path(path).parent
        except Exception as error:
            self.error(error)
    def save_as(self,tab=None,after=None):
        tab=tab or self.tab()
        if tab:
            DialogsFile(self,i18n_text("Save as"), "save",pdfviewer_filters(),
                        tab.model.path.parent).launch(
                lambda path:self.save_to(tab,path,after) if path else None
            )
    def save_to(self,tab,path,after=None):
        if self.tabs.indexOf(tab) < 0:
            return
        path=Path(path)
        if path.suffix.casefold() != ".pdf":
            path=path.with_suffix(".pdf")
            if path.exists() and dialogs_question(
                self,i18n_text("Save as"),i18n_text("Replace existing PDF?")
            ) != QMessageBox.StandardButton.Yes:
                return
        for index in range(self.tabs.count()):
            other=self.tabs.widget(index)
            if other is not tab and other.model.path == path.resolve():
                self.error("PDF is already open in another tab")
                return
        try:
            tab.model.save_as(path)
            self.last_folder=path.parent
            self.refresh()
            if after is not None:
                after()
        except Exception as error:
            self.error(error)
    def extract_pages(self):
        tab=self.tab()
        if tab:
            selected=tab.selected_pages()
            DialogsFile(self,i18n_text("Extract pages"), "folder",
                        folder=self.last_folder).launch(
                lambda path:self.extract_to(tab,selected,path) if path else None
            )
    def extract_to(self,tab,selected,folder):
        if self.tabs.indexOf(tab) < 0:
            return
        try:
            outputs=tab.model.extract(selected,folder)
            self.last_folder=Path(folder)
            self.status_bar.showMessage(f"{i18n_text('Extraction complete')}: {len(outputs)}")
        except Exception as error:
            self.error(error)
    def ask_save(self,tab):
        buttons=QMessageBox.StandardButton
        return dialogs_question(self,i18n_text("Save changes?"),
                                   tab.model.path.name,buttons.Save | buttons.Discard | buttons.Cancel,
                                   buttons.Cancel)
    def remove_tab(self,tab):
        index=self.tabs.indexOf(tab)
        if index >= 0:
            self.tabs.removeTab(index)
            tab.model.close()
            tab.deleteLater()
            self.refresh()
    def close_current(self):
        if self.tab():
            self.close_tab(self.tabs.currentIndex())
    def close_tab(self,index):
        tab=self.tabs.widget(index)
        if tab is None:
            return
        if tab.model.dirty:
            choice=self.ask_save(tab)
            if choice == QMessageBox.StandardButton.Save:
                self.save_as(tab,lambda:self.remove_tab(tab))
                return
            if choice != QMessageBox.StandardButton.Discard:
                return
        self.remove_tab(tab)
    def can_close(self):
        for index in range(self.tabs.count()):
            tab=self.tabs.widget(index)
            if not tab.model.dirty:
                continue
            choice=self.ask_save(tab)
            if choice == QMessageBox.StandardButton.Save:
                self.tabs.setCurrentWidget(tab)
                self.save_as(tab,self.close_window)
                return False
            if choice != QMessageBox.StandardButton.Discard:
                return False
        return True
    def close_documents(self):
        for index in range(self.tabs.count()):
            self.tabs.widget(index).model.close()
    def show_about(self):
        DialogsMessage(self,i18n_text("PDF viewer"),
                       i18n_text("Polyvalent PDF viewer and page editor")).launch()
def pdfviewer_launch(path=None):
    manager=windows_manager()
    if manager is None:
        return None
    for window in list(manager.windows):
        if isinstance(window,PdfViewerWindow):
            manager.activate(window)
            if path:
                window.open_path(path)
            return window
    window=manager.open(PdfViewerWindow())
    if path:
        window.open_path(path)
    return window
files_register("pdf",pdfviewer_launch)
