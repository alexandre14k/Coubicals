from dialogs import dialogs_exec,dialogs_question,dialogs_warning
import importlib.util
import re
import sys
from pathlib import Path
from PyQt6 import sip
from PyQt6.QtCore import QEvent,QTimer,Qt
from PyQt6.QtGui import QColor,QKeySequence,QTextCursor,QImageReader,QPixmap,QImage,QIcon,QPainter,QPen
from PyQt6.QtWidgets import (
    QComboBox,QDialogButtonBox,QHBoxLayout,QLabel,QMenu,QMessageBox,QPlainTextEdit,QScrollArea,QHeaderView,
    QPushButton,QSplitter,QStyle,QTabWidget,QTreeView,QTreeWidget,QTreeWidgetItem,QToolButton,QVBoxLayout,QWidget,
)
from dialogs import DialogsBase,DialogsFile
from fonts import fonts_fixed
from i18n import i18n_app,i18n_subscribe
from session import session_load,session_save
from ui.dialogpaths import dialogs_default_folder
from ui.tabs import CoubicalsTabs
from windows import WindowsFrame,windows_manager
tr=i18n_app("develop/ide")
def ide_helper(name):
    key="coubicals_ide_"+name
    if key not in sys.modules:
        path=Path(__file__).parent/"ide"/(name+".py")
        spec=importlib.util.spec_from_file_location(key,path)
        module=importlib.util.module_from_spec(spec)
        sys.modules[key]=module
        try:
            spec.loader.exec_module(module)
        except Exception:
            sys.modules.pop(key,None)
            raise
    return sys.modules[key]
def terminal_module():
    path=Path(__file__).parent.parent/"utility"/"terminal.py"
    for key in ("terminal","coubicals_app_utility_terminal","coubicals_ide_terminal"):
        module=sys.modules.get(key)
        if module is not None and Path(getattr(module,"__file__","")).resolve()==path.resolve():
            return module
    key="coubicals_ide_terminal"
    spec=importlib.util.spec_from_file_location(key,path)
    module=importlib.util.module_from_spec(spec)
    sys.modules[key]=module
    try:
        spec.loader.exec_module(module)
    except Exception:
        sys.modules.pop(key,None)
        raise
    return module
IMAGE_SUFFIXES={".png",".jpg",".jpeg",".gif",".bmp",".webp",".svg",".ico",".tif",".tiff"}
class ImagePage(QScrollArea):
    def __init__(self,path):
        super().__init__()
        self.path=path
        reader=QImageReader(str(path))
        reader.setAutoTransform(True)
        size=reader.size()
        if size.isValid() and max(size.width(),size.height())>4096:
            size.scale(4096,4096,Qt.AspectRatioMode.KeepAspectRatio)
            reader.setScaledSize(size)
        self.image=reader.read()
        if self.image.isNull():
            raise ValueError("Invalid image")
        label=QLabel()
        label.setPixmap(QPixmap.fromImage(self.image))
        label.resize(self.image.size())
        self.setWidget(label)
        self.setAlignment(Qt.AlignmentFlag.AlignCenter)
class IDEStyleDialog(DialogsBase):
    def __init__(self,owner,styles,editor,terminal):
        super().__init__(owner,tr("Set Style"))
        self.content.addWidget(QLabel(tr("Editor style")))
        self.editor=self.style_choice(styles,styles.EDITOR_STYLES,editor)
        self.content.addWidget(self.editor)
        self.content.addWidget(QLabel(tr("Terminal style")))
        self.terminal=self.style_choice(styles,styles.TERMINAL_STYLES,terminal)
        self.content.addWidget(self.terminal)
    def style_choice(self,styles,palettes,current):
        choice=QComboBox()
        for key in palettes:
            choice.addItem(tr(key),key)
        choice.setCurrentIndex(choice.findData(styles.style_name(palettes,current)))
        return choice
    def build_buttons(self,cancel):
        buttons=super().build_buttons(cancel)
        buttons.button(QDialogButtonBox.StandardButton.Ok).setText(tr("Apply"))
        return buttons
    def focus_first(self):
        self.editor.setFocus()
    def value(self):
        return self.editor.currentData(),self.terminal.currentData()
class IDEWindow(WindowsFrame):
    icon_name="computer"
    _coubicals_i18n_route="develop/ide"
    def __init__(self):
        super().__init__(tr("IDE"))
        self.editor_module=ide_helper("editor")
        self.styles=ide_helper("styles")
        settings=session_load()
        self.editor_style=self.styles.style_name(self.styles.EDITOR_STYLES,settings.get("ide_editor_style"))
        self.terminal_style=self.styles.style_name(self.styles.TERMINAL_STYLES,settings.get("ide_terminal_style"))
        self.project_module=ide_helper("project")
        self.command_module=ide_helper("commands")
        self.folder=None
        self.last_folder=dialogs_default_folder()
        self.file_path=None
        self.repo=None
        self.git_status={}
        self.shell=None
        self.shell_folder=None
        self.shutting_down=False
        self.approved={}
        self.ide_actions=[]
        self.panel_controls={}
        self.panel_actions={}
        self.command_values=dict.fromkeys(self.command_module.BUTTONS,"")
        self.runner=self.command_module.CommandRunner(self)
        self.monitor=self.project_module.GitMonitor(self)
        self.monitor.changed.connect(self.git_changed)
        self.outline_timer=QTimer(self)
        self.outline_timer.setSingleShot(True)
        self.outline_timer.setInterval(250)
        self.outline_timer.timeout.connect(self.refresh_outline)
        self.build_work()
        self.build_actions()
        self.set_panel("Terminal",False)
        self.set_panel("Symbols",False)
        self.runner.output.connect(self.append_output)
        self.runner.finished.connect(self.command_finished)
        self.runner.failed.connect(self.command_failed)
        self.runner.running.connect(lambda busy:self.refresh_buttons(busy))
        self.closed.connect(self.shutdown)
        self.new_tab()
        self.refresh_buttons()
        QTimer.singleShot(0,self.ensure_shell)
        self.resize(1060,730)
        self.setAcceptDrops(True)
        i18n_subscribe(self.retranslate)
    def build_work(self):
        self.splitter=QSplitter(Qt.Orientation.Horizontal)
        self.splitter.setChildrenCollapsible(False)
        self.splitter.setOpaqueResize(True)
        self.project_panel=QWidget()
        left=QVBoxLayout(self.project_panel)
        left.setContentsMargins(2,2,2,2)
        self.project_label=QLabel(tr("Project"))
        left.addWidget(self.project_label)
        self.project_placeholder=QLabel(tr("No project folder"))
        self.project_placeholder.setWordWrap(True)
        self.project_placeholder.setAlignment(Qt.AlignmentFlag.AlignTop|Qt.AlignmentFlag.AlignHCenter)
        left.addWidget(self.project_placeholder,1)
        self.tree_model=self.project_module.ProjectModel(self)
        self.tree=QTreeView()
        self.tree_proxy=self.project_module.ProjectProxy(self)
        self.tree_proxy.setSourceModel(self.tree_model)
        self.tree.setModel(self.tree_proxy)
        from ui.filetooltips import attach_model_tooltip
        attach_model_tooltip(self.tree)
        self.tree.setHeaderHidden(True)
        self.tree.setUniformRowHeights(True)
        self.tree.setSortingEnabled(True)
        self.tree.sortByColumn(0,Qt.SortOrder.AscendingOrder)
        for column in (1,2,3):
            self.tree.hideColumn(column)
        self.tree.hide()
        self.tree.doubleClicked.connect(self.tree_open)
        left.addWidget(self.tree,1)
        self.splitter.addWidget(self.panel_wrapper("Project",self.project_panel,"left"))
        self.center=QSplitter(Qt.Orientation.Vertical)
        self.center.setChildrenCollapsible(False)
        self.center.setOpaqueResize(True)
        self.tabs=CoubicalsTabs(new_label="New tab")
        self.tabs.newRequested.connect(self.new_tab)
        self.tabs.tabCloseRequested.connect(self.close_tab)
        bar=self.tabs.tabBar()
        bar.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        bar.customContextMenuRequested.connect(self.tab_context_menu)
        self.tabs.currentChanged.connect(self.current_changed)
        self.center.addWidget(self.tabs)
        self.bottom=QTabWidget()
        self.shell_panel=QWidget()
        self.shell_layout=QVBoxLayout(self.shell_panel)
        self.shell_layout.setContentsMargins(3,3,3,3)
        self.shell_tabs=CoubicalsTabs(new_label="New tab")
        self.shell_tabs.newRequested.connect(self.new_shell)
        self.shell_tabs.tabCloseRequested.connect(self.close_shell)
        self.shell_tabs.currentChanged.connect(lambda _:setattr(self,"shell",self.shell_tabs.currentWidget()))
        self.shell_layout.addWidget(self.shell_tabs,1)
        self.bottom.addTab(self.shell_panel,tr("Terminal"))
        self.output=QPlainTextEdit()
        self.output.setReadOnly(True)
        self.output.setProperty("coubicalsFixedFont",True)
        self.output.setFont(fonts_fixed())
        self.output.setMaximumBlockCount(4000)
        self.output.setStyleSheet(self.styles.text_stylesheet(self.styles.TERMINAL_STYLES[self.terminal_style]))
        self.bottom.addTab(self.output,tr("Command output"))
        self.center.addWidget(self.panel_wrapper("Terminal",self.bottom,"bottom"))
        self.center.setStretchFactor(0,1)
        self.center.setSizes([500,180])
        self.splitter.addWidget(self.center)
        self.outline_panel=QWidget()
        right=QVBoxLayout(self.outline_panel)
        right.setContentsMargins(2,2,2,2)
        self.outline_label=QLabel(tr("Symbols"))
        right.addWidget(self.outline_label)
        self.outline=QTreeWidget()
        self.outline.setColumnCount(2)
        self.outline.setHeaderLabels([tr("Symbol"),tr("Type")])
        self.outline.setHeaderHidden(True)
        self.outline.header().setSectionResizeMode(0,QHeaderView.ResizeMode.Stretch)
        self.outline.header().setSectionResizeMode(1,QHeaderView.ResizeMode.ResizeToContents)
        self.outline.setUniformRowHeights(True)
        self.outline.itemClicked.connect(self.go_symbol)
        self.outline.itemActivated.connect(self.go_symbol)
        right.addWidget(self.outline,1)
        self.splitter.addWidget(self.panel_wrapper("Symbols",self.outline_panel,"right"))
        self.splitter.setStretchFactor(1,1)
        self.splitter.setSizes([210,610,220])
        self.set_work(self.splitter)
    def panel_wrapper(self,key,panel,side):
        self.panel_controls[key]=(panel,panel,None,side)
        return panel
    def panel_icon(self,side):
        pix=QPixmap(24,24)
        pix.fill(Qt.GlobalColor.transparent)
        painter=QPainter(pix)
        try:
            painter.setPen(QPen(self.palette().windowText().color(),1.5))
            painter.drawRect(3,4,18,16)
            if side=="left":painter.drawLine(9,4,9,20)
            elif side=="right":painter.drawLine(15,4,15,20)
            else:painter.drawLine(3,14,21,14)
        finally:
            painter.end()
        return QIcon(pix)
    def set_panel(self,key,shown):
        panel,_,_,side=self.panel_controls[key]
        splitter=self.center if side=="bottom" else self.splitter
        index=splitter.indexOf(panel)
        if not shown and not panel.isHidden():
            size=splitter.sizes()[index]
            if size>0:
                panel._saved_size=size
        panel.setVisible(shown)
        if shown:
            sizes=splitter.sizes()
            sizes[index]=max(100,getattr(panel,"_saved_size",180))
            splitter.setSizes(sizes)
        if key in self.panel_actions:
            self.panel_actions[key].setChecked(shown)
    def action(self,menu,key,callback,shortcut=None,icon=None):
        action=self.add_action(menu,key,callback)
        action.setText(tr(key))
        if shortcut:
            action.setShortcut(QKeySequence(shortcut))
        if icon is not None:
            from iconstyle import action_icon
            action.setIcon(action_icon(self.style().standardIcon(icon)))
            self.tool_bar.addAction(action)
        self.ide_actions.append((action,key,icon))
        return action
    def build_actions(self):
        std=QStyle.StandardPixmap
        self.action("File","New",self.new_tab,"Ctrl+N",std.SP_FileIcon)
        self.action("File","Open",self.open_dialog,"Ctrl+O",std.SP_DialogOpenButton)
        self.action("File","Open folder",self.open_folder_dialog,"Ctrl+Shift+O")
        self.action("File","Save",self.save,"Ctrl+S",std.SP_DialogSaveButton)
        self.action("File","Save as",self.save_as,"Ctrl+Shift+S")
        self.action("File","Close tab",lambda:self.close_tab(self.tabs.currentIndex()),"Ctrl+W")
        self.action("File","Export to PDF",self.export_pdf)
        self.action("File","Print preview",self.print_preview)
        self.action("File","Print",self.print_file,"Ctrl+P")
        self.action("File","Exit",self.close_window)
        for name,method,key in (("Undo","undo","Ctrl+Z"),("Redo","redo","Ctrl+Y"),
                                ("Cut","cut","Ctrl+X"),("Copy","copy","Ctrl+C"),
                                ("Paste","paste","Ctrl+V"),("Select all","selectAll","Ctrl+A")):
            self.action("Edit",name,lambda m=method:self.edit(m)).setShortcuts([])
        self.action("Edit","Search",self.search_dialog,"Ctrl+F").setShortcutContext(Qt.ShortcutContext.WidgetWithChildrenShortcut)
        self.search_action=self.ide_actions[-1][0]
        self.search_action.setIcon(self.search_icon())
        self.tool_bar.addAction(self.search_action)
        self.action("Edit","Set Style",self.style_dialog)
        self.action("Edit","Play command",self.configure)
        self.action("View","Next tab",lambda:self.tabs.step(1),"Ctrl+Tab")
        self.action("View","Previous tab",lambda:self.tabs.step(-1),"Ctrl+Shift+Tab")
        self.tool_bar.addSeparator()
        self.command_actions={"Play":self.action("Edit","Play",lambda:self.run_command("Play"),icon=std.SP_MediaPlay)}
        self.command_actions["Play"].setIcon(self.command_module.command_icon("Play"))
        for key in ("Project","Terminal","Symbols"):
            action=self.action("View",key,lambda k=key:self.set_panel(k,self.panel_controls[k][1].isHidden()))
            action.setCheckable(True)
            action.setChecked(True)
            self.panel_actions[key]=action
            action.setIcon(self.panel_icon(self.panel_controls[key][3]))
            self.tool_bar.addAction(action)
        self.action("View","New terminal",self.show_new_shell)
        self.stop_action=self.action("Edit","Stop command",self.runner.stop)
        self.action("Edit","Clear output",self.output.clear)
        for action in [*self.command_actions.values(),self.stop_action]:
            action.setShortcuts([])
    def style_dialog(self):
        IDEStyleDialog(self,self.styles,self.editor_style,self.terminal_style).launch(self.apply_styles)
    def apply_styles(self,choice):
        if choice is None:
            return
        editor,terminal=choice
        if editor not in self.styles.EDITOR_STYLES or terminal not in self.styles.TERMINAL_STYLES:
            return
        try:
            settings=session_load()
            settings.update(ide_editor_style=editor,ide_terminal_style=terminal)
            session_save(settings)
        except OSError:
            self.error("Cannot save settings")
            return
        self.editor_style,self.terminal_style=editor,terminal
        for page in self.pages():
            if self.is_source(page):
                page.set_editor_style(self.styles.EDITOR_STYLES[editor])
        palette=self.styles.TERMINAL_STYLES[terminal]
        self.output.setStyleSheet(self.styles.text_stylesheet(palette))
        for index in range(self.shell_tabs.count()):
            self.shell_tabs.widget(index).set_color_scheme(palette)
    def pages(self):
        return [self.tabs.widget(i) for i in range(self.tabs.count())]
    def current(self):
        return self.tabs.currentWidget()
    def has_page(self,page):
        return isinstance(page,QWidget) and not sip.isdeleted(page) and self.tabs.indexOf(page)>=0
    def existing(self,path):
        return next((page for page in self.pages() if page.path==path),None)
    def new_tab(self,page=None):
        if not isinstance(page,(self.editor_module.SourceEditor,ImagePage)):
            page=self.editor_module.SourceEditor()
        if self.is_source(page):
            page.set_editor_style(self.styles.EDITOR_STYLES[self.editor_style])
            page.filesDropped.connect(lambda paths:[self.open_path(path) for path in paths])
            page.document().modificationChanged.connect(lambda _:self.page_changed(page))
            page.textChanged.connect(lambda:self.outline_timer.start() if self.current() is page else None)
            page.cursorPositionChanged.connect(lambda:self.refresh_status() if self.current() is page else None)
            page.selectionCountChanged.connect(lambda:self.refresh_status() if self.current() is page else None)
        self.tabs.addTab(page,"")
        self.tabs.setCurrentWidget(page)
        self.page_changed(page)
        page.setFocus()
        return page
    def is_source(self,page):
        return isinstance(page,self.editor_module.SourceEditor)
    def modified(self,page):
        return self.is_source(page) and page.document().isModified()
    def name(self,page):
        return page.path.name if page.path else tr("Untitled")
    def relative_name(self,path):
        if self.folder:
            try:
                return Path(path).relative_to(self.folder).as_posix()
            except ValueError:
                pass
        return Path(path).name
    def page_changed(self,page):
        if not self.has_page(page):
            return
        i=self.tabs.indexOf(page)
        self.tabs.setTabText(i,("* " if self.modified(page) else "")+self.name(page))
        self.tabs.setTabToolTip(i,self.relative_name(page.path) if page.path else self.name(page))
        if page is self.current():
            self.refresh_status()
        self.update_git_colors()
    def current_changed(self,*args):
        self.refresh_status()
        self.refresh_outline()
    def refresh_status(self):
        page=self.current()
        if page is None:
            self.file_path=None
            self.set_title(tr("IDE"))
            self.status_bar.clearMessage()
            return
        self.file_path=page.path
        prefix="* " if self.modified(page) else ""
        self.set_title(prefix+self.name(page)+" — "+tr("IDE"))
        if not self.is_source(page):
            self.status_bar.showMessage(f"{page.image.width()} × {page.image.height()} px")
            return
        cursor=page.textCursor()
        language=self.editor_module.language_for(page.path) or tr("Plain text")
        count=page.selection_count()
        selection=f"  |  {tr('Char')} {count}" if count else ""
        self.status_bar.showMessage(f"{tr('Line')} {cursor.blockNumber()+1}  |  {tr('Column')} {cursor.positionInBlock()+1}{selection}  |  {language}  |  {page.encoding.upper()}")
    def refresh_outline(self):
        self.outline.clear()
        page=self.current()
        self.outline_page=page
        if not self.is_source(page):
            return
        colors={
            "class":("#7b269c","#d6a0ff"),
            "method":("#145a9c","#78baff"),
            "function":("#145a9c","#78baff"),
            "variable":("#356b20","#a6e279"),
        }
        labels={"class":"Class","method":"Method","function":"Function","variable":"Variable"}
        dark=self.outline.palette().base().color().lightness()<128
        items=[]
        for label,row,parent,kind in ide_helper("symbols").typed_outline(
                page.toPlainText().splitlines(),self.editor_module.language_for(page.path)):
            type_text=tr(labels.get(kind,"Symbol"))
            item=QTreeWidgetItem([label,type_text])
            item.setData(0,Qt.ItemDataRole.UserRole,row)
            block=page.document().findBlockByNumber(row)
            if block.isValid():
                item.setData(0,Qt.ItemDataRole.UserRole.value+1,QTextCursor(block))
            color=QColor(colors.get(kind,("#505050","#cccccc"))[int(dark)])
            from PyQt6.QtGui import QBrush
            for column in (0,1):
                item.setForeground(column,QBrush(color))
                item.setToolTip(column,f"{type_text} · {tr('Line')} {row+1}")
            if parent is None:
                self.outline.addTopLevelItem(item)
            else:
                items[parent].addChild(item)
            items.append(item)
        self.outline.expandAll()
    def go_symbol(self,item,column=0):
        page=self.current()
        if not self.is_source(page) or page is not getattr(self,"outline_page",None):
            return
        cursor=item.data(0,Qt.ItemDataRole.UserRole.value+1)
        if isinstance(cursor,QTextCursor) and cursor.document() is page.document():
            block=cursor.block()
        else:
            block=page.document().findBlockByNumber(item.data(0,Qt.ItemDataRole.UserRole))
        if block.isValid():
            page.setTextCursor(QTextCursor(block))
            page.centerCursor()
            page.setFocus()
    def edit(self,method):
        from PyQt6.QtWidgets import QApplication
        focus=QApplication.focusWidget()
        if isinstance(focus,QPlainTextEdit) and self.isAncestorOf(focus):
            target=focus
        elif self.is_source(self.current()):
            target=self.current()
        else:
            return
        terminal=any(target is self.shell_tabs.widget(i) for i in range(self.shell_tabs.count()))
        if terminal and method=="paste":
            target.paste_terminal()
        elif not terminal or method in ("copy","selectAll"):
            getattr(target,method)()
    def error(self,message):
        dialogs_warning(self,tr("IDE"),tr(message))
    def open_dialog(self):
        DialogsFile(self,tr("Open"),"open",self.editor_module.filters()+["*"+x for x in sorted(IMAGE_SUFFIXES)]+["*"],self.folder or self.last_folder).launch(
            lambda path:path and self.open_path(path))
    def open_folder_dialog(self):
        DialogsFile(self,tr("Open folder"),"folder",[],self.folder or self.last_folder).launch(
            lambda path:path and self.open_folder(path))
    def open_folder(self,path):
        try:
            folder=Path(path).resolve()
            if not folder.is_dir():
                self.error("Cannot open folder")
                return False
        except (OSError,ValueError,RuntimeError):
            self.error("Cannot open folder")
            return False
        if self.folder==folder:
            return True
        self.folder=folder
        self.last_folder=folder
        self.tree.setRootIndex(self.tree_proxy.mapFromSource(self.tree_model.setRootPath(str(folder))))
        self.tree.show()
        self.project_placeholder.hide()
        self.project_label.setText(folder.name or folder.anchor)
        self.command_values=self.command_module.command_map(folder)
        self.refresh_buttons()
        self.monitor.set_folder(folder)
        if not any(getattr(self.shell_tabs.widget(i),"folder",None)==folder for i in range(self.shell_tabs.count())):
            self.new_shell(folder)
        for page in self.pages():
            self.page_changed(page)
        return True
    def tree_open(self,index):
        path=Path(self.tree_proxy.filePath(index))
        if path.is_file():
            self.open_path(path)
    def open_path(self,path):
        try:
            path=Path(path).resolve()
            if path.is_dir():
                return False
            existing=self.existing(path)
            if existing is not None:
                self.tabs.setCurrentWidget(existing)
                existing.setFocus()
                return True
            page=ImagePage(path) if path.suffix.casefold() in IMAGE_SUFFIXES else self.editor_module.SourceEditor()
            try:
                if self.is_source(page):page.load(path)
            except Exception:
                page.deleteLater()
                raise
        except (OSError,ValueError,RuntimeError) as error:
            self.error(str(error) if isinstance(error,ValueError) else "Cannot open file")
            return False
        old=self.current()
        placeholder=old if (self.tabs.count()==1 and self.is_source(old) and old.path is None and old.document().isEmpty()
                            and not old.document().isModified() and not old.document().isUndoAvailable()) else None
        self.last_folder=path.parent
        self.new_tab(page)
        if placeholder is not None:
            self.remove_page(placeholder)
        return True
    def dragEnterEvent(self,event):
        if event.mimeData().hasUrls() and event.possibleActions() & Qt.DropAction.CopyAction:
            if any(url.isLocalFile() for url in event.mimeData().urls()):
                event.setDropAction(Qt.DropAction.CopyAction)
                event.accept()
                return
        event.ignore()
    dragMoveEvent=dragEnterEvent
    def dropEvent(self,event):
        if not event.mimeData().hasUrls() or not event.possibleActions() & Qt.DropAction.CopyAction:
            event.ignore()
            return
        paths=[Path(url.toLocalFile()) for url in event.mimeData().urls() if url.isLocalFile()]
        if not paths:
            event.ignore()
            return
        event.setDropAction(Qt.DropAction.CopyAction)
        event.accept()
        for path in paths:
            self.open_path(path)
    def save(self,page=None,after=None):
        page=page if self.has_page(page) else self.current()
        if not self.is_source(page):
            return False
        if page.path is None:
            self.save_as(page,after)
            return False
        return self.save_to(page,page.path,after)
    def save_as(self,page=None,after=None):
        page=page if self.has_page(page) else self.current()
        if not self.is_source(page):
            return
        folder=page.path.parent if page.path else self.folder or self.last_folder
        DialogsFile(self,tr("Save as"),"save",self.editor_module.filters()+["*"],folder).launch(
            lambda path:path and self.save_to(page,path,after))
    def yes(self,text):
        return dialogs_question(self,tr("IDE"),tr(text),
                                    QMessageBox.StandardButton.Yes|QMessageBox.StandardButton.No,
                                    QMessageBox.StandardButton.No)==QMessageBox.StandardButton.Yes
    def save_to(self,page,path,after=None):
        if not self.has_page(page) or not self.is_source(page):
            return False
        try:
            path=Path(path).resolve()
            other=self.existing(path)
            if other is not None and other is not page:
                self.error("File is already open")
                return False
            if path==page.path:
                changed=not path.exists() or self.editor_module.source_digest(path)!=page.digest
                if changed and not self.yes("File changed on disk. Overwrite?"):
                    return False
            elif path.exists() and not self.yes("Replace existing file?"):
                return False
            page.save(path)
        except (OSError,ValueError,RuntimeError,UnicodeError):
            self.error("Cannot save file")
            return False
        self.last_folder=path.parent
        self.page_changed(page)
        self.monitor.refresh()
        if callable(after):
            after()
        return True
    def export_pdf(self):
        page=self.current()
        if not self.is_source(page):
            return
        text=page.toPlainText()
        DialogsFile(self,tr("Export to PDF"),"save",["*.pdf"],
                    page.path.parent if page.path else self.folder or self.last_folder).launch(
            lambda path:path and self.write_pdf(text,path))
    def write_pdf(self,text,path):
        path=Path(path)
        target=path if path.suffix.lower()==".pdf" else path.with_suffix(".pdf")
        if target!=path and target.exists() and not self.yes("Replace existing file?"):
            return
        try:
            ide_helper("printing").pdf(text,target)
        except (OSError,ValueError,RuntimeError):
            self.error("Cannot export PDF")
    def print_preview(self):
        if self.is_source(self.current()):
            ide_helper("printing").preview(self,self.current().toPlainText(),tr("Print preview"))
    def print_file(self):
        if self.is_source(self.current()):
            ide_helper("printing").print_file(self,self.current().toPlainText())
    def ask_save(self,page):
        b=QMessageBox.StandardButton
        return dialogs_question(self,tr("Save changes?"),self.relative_name(page.path) if page.path else self.name(page),
                                    b.Save|b.Discard|b.Cancel,b.Cancel)
    def remove_page(self,page):
        if not self.has_page(page):
            return
        self.tabs.removeTab(self.tabs.indexOf(page))
        page.deleteLater()
        if not self.tabs.count():
            self.new_tab()
        self.update_git_colors()
    def tab_context_menu(self,point):
        bar=self.tabs.tabBar()
        index=bar.tabAt(point)
        if index<0:
            return
        pages=self.pages()
        menu=QMenu(bar)
        all_action=menu.addAction(tr("Close all tabs"))
        right_action=menu.addAction(tr("Close tabs to the right"))
        left_action=menu.addAction(tr("Close tabs to the left"))
        right_action.setEnabled(index+1<len(pages))
        left_action.setEnabled(index>0)
        chosen=menu.exec(bar.mapToGlobal(point))
        targets={all_action:pages,right_action:pages[index+1:],
                 left_action:pages[:index]}
        selected=targets.get(chosen,[])
        menu.deleteLater()
        if selected:
            self.close_pages(selected)
    def close_tab(self,index):
        page=self.tabs.widget(index)
        if page is not None:
            self.close_pages([page])
    def close_pages(self,pages):
        if self.shutting_down:
            return
        remaining=list(reversed(pages))
        while remaining:
            page=remaining.pop()
            if not self.has_page(page):
                continue
            if self.modified(page):
                choice=self.ask_save(page)
                if choice==QMessageBox.StandardButton.Save:
                    self.save(page,lambda p=page,tail=list(reversed(remaining)):
                              self.finish_close_pages(p,tail))
                    return
                if choice!=QMessageBox.StandardButton.Discard:
                    return
            self.remove_page(page)
    def finish_close_pages(self,page,remaining):
        if self.shutting_down:
            return
        self.remove_page(page)
        if remaining:
            QTimer.singleShot(0,lambda:self.close_pages(remaining))
    def can_close(self):
        approved=self.approved
        self.approved={}
        for page in self.pages():
            if not self.modified(page) or approved.get(page)==page.document().revision():
                continue
            choice=self.ask_save(page)
            if choice==QMessageBox.StandardButton.Discard:
                approved[page]=page.document().revision()
                continue
            if choice!=QMessageBox.StandardButton.Save:
                return False
            if page.path is None:
                def resume():
                    self.approved=approved
                    QTimer.singleShot(0,self.close_window)
                self.save_as(page,resume)
                return False
            if not self.save(page):
                return False
        if self.runner.busy() and not self.yes("A command is running. Stop it and close?"):
            return False
        return True
    def git_changed(self,repo,status):
        self.repo,self.git_status=repo,status
        self.update_git_colors()
    def update_git_colors(self):
        dirty={self.project_module.path_key(p.path) for p in self.pages() if p.path and self.modified(p)}
        self.tree_model.update_status(self.git_status,dirty)
        dark=self.palette().base().color().lightness()<128
        for index,page in enumerate(self.pages()):
            code=self.git_status.get(self.project_module.path_key(page.path)) if page.path else None
            kind="unsaved" if self.modified(page) else self.project_module.git_kind(code) if code else None
            self.tabs.tabBar().setTabTextColor(index,self.project_module.git_color(kind,dark) if kind else QColor())
        self.tree.viewport().update()
    def ensure_shell(self):
        if not self.shutting_down and not self.shell_tabs.count():
            self.new_shell()
    def show_new_shell(self):
        self.set_panel("Terminal",True)
        self.bottom.setCurrentWidget(self.shell_panel)
        self.new_shell()
    def new_shell(self,folder=None,index=None):
        if self.shutting_down:return
        folder=folder if isinstance(folder,Path) else self.folder or self.last_folder
        try:
            module=terminal_module()
            backend=module.terminal_helper("backend").TerminalBackend(folder)
            view=module.terminal_helper("view").TerminalView(backend)
            backend.setParent(view)
            view.set_color_scheme(self.styles.TERMINAL_STYLES[self.terminal_style])
            view.folder=folder
        except (ImportError,OSError,RuntimeError):
            self.error("Terminal unavailable")
            return
        number=self.shell_tabs.count()+1
        i=self.shell_tabs.addTab(view,f"{tr('Terminal')} {number}") if index is None else self.shell_tabs.insertTab(index,view,f"{tr('Terminal')} {index+1}")
        self.shell_tabs.setCurrentIndex(i)
        self.shell=view
        backend.finished.connect(lambda:QTimer.singleShot(0,lambda:self.shell_exited(view)))
        QTimer.singleShot(0,view.start)
        if not self.bottom.isHidden() and self.bottom.currentWidget() is self.shell_panel:
            view.setFocus()
    def shell_exited(self,view):
        if sip.isdeleted(self) or self.shutting_down or sip.isdeleted(view):return
        index=self.shell_tabs.indexOf(view)
        if index<0:return
        folder=view.folder
        self.close_shell(index)
        self.new_shell(folder,index)
    def close_shell(self,index):
        view=self.shell_tabs.widget(index)
        if view is None:return
        self.shell_tabs.removeTab(index)
        view.close_session()
        view.deleteLater()
    def search_icon(self):
        pix=QPixmap(24,24)
        pix.fill(Qt.GlobalColor.transparent)
        painter=QPainter(pix)
        try:
            painter.setPen(QPen(self.palette().windowText().color(),2))
            painter.drawEllipse(4,4,11,11)
            painter.drawLine(14,14,20,20)
        finally:
            painter.end()
        return QIcon(pix)
    def search_dialog(self):
        dialog=getattr(self,"search_window",None)
        if dialog is None or sip.isdeleted(dialog):
            dialog=ide_helper("search").SearchDialog(self)
            dialog.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
            self.search_window=dialog
        dialog.show()
        dialog.raise_()
        dialog.activateWindow()
    def configure(self):
        if not self.folder:
            self.error("Open a project folder first")
            return
        folder=self.folder
        dialog=self.command_module.CommandDialog(self,self.command_values)
        if dialogs_exec(dialog)==dialog.DialogCode.Accepted:
            try:
                self.command_module.save_commands(folder,dialog.values())
            except OSError:
                self.error("Cannot save settings")
                return
            if folder==self.folder:
                self.command_values=dialog.values()
                self.refresh_buttons()
    def refresh_buttons(self,busy=None):
        busy=self.runner.busy() if busy is None else busy
        for key,action in self.command_actions.items():
            command=self.command_values.get(key,"")
            action.setEnabled(bool(self.folder and command and not busy))
            action.setToolTip(tr(key)+(f": {command}" if command else " — "+tr("Not configured")))
        self.stop_action.setEnabled(busy)
    def run_command(self,key):
        command=self.command_values.get(key,"")
        if not self.folder or not command or self.runner.busy():
            return
        if any(self.modified(page) for page in self.pages()) and not self.yes("Unsaved files are not included. Continue?"):
            return
        self.set_panel("Terminal",True)
        self.bottom.setCurrentWidget(self.output)
        self.append_output(f"\n[{tr(key)}] {self.folder.name}> {command}\n")
        self.runner.start(command,self.folder)
    def append_output(self,text):
        cursor=self.output.textCursor()
        cursor.movePosition(QTextCursor.MoveOperation.End)
        cursor.insertText(text)
        if self.output.document().characterCount()>1000000:
            cursor.setPosition(0)
            cursor.movePosition(QTextCursor.MoveOperation.Right,QTextCursor.MoveMode.KeepAnchor,200000)
            cursor.removeSelectedText()
        cursor.movePosition(QTextCursor.MoveOperation.End)
        self.output.setTextCursor(cursor)
        self.output.ensureCursorVisible()
    def command_finished(self,code):
        if not self.shutting_down:
            self.append_output(f"\n[{tr('Exit code')}: {code}]\n")
            self.monitor.refresh()
    def command_failed(self):
        self.append_output("\n"+tr("Cannot start command")+"\n")
    def changeEvent(self,event):
        super().changeEvent(event)
        if event.type()==QEvent.Type.PaletteChange:
            from iconstyle import action_icon
            for action,key,icon in getattr(self,"ide_actions",()):
                if key in getattr(self,"command_actions",{}):
                    action.setIcon(self.command_module.command_icon(key))
                elif icon is not None:
                    action.setIcon(action_icon(self.style().standardIcon(icon)))
            for key,action in getattr(self,"panel_actions",{}).items():
                action.setIcon(self.panel_icon(self.panel_controls[key][3]))
            if hasattr(self,"search_action"):self.search_action.setIcon(self.search_icon())
            if hasattr(self,"tree_model") and hasattr(self,"tabs"):
                self.update_git_colors()
            if hasattr(self,"outline") and hasattr(self,"tabs"):
                self.refresh_outline()
    def retranslate(self):
        if sip.isdeleted(self) or self.shutting_down:
            return
        for action,key,icon in self.ide_actions:
            action.setText(tr(key))
        self.project_label.setText((self.folder.name or self.folder.anchor) if self.folder else tr("Project"))
        self.project_placeholder.setText(tr("No project folder"))
        self.outline_label.setText(tr("Symbols"))
        self.outline.setHeaderLabels([tr("Symbol"),tr("Type")])
        for index in range(self.shell_tabs.count()):
            self.shell_tabs.setTabText(index,f"{tr('Terminal')} {index+1}")
        self.bottom.setTabText(0,tr("Terminal"))
        self.bottom.setTabText(1,tr("Command output"))
        self.tabs.new_button.setToolTip(tr("New tab"))
        self.tabs.new_button.setAccessibleName(tr("New tab"))
        for page in self.pages():
            self.page_changed(page)
        self.refresh_outline()
        self.refresh_buttons()
    def shutdown(self):
        if self.shutting_down:
            return
        self.shutting_down=True
        self.outline_timer.stop()
        self.monitor.shutdown()
        self.runner.shutdown()
        for i in reversed(range(self.shell_tabs.count())):
            self.close_shell(i)
    def show_about(self):
        from ui.appabout import appabout_show
        appabout_show(self,"develop/ide")
def ide_launch(path=None):
    manager=windows_manager()
    if manager is None:
        return None
    for window in list(manager.windows):
        if isinstance(window,IDEWindow) and not sip.isdeleted(window):
            manager.activate(window)
            if path:
                window.open_path(path)
            return window
    window=manager.open(IDEWindow())
    if path:
        window.open_path(path)
    return window
