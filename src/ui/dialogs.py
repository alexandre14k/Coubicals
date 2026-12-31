from pathlib import Path
from PyQt6 import sip
from PyQt6.QtCore import QDir,QEvent,QEventLoop,QSize,QTimer,Qt
from PyQt6.QtGui import QColor,QFileSystemModel
from PyQt6.QtPrintSupport import QPrinter,QPrinterInfo
from PyQt6.QtWidgets import (
    QApplication,QColorDialog,QComboBox,QDialog,QDialogButtonBox,
    QInputDialog,QLabel,QLineEdit,QMessageBox,QPushButton,QScrollArea,
    QTreeView,QVBoxLayout,QWidget,
)
from about import about_info
from i18n import i18n_text
def dialogs_root(owner):
    if owner is None:
        from core import core_instance
        controller=core_instance()
        owner=controller.window if controller is not None else QApplication.activeWindow()
    if owner is None:
        raise RuntimeError("Coubicals dialog has no host")
    host=owner
    while host.parentWidget() is not None:
        host=host.parentWidget()
    central=getattr(host, "centralWidget",lambda:None)()
    return central if central is not None else host
class DialogsOverlay(QWidget):
    def __init__(self,owner):
        root=dialogs_root(owner)
        super().__init__(root)
        self.panel=None
        self._presented=False
        self._focus_pending=False
        self.hide()
        self.owner=owner
        self.title=QLabel(self)
        self.title.setTextFormat(Qt.TextFormat.PlainText)
        self.title.setStyleSheet("font-weight: bold; padding: 4px; background: palette(window);")
        self.title.hide()
        self.setObjectName("dialogsOverlay")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground)
        self.setStyleSheet(
            "#dialogsOverlay { background: rgba(0, 0, 0, 80); }"
            "#dialogsPanel { background: palette(window);"
            " border: 1px solid palette(shadow); }"
        )
        self.scroll=QScrollArea(self)
        self.scroll.setWidgetResizable(True)
        self.scroll.setFrameShape(QScrollArea.Shape.NoFrame)
        self.scroll.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        QApplication.instance().installEventFilter(self)
        if owner is not None and owner is not root:
            owner.destroyed.connect(self.owner_closed)
    def owner_closed(self,*_):
        self.hide()
        self.deleteLater()
    def attach(self,panel,title="",preferred=None):
        self.panel=panel
        self.preferred=preferred or QSize()
        if isinstance(panel,QMessageBox) and hasattr(QMessageBox, "Option"):
            panel.setOption(QMessageBox.Option.DontUseNativeDialog,True)
        panel.setWindowFlags(Qt.WindowType.Widget)
        panel.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        panel.setWindowModality(Qt.WindowModality.NonModal)
        panel.setAttribute(Qt.WidgetAttribute.WA_StyledBackground)
        panel.setObjectName("dialogsPanel")
        self.scroll.setWidget(panel)
        self.title.setText(title)
        self.title.setToolTip(title)
        self.title.setVisible(bool(title))
    def arrange(self):
        self.setGeometry(self.parentWidget().rect())
        if self.panel is None or sip.isdeleted(self.panel):
            return
        if self.scroll.widget() is not self.panel:
            self.attach(self.panel)
        layout=self.panel.layout()
        if layout is not None:
            layout.activate()
        desired=self.panel.sizeHint().expandedTo(self.panel.minimumSizeHint())
        desired=desired.expandedTo(self.panel.minimumSize()).expandedTo(self.preferred)
        header=self.title.sizeHint().height() if not self.title.isHidden() else 0
        width=min(max(1,desired.width()+6),max(1,self.width()-12))
        if layout is not None and layout.hasHeightForWidth():
            desired.setHeight(max(desired.height(),layout.totalHeightForWidth(max(1,width-4))))
        height=min(max(1,desired.height()+6+header),max(1,self.height()-12))
        limit=getattr(self.panel, '_coubicals_dialog_limit',None)
        if limit:
            width,height=min(width,limit[0]),min(height,limit[1])
        if desired.height()+header+2>height:
            extra=self.scroll.verticalScrollBar().sizeHint().width()
            width=min(width+extra,max(1,self.width()-12),limit[0] if limit else self.width())
        if desired.width()+2>width:
            extra=self.scroll.horizontalScrollBar().sizeHint().height()
            height=min(height+extra,max(1,self.height()-12),limit[1] if limit else self.height())
        x=max(0,(self.width()-width)//2)
        y=max(0,(self.height()-height)//2)
        header=min(header,max(0,height-1))
        self.title.setGeometry(x,y,width,header)
        self.scroll.setGeometry(x,y+header,width,max(1,height-header))
    def present(self):
        if self.panel is None or sip.isdeleted(self.panel):
            return
        self.previous_focus=QApplication.focusWidget()
        self.arrange()
        self._presented=True
        self.show()
        self.raise_()
        self.panel.show()
        for child in self.parentWidget().children():
            if (isinstance(child,DialogsOverlay) and child is not self
                    and getattr(child,"system_pause_priority",False) and child.ready()):
                child.raise_()
                break
    def hide(self):
        self._presented=False
        super().hide()
    def ready(self):
        return (not sip.isdeleted(self) and self._presented and self.isVisible()
                and self.panel is not None and not sip.isdeleted(self.panel)
                and self.panel.isVisible() and self.parentWidget() is not None)
    def is_top(self):
        if not self.ready():
            return False
        overlays=[child for child in self.parentWidget().children()
                    if isinstance(child,DialogsOverlay) and child.ready()]
        priority=[child for child in overlays if getattr(child,"system_pause_priority",False)]
        return bool(overlays) and (priority or overlays)[-1] is self
    def contains(self,obj):
        while obj is not None and not sip.isdeleted(obj):
            if obj is self:
                return True
            obj=obj.parent()
        return False
    def reclaim_focus(self):
        if sip.isdeleted(self):
            return
        self._focus_pending=False
        if self.is_top() and not self.contains(QApplication.focusWidget()):
            panel=self.panel
            if panel is not None and not sip.isdeleted(panel):
                panel.setFocus()
    def restore_focus(self):
        previous=getattr(self, "previous_focus",None)
        if previous is not None and not sip.isdeleted(previous) and previous.isVisible():
            previous.setFocus()
    def eventFilter(self,watched,event):
        kind=event.type()
        if watched is self.parentWidget() and kind == QEvent.Type.Resize:
            self.arrange()
        elif kind in (QEvent.Type.Shortcut,QEvent.Type.FocusIn) and self.is_top():
            if not self.contains(watched):
                if kind == QEvent.Type.Shortcut:
                    return True
                if not self._focus_pending:
                    self._focus_pending=True
                    QTimer.singleShot(0,self.reclaim_focus)
        return False
def dialogs_exec(dialog):
    owner=dialog.parentWidget()
    overlay=DialogsOverlay(owner)
    focus=QApplication.focusWidget()
    preferred=dialog.size() if dialog.testAttribute(Qt.WidgetAttribute.WA_Resized) else QSize()
    overlay.attach(dialog,dialog.windowTitle(),preferred)
    loop=QEventLoop()
    result=[int(QDialog.DialogCode.Rejected)]
    def finished(code):
        result[0]=code
        loop.quit()
    dialog.finished.connect(finished)
    dialog.destroyed.connect(loop.quit)
    overlay.destroyed.connect(loop.quit)
    QApplication.instance().aboutToQuit.connect(loop.quit)
    try:
        dialog.setResult(0)
        overlay.present()
        if not overlay.contains(QApplication.focusWidget()):
            dialog.setFocus()
        loop.exec()
    finally:
        try:
            QApplication.instance().aboutToQuit.disconnect(loop.quit)
        except (RuntimeError,TypeError):
            pass
        if not sip.isdeleted(overlay):
            overlay.hide()
        if not sip.isdeleted(dialog):
            dialog.finished.disconnect(finished)
            dialog.hide()
            if not sip.isdeleted(overlay):
                overlay.scroll.takeWidget()
            dialog.setParent(owner if owner is not None and not sip.isdeleted(owner) else None,
                             Qt.WindowType.Widget)
        if not sip.isdeleted(overlay):
            overlay.hide()
            overlay.deleteLater()
        if focus is not None and not sip.isdeleted(focus) and focus.isVisible():
            focus.setFocus()
    return result[0]
def dialogs_message(owner,title,text,buttons,default,icon):
    box=QMessageBox(owner)
    if hasattr(QMessageBox, "Option"):
        box.setOption(QMessageBox.Option.DontUseNativeDialog,True)
    box.setWindowTitle(title)
    box.setTextFormat(Qt.TextFormat.PlainText)
    box.setText(str(text))
    box.setIcon(icon)
    box.setStandardButtons(buttons)
    if default != QMessageBox.StandardButton.NoButton:
        box.setDefaultButton(default)
    try:
        code=dialogs_exec(box)
        clicked=box.clickedButton()
        if clicked is not None:
            return box.standardButton(clicked)
        if code:
            return QMessageBox.StandardButton(code)
        for option in (QMessageBox.StandardButton.Cancel,QMessageBox.StandardButton.No,QMessageBox.StandardButton.Ok):
            if buttons & option:
                return option
        return QMessageBox.StandardButton.NoButton
    finally:
        box.deleteLater()
def dialogs_question(owner,title,text,buttons=QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                     default=QMessageBox.StandardButton.NoButton):
    return dialogs_message(owner,title,text,buttons,default,QMessageBox.Icon.Question)
def dialogs_warning(owner,title,text,buttons=QMessageBox.StandardButton.Ok,
                    default=QMessageBox.StandardButton.NoButton):
    return dialogs_message(owner,title,text,buttons,default,QMessageBox.Icon.Warning)
def dialogs_information(owner,title,text,buttons=QMessageBox.StandardButton.Ok,
                        default=QMessageBox.StandardButton.NoButton):
    return dialogs_message(owner,title,text,buttons,default,QMessageBox.Icon.Information)
def dialogs_text(owner,title,label,text="",multiline=False):
    dialog=QInputDialog(owner)
    dialog.setWindowTitle(title)
    dialog.setLabelText(label)
    dialog.setOption(QInputDialog.InputDialogOption.UsePlainTextEditForTextInput,multiline)
    dialog.setTextValue(text)
    try:
        accepted=dialogs_exec(dialog) == QDialog.DialogCode.Accepted
        return dialog.textValue(),accepted
    finally:
        dialog.deleteLater()
def dialogs_multiline(owner,title,label,text=""):
    return dialogs_text(owner,title,label,text,multiline=True)
def dialogs_color(initial,owner,title):
    dialog=QColorDialog(initial,owner)
    dialog.setOption(QColorDialog.ColorDialogOption.DontUseNativeDialog,True)
    dialog.setWindowTitle(title)
    try:
        return dialog.selectedColor() if dialogs_exec(dialog) == QDialog.DialogCode.Accepted else QColor()
    finally:
        dialog.deleteLater()
class DialogsBase(QDialog):
    def __init__(self,owner,title,cancel=True):
        overlay=DialogsOverlay(owner)
        super().__init__(overlay)
        self.setWindowFlags(Qt.WindowType.Widget)
        overlay.panel=self
        self.overlay=overlay
        self.callback=None
        self.setObjectName("dialogsPanel")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground)
        self.setMinimumWidth(300)
        layout=QVBoxLayout(self)
        heading = QLabel(f"<b>{title}</b>")
        layout.addWidget(heading)
        self.content=QVBoxLayout()
        layout.addLayout(self.content,1)
        layout.addWidget(self.build_buttons(cancel))
        self.finished.connect(self.finish)
    def build_buttons(self,cancel):
        kinds=QDialogButtonBox.StandardButton
        chosen=kinds.Ok | kinds.Cancel if cancel else kinds.Ok
        buttons=QDialogButtonBox(chosen)
        buttons.button(kinds.Ok).setText(i18n_text("OK"))
        if cancel:
            buttons.button(kinds.Cancel).setText(i18n_text("Cancel"))
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        return buttons
    def value(self):
        return True
    def launch(self,callback=None):
        self.callback=callback
        self.overlay.present()
        self.focus_first()
    def focus_first(self):
        field=self.findChild(QLineEdit)
        (field or self).setFocus()
    def finish(self,result):
        accepted=result == QDialog.DialogCode.Accepted
        value=self.value() if accepted else None
        self.overlay.hide()
        self.overlay.restore_focus()
        self.overlay.deleteLater()
        if self.callback:
            self.callback(value)
class DialogsMessage(DialogsBase):
    def __init__(self,owner,title,text,cancel=False):
        super().__init__(owner,title,cancel)
        label=QLabel(text)
        label.setTextFormat(Qt.TextFormat.PlainText)
        label.setWordWrap(True)
        self.content.addWidget(label)
class DialogsInput(DialogsBase):
    def __init__(self,owner,title,text="",initial=""):
        super().__init__(owner,title)
        if text:
            self.content.addWidget(QLabel(text))
        self.field=QLineEdit(initial)
        self.field.selectAll()
        self.content.addWidget(self.field)
    def value(self):
        return self.field.text()
class DialogsFile(DialogsBase):
    def __init__(self,owner,title,mode="open",filters=None,folder=None):
        super().__init__(owner,title)
        self.mode=mode
        self.pending=None
        self.setMinimumSize(560,400)
        self.location=QLineEdit()
        self.model=self.build_model(filters)
        self.view=self.build_view()
        self.name=QLineEdit()
        self.notice=QLabel()
        self.notice.setTextFormat(Qt.TextFormat.PlainText)
        self.content.addWidget(self.location)
        if mode in ("save", "folder"):
            create=QPushButton(i18n_text("New folder"))
            create.setAutoDefault(False)
            create.clicked.connect(self.create_folder)
            self.content.addWidget(create)
        for widget in (self.view,self.name,self.notice):
            self.content.addWidget(widget)
        self.name.setVisible(mode == "save")
        self.location.returnPressed.connect(self.go_location)
        self.enter(Path(folder or Path.home()))
    def create_folder(self):
        from folders import folders_require_name
        parent=self.folder()
        def create(name):
            if name is None:
                return
            try:
                name=name.strip()
                folders_require_name(name)
                target=parent/name
                target.mkdir()
                self.enter(target)
            except (OSError,ValueError) as error:
                self.notice.setText(str(error))
            self.focus_first()
        DialogsInput(self.overlay,i18n_text("New folder"),initial=i18n_text("New folder")).launch(create)
    def focus_first(self):
        field=self.name if self.mode == "save" else self.view
        field.setFocus()
    def build_model(self,filters):
        model=QFileSystemModel(self)
        kinds=QDir.Filter.AllDirs | QDir.Filter.NoDot
        if self.mode != "folder":
            kinds |= QDir.Filter.Files
        model.setFilter(kinds)
        if filters:
            model.setNameFilters(filters)
            model.setNameFilterDisables(False)
        model.setRootPath(str(Path.home()))
        return model
    def build_view(self):
        view=QTreeView()
        view.setModel(self.model)
        view.setRootIsDecorated(False)
        view.setItemsExpandable(False)
        view.setColumnWidth(0,280)
        view.doubleClicked.connect(self.activate)
        view.clicked.connect(self.pick)
        return view
    def folder(self):
        return Path(self.model.filePath(self.view.rootIndex()))
    def enter(self,path):
        path=path.resolve()
        self.view.setRootIndex(self.model.setRootPath(str(path)))
        self.view.clearSelection()
        self.view.setCurrentIndex(self.view.rootIndex())
        self.location.setText(str(path))
        self.pending=None
        self.notice.clear()
    def go_location(self):
        path=Path(self.location.text()).expanduser()
        if path.is_dir():
            self.enter(path)
    def pick(self,index):
        if not self.model.isDir(index):
            self.name.setText(self.model.fileName(index))
    def activate(self,index):
        if self.model.isDir(index):
            self.enter(Path(self.model.filePath(index)))
        else:
            self.pick(index)
            self.accept()
    def selected(self):
        index=self.view.currentIndex()
        if not index.isValid() or index == self.view.rootIndex():
            return None
        return Path(self.model.filePath(index))
    def value(self):
        if self.mode == "save":
            return self.folder() / self.name.text().strip()
        if self.mode == "folder":
            return self.selected() or self.folder()
        return self.selected()
    def accept(self):
        if self.location.hasFocus():
            return
        if self.mode == "open" and not self.check_open():
            return
        if self.mode == "save" and not self.check_save():
            return
        super().accept()
    def check_open(self):
        path=self.selected()
        return path is not None and path.is_file()
    def check_save(self):
        name=self.name.text().strip()
        if not name:
            return False
        path=self.value()
        if path.is_dir():
            return False
        if path.exists() and self.pending != path:
            self.pending=path
            self.notice.setText(f"{name}: OK ?")
            return False
        return True
class DialogsAbout(DialogsMessage):
    def __init__(self,owner):
        info=about_info()
        text = "\n".join([f"{info['name']} {info['version']}",
                          info["developer"],info["email"],info["license"]])
        super().__init__(owner,i18n_text("About"),text)
class DialogsPrint(DialogsBase):
    def __init__(self,owner):
        super().__init__(owner,i18n_text("Print"))
        self.choice=QComboBox()
        for name in QPrinterInfo.availablePrinterNames():
            self.choice.addItem(name,name)
        self.choice.addItem("PDF", "")
        self.content.addWidget(self.choice)
    def value(self):
        return self.choice.currentData()
def dialogs_print_device(name,render):
    info=QPrinterInfo.printerInfo(name)
    render(QPrinter(info))
def dialogs_print_pdf(path,render):
    printer=QPrinter()
    printer.setOutputFormat(QPrinter.OutputFormat.PdfFormat)
    printer.setOutputFileName(str(path.with_suffix(".pdf")))
    render(printer)
def dialogs_print_route(owner,name,render):
    if name is None:
        return
    if name:
        dialogs_print_device(name,render)
        return
    dialog=DialogsFile(owner, "PDF", "save",["*.pdf"])
    dialog.launch(lambda path:path and dialogs_print_pdf(path,render))
def dialogs_print(owner,render):
    DialogsPrint(owner).launch(lambda name:dialogs_print_route(owner,name,render))
