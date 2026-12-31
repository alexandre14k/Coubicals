import os
import shutil
from pathlib import Path
from PyQt6 import sip
from PyQt6.QtCore import QDir,QItemSelectionModel,QPersistentModelIndex,QModelIndex,QMimeData,QSize,Qt,QTimer,pyqtSignal
from PyQt6.QtGui import (
    QFileSystemModel,
    QDrag,
    QPen,
    QKeySequence,
    QPainter,
    QShortcut,
    QTextDocument,
)
from PyQt6.QtWidgets import (
    QAbstractItemView,
    QApplication,
    QFileIconProvider,
    QHBoxLayout,
    QLineEdit,
    QListView,
    QListWidget,
    QMenu,
    QPushButton,
    QSizePolicy,
    QSplitter,
    QStackedWidget,
    QStyle,
    QTreeView,
    QVBoxLayout,
    QWidget,
)
from dialogs import DialogsFile,DialogsInput,DialogsMessage,dialogs_print
from files import files_create,files_open,files_openers,files_register
from folders import (
    folders_copy,
    folders_create,
    folders_desktop_dir,
    folders_move,
    folders_rename,
    folders_require_free,
)
from i18n import i18n_app
from icons import (
    icons_attach,
    icons_get,
    icons_set_size,
    icons_size,
    icons_step,
)
from log import log_warning
from menu import menu_apps,menu_available,menu_blue_icon,menu_launch
from shortcuts import (
    shortcuts_bind,
    shortcuts_put_paths,
    shortcuts_take_paths,
)
from trash import trash_dir,trash_put
from windows import WindowsFrame,windows_manager
from ui.tabs import CoubicalsTabs
from ui.dropfeedback import drop_folder_valid,drop_paint,drop_paths
i18n_text=i18n_app("utility/filemanager")
OPEN_WITH_FILE_APPS={
    "image/viewer", "image/paint", "media/player", "office/display",
    "office/pdfviewer", "utility/archive", "utility/hexeditor",
    "utility/texteditor", "develop/ide", "internet/browser",
}
OPEN_WITH_FOLDER_APPS={"utility/filemanager", "utility/terminal", "media/player"}
def filemanager_open_with_entries(paths):
    if not paths:
        return []
    try:
        regular=all(Path(path).is_file() for path in paths)
        folders=all(Path(path).is_dir() for path in paths)
        valid=all(Path(path).is_file() or Path(path).is_dir() for path in paths)
    except OSError:
        return []
    if not valid:
        return []
    allowed=set(OPEN_WITH_FILE_APPS if regular else
                  OPEN_WITH_FOLDER_APPS if folders else {"media/player"})
    if regular:
        registered={getattr(opener, "__module__", "")
                      for kind,opener in files_openers().items()
                      if kind != "folder"}
        for route,label,icon in menu_apps():
            flat=route.rsplit("/",1)[-1]
            if flat in registered or "coubicals_app_" + route.replace("/", "_") in registered:
                allowed.add(route)
    return sorted((entry for entry in menu_apps() if entry[0] in allowed),
                  key=lambda entry:i18n_text(entry[1]).casefold())
def filemanager_open(path):
    path=Path(path)
    return files_open(path)
def filemanager_attempt(operation,*args):
    try:
        return operation(*args)
    except (OSError,ValueError) as error:
        log_warning(i18n_text("File manager"),str(error))
        return None
def filemanager_inside_trash(path):
    try:
        root=trash_dir().resolve()
        target=Path(os.path.abspath(path))
        real=target.parent.resolve() / target.name
        return real == root or root in real.parents
    except (OSError,RuntimeError,ValueError):
        return True
def filemanager_trash(path):
    if filemanager_inside_trash(path):
        return Path(path)
    folders_require_free(path)
    return trash_put(path)
def filemanager_restore(source,target):
    folders_require_free(source)
    if os.path.lexists(target):
        raise FileExistsError(f"already exists: {target}")
    shutil.move(source,target)
    return target
class FilemanagerHistory:
    def __init__(self):
        self.done=[]
        self.undone=[]
    def record(self,moves):
        if moves:
            self.done.append(moves)
            del self.done[:-50]
            self.undone.clear()
    def undo(self):
        if not self.done:
            return
        moves=self.done.pop()
        for move in reversed(moves):
            origin,target=move[0],move[1]
            if origin is None:
                move[2]=filemanager_attempt(filemanager_trash,target)
            else:
                filemanager_attempt(
                    filemanager_restore,target,origin
                )
        self.undone.append(moves)
    def redo(self):
        if not self.undone:
            return
        moves=self.undone.pop()
        for origin,target,parked in moves:
            source=origin or parked
            if source is not None:
                filemanager_attempt(
                    filemanager_restore,source,target
                )
        self.done.append(moves)
def filemanager_history():
    if not hasattr(filemanager_history, "current"):
        filemanager_history.current=FilemanagerHistory()
    return filemanager_history.current
def filemanager_apply(operation,paths,folder=None):
    moves=[]
    for path in paths:
        args=(path,) if folder is None else (path,folder)
        target=filemanager_attempt(operation,*args)
        if target is None or target == path:
            continue
        origin=None if operation is folders_copy else path
        moves.append([origin,target,None])
    filemanager_history().record(moves)
def filemanager_created(target):
    if target is not None:
        filemanager_history().record([[None,target,None]])
def filemanager_standard_icon(name):
    pixmap=getattr(QStyle.StandardPixmap,name)
    return QApplication.style().standardIcon(pixmap)
def filemanager_size(size):
    for unit in ("B", "KiB", "MiB", "GiB"):
        if size < 1024:
            return f"{size:.0f} {unit}" if unit == "B" else (
                f"{size:.1f} {unit}"
            )
        size /= 1024
    return f"{size:.1f} TiB"
def filemanager_free_text(folder):
    if not folder.is_dir():
        return ""
    usage=filemanager_attempt(shutil.disk_usage,folder)
    if usage is None:
        return ""
    free=filemanager_size(usage.free)
    return f", {i18n_text('Free space')}: {free}"
def filemanager_item_text(path):
    try:
        if path.is_dir():
            return path.name
        size=filemanager_size(path.stat().st_size)
    except OSError:
        return path.name
    return f"{path.name} | {size}"
def filemanager_folder_name(folder):
    return i18n_text('Home folder') if folder == Path.home() else folder.name or str(folder)
def filemanager_crumbs(folder):
    chain=[*reversed(folder.parents),folder]
    home=Path.home()
    if home in chain:
        return chain[chain.index(home):]
    return chain
class FilemanagerPathbar(QStackedWidget):
    chosen=pyqtSignal(object)
    def __init__(self,parent=None):
        super().__init__(parent)
        self.folder=Path.home()
        self.crumbs=QWidget()
        self.row=QHBoxLayout(self.crumbs)
        self.row.setContentsMargins(4,0,4,0)
        self.row.setSpacing(0)
        self.entry=QLineEdit()
        self.entry.returnPressed.connect(self.accept_entry)
        self.addWidget(self.crumbs)
        self.addWidget(self.entry)
        self.setSizePolicy(
            QSizePolicy.Policy.Ignored,QSizePolicy.Policy.Fixed
        )
        self.setMinimumWidth(120)
        cancel=QShortcut(QKeySequence("Esc"),self.entry)
        cancel.setContext(Qt.ShortcutContext.WidgetShortcut)
        cancel.activated.connect(lambda:self.show_folder(self.folder))
    def clear_row(self):
        while self.row.count():
            widget=self.row.takeAt(0).widget()
            if widget is not None:
                widget.hide()
                widget.deleteLater()
    def add_crumb(self,text,folder):
        button=QPushButton(text.replace("&", "&&"))
        button.setCheckable(True)
        button.setChecked(folder == self.folder)
        button.clicked.connect(
            lambda checked=False:self.chosen.emit(folder)
        )
        self.row.addWidget(button)
    def show_folder(self,folder):
        self.folder=folder
        self.clear_row()
        chain=filemanager_crumbs(folder)
        if len(chain) > 4:
            self.add_crumb("‹",chain[-5])
        for part in chain[-4:]:
            self.add_crumb(filemanager_folder_name(part),part)
        self.row.addStretch(1)
        self.setCurrentWidget(self.crumbs)
    def accept_entry(self):
        self.chosen.emit(Path(self.entry.text()).expanduser())
    def edit(self):
        self.entry.setText(str(self.folder))
        self.setCurrentWidget(self.entry)
        self.entry.selectAll()
        self.entry.setFocus()
class FilemanagerSidebar(QListWidget):
    chosen=pyqtSignal(object)
    def __init__(self,parent=None):
        super().__init__(parent)
        self.setIconSize(QSize(20,20))
        self.setDragEnabled(True)
        self.setAcceptDrops(True)
        self.setDragDropMode(QAbstractItemView.DragDropMode.DragDrop)
        self._favourite_drop=None
        self.add_header("places")
        for name,folder,icon in self.places():
            self.add_place(name,folder,icon)
        from ui.devices import mounted_devices
        devices=[(name,path) for name,path in mounted_devices()
                   if str(path) != str(Path(Path.home().anchor))]
        if devices:
            self.add_header("Mounted devices")
            for name,path in devices:
                self.add_place(name,path, "SP_DriveHDIcon")
        self.itemClicked.connect(self.pick)
    def _favourite(self,item):
        return (item is not None and bool(item.data(Qt.ItemDataRole.UserRole.value+1))
                and bool(item.data(Qt.ItemDataRole.UserRole)))
    def startDrag(self,supportedActions):
        item=self.currentItem()
        if not self._favourite(item):return
        path=item.data(Qt.ItemDataRole.UserRole)
        mime=QMimeData()
        mime.setData("application/x-coubicals-favourite",path.encode("utf-8"))
        drag=QDrag(self)
        drag.setMimeData(mime)
        drag.setPixmap(item.icon().pixmap(self.iconSize()))
        drag.exec(Qt.DropAction.MoveAction)
        self._favourite_drop=None
        self.viewport().update()
    def _drag_path(self,event):
        if event.source() is not self or not event.mimeData().hasFormat("application/x-coubicals-favourite"):
            return None
        try:return bytes(event.mimeData().data("application/x-coubicals-favourite")).decode("utf-8")
        except UnicodeError:return None
    def _drop_target(self,point):
        item=self.itemAt(point)
        if self._favourite(item):
            return item.data(Qt.ItemDataRole.UserRole),point.y()>self.visualItemRect(item).center().y(),item
        if item is None:
            rows=[self.item(i) for i in range(self.count()) if self._favourite(self.item(i))]
            if rows and point.y()>self.visualItemRect(rows[-1]).bottom():
                return None,True,rows[-1]
        return None
    def dragEnterEvent(self,event):
        if self._drag_path(event) is not None:event.acceptProposedAction()
        else:event.ignore()
    def dragMoveEvent(self,event):
        dest=self._drop_target(event.position().toPoint()) if self._drag_path(event) is not None else None
        self._favourite_drop=dest
        self.viewport().update()
        if dest is not None:
            event.setDropAction(Qt.DropAction.MoveAction)
            event.accept()
        else:event.ignore()
    def dragLeaveEvent(self,event):
        self._favourite_drop=None
        self.viewport().update()
        event.accept()
    def dropEvent(self,event):
        source=self._drag_path(event)
        dest=self._drop_target(event.position().toPoint()) if source is not None else None
        self._favourite_drop=None
        self.viewport().update()
        if dest is None:
            event.ignore()
            return
        from favourites import favourites_reorder
        target,after,_=dest
        if favourites_reorder(source,target,after):
            event.setDropAction(Qt.DropAction.MoveAction)
            event.accept()
        else:event.ignore()
    def paintEvent(self,event):
        super().paintEvent(event)
        if self._favourite_drop is None:return
        _,after,item=self._favourite_drop
        rect=self.visualItemRect(item)
        line=rect.bottom() if after else rect.top()
        painter=QPainter(self.viewport())
        try:
            painter.setPen(QPen(self.palette().highlight().color(),2))
            painter.drawLine(rect.left()+2,line,rect.right()-2,line)
        finally:painter.end()
    def places(self):
        return [
            ("Home",Path.home(), "SP_DirHomeIcon"),
            ("Desktop",folders_desktop_dir(), "SP_DesktopIcon"),
            ("Trash",trash_dir(), "SP_TrashIcon"),
            ("File System",Path(Path.home().anchor),
             "SP_DriveHDIcon"),
        ]
    def add_header(self,name):
        self.addItem(i18n_text(name).capitalize())
        item=self.item(self.count() - 1)
        item.setFlags(Qt.ItemFlag.NoItemFlags)
    def add_place(self,name,folder,icon):
        self.addItem(i18n_text(name))
        item=self.item(self.count() - 1)
        item.setIcon(filemanager_standard_icon(icon))
        item.setData(Qt.ItemDataRole.UserRole,str(folder))
        item.setFlags(item.flags() & ~Qt.ItemFlag.ItemIsDragEnabled)
    def pick(self,item):
        folder=item.data(Qt.ItemDataRole.UserRole)
        if folder:
            self.chosen.emit(Path(folder))
    def mark(self,folder):
        self.clearSelection()
        for row in range(self.count()):
            item=self.item(row)
            if item.data(Qt.ItemDataRole.UserRole) == str(folder):
                self.setCurrentItem(item)
class FilemanagerIcons(QFileIconProvider):
    def icon(self,info):
        if isinstance(info,QFileIconProvider.IconType):
            folder=info == QFileIconProvider.IconType.Folder
            return icons_get("folder" if folder else "file")
        return icons_get("folder" if info.isDir() else "file")
class FilemanagerModel(QFileSystemModel):
    def __init__(self,parent=None):
        super().__init__(parent)
        self.provider=FilemanagerIcons()
        self.setIconProvider(self.provider)
        self.setFilter(
            QDir.Filter.AllEntries
            | QDir.Filter.NoDotAndDotDot
        )
    def flags(self,index):
        flags=super().flags(index)
        if not index.isValid() or self.isDir(index):
            flags |= Qt.ItemFlag.ItemIsDropEnabled
        return flags
    def supportedDropActions(self):
        return Qt.DropAction.MoveAction | Qt.DropAction.CopyAction
    def canDropMimeData(self,data,action,row,column,parent):
        folder=Path(self.filePath(parent) if parent.isValid() else self.rootPath())
        return (action in (Qt.DropAction.MoveAction,Qt.DropAction.CopyAction)
                and drop_folder_valid(folder,drop_paths(data)))
    def dropMimeData(self,data,action,row,column,parent):
        folder=Path(
            self.filePath(parent)
            if parent.isValid()
            else self.rootPath()
        )
        paths=drop_paths(data)
        if not self.canDropMimeData(data,action,row,column,parent):
            return False
        copy=action == Qt.DropAction.CopyAction
        operation=folders_copy if copy else folders_move
        filemanager_apply(
            operation,
            [path for path in paths if path != folder],
            folder,
        )
        return True
class FilemanagerDropFeedback:
    """Draw only the accepted folder under the current drag."""
    def set_drop_target(self,index=None):
        target=QPersistentModelIndex(index) if index is not None else QPersistentModelIndex()
        if target != getattr(self, "_drop_target",QPersistentModelIndex()):
            self._drop_target=target
            self.viewport().update()
    def dragEnterEvent(self,event):
        self.set_drop_target()
        super().dragEnterEvent(event)
    def dragMoveEvent(self,event):
        super().dragMoveEvent(event)
        index=self.indexAt(event.position().toPoint())
        if index.isValid():
            index=index.siblingAtColumn(0)
        if (event.isAccepted() and index.isValid()
                and self.dropIndicatorPosition() == QAbstractItemView.DropIndicatorPosition.OnItem
                and self.model().isDir(index)
                and drop_folder_valid(Path(self.model().filePath(index)),
                                      drop_paths(event.mimeData()))):
            self.set_drop_target(index)
        else:
            self.set_drop_target()
    def dragLeaveEvent(self,event):
        self.set_drop_target()
        super().dragLeaveEvent(event)
    def dropEvent(self,event):
        self.set_drop_target()
        super().dropEvent(event)
    def paintEvent(self,event):
        super().paintEvent(event)
        index=getattr(self, "_drop_target",None)
        if index is None or not index.isValid():
            return
        rect=self.visualRect(QModelIndex(index)).adjusted(1,1,-1,-1)
        if rect.isEmpty():
            return
        painter=QPainter(self.viewport())
        try:
            drop_paint(painter,rect)
        finally:
            painter.end()
class FilemanagerIconView(FilemanagerDropFeedback,QListView):
    pass
class FilemanagerDetailView(FilemanagerDropFeedback,QTreeView):
    pass
class FilemanagerTab(QWidget):
    moved=pyqtSignal()
    status=pyqtSignal(str)
    def __init__(self,folder,mode,parent=None):
        super().__init__(parent)
        self.folder=Path(folder)
        self.past=[]
        self.ahead=[]
        self.walker=None
        self.model=FilemanagerModel(self)
        layout=QVBoxLayout(self)
        layout.setContentsMargins(0,0,0,0)
        self.build_views()
        layout.addWidget(self.stack,1)
        self.timer=QTimer(self)
        self.timer.timeout.connect(self.search_step)
        self.model.directoryLoaded.connect(
            lambda path:self.report()
        )
        self.set_mode(mode)
        self.enter(self.folder,False)
    def build_views(self):
        self.icons=FilemanagerIconView()
        self.details=FilemanagerDetailView()
        self.results=QListWidget()
        self.stack=QStackedWidget()
        for view in (self.icons,self.details):
            view.setModel(self.model)
            self.prepare_view(view)
        self.details.setSelectionModel(self.icons.selectionModel())
        self.details.setSelectionBehavior(
            QAbstractItemView.SelectionBehavior.SelectRows
        )
        self.details.setColumnWidth(0,260)
        self.details.setSortingEnabled(True)
        self.details.sortByColumn(0,Qt.SortOrder.AscendingOrder)
        self.icons.selectionModel().selectionChanged.connect(
            lambda *ignored:self.report()
        )
        self.results.itemActivated.connect(
            lambda item:filemanager_open(item.text())
        )
        self.results.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        self.results.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.results.customContextMenuRequested.connect(self.search_context)
        for widget in (self.icons,self.details,self.results):
            self.stack.addWidget(widget)
    def prepare_view(self,view):
        if isinstance(view,QListView):
            view.setMovement(QListView.Movement.Static)
            view.setResizeMode(QListView.ResizeMode.Adjust)
        view.setSelectionMode(
            QAbstractItemView.SelectionMode.ExtendedSelection
        )
        view.setEditTriggers(
            QAbstractItemView.EditTrigger.NoEditTriggers
        )
        view.setDragEnabled(True)
        view.setAcceptDrops(True)
        view.setDropIndicatorShown(True)
        view.setDragDropMode(
            QAbstractItemView.DragDropMode.DragDrop
        )
        view.setDefaultDropAction(Qt.DropAction.MoveAction)
        view.activated.connect(self.activate)
        view.setContextMenuPolicy(
            Qt.ContextMenuPolicy.CustomContextMenu
        )
        view.customContextMenuRequested.connect(
            lambda point,view=view:self.context(view,point)
        )
        icons_attach(view,lambda size:self.resize_icons())
    def resize_icons(self):
        if not hasattr(self, "mode"):
            return
        self.set_mode(self.mode)
    def set_mode(self,mode):
        self.mode=mode
        size=icons_size()
        small=QSize(size // 2,size // 2)
        self.details.setIconSize(small)
        if mode == "icons":
            self.icons.setViewMode(QListView.ViewMode.IconMode)
            self.icons.setIconSize(QSize(size,size))
            self.icons.setGridSize(QSize(size + 56,size + 44))
            self.icons.setFlow(QListView.Flow.LeftToRight)
        else:
            self.icons.setViewMode(QListView.ViewMode.ListMode)
            self.icons.setIconSize(small)
            self.icons.setGridSize(QSize())
            self.icons.setFlow(QListView.Flow.TopToBottom)
        self.icons.setWrapping(True)
        self.icons.setMovement(QListView.Movement.Static)
        self.icons.setDragDropMode(
            QAbstractItemView.DragDropMode.DragDrop
        )
        self.stack.setCurrentWidget(
            self.details if mode == "details" else self.icons
        )
    def view(self):
        return self.details if self.mode == "details" else self.icons
    def enter(self,folder,remember=True):
        folder=Path(os.path.abspath(folder))
        if not folder.is_dir():
            return
        if remember and folder != self.folder:
            self.past.append(self.folder)
            self.ahead.clear()
        self.folder=folder
        self.stop_search()
        root=self.model.setRootPath(str(folder))
        self.icons.setRootIndex(root)
        self.details.setRootIndex(root)
        self.icons.selectionModel().clear()
        self.stack.setCurrentWidget(self.view())
        self.moved.emit()
        self.report()
    def back(self):
        if self.past:
            self.ahead.append(self.folder)
            self.enter(self.past.pop(),False)
    def forward(self):
        if self.ahead:
            self.past.append(self.folder)
            self.enter(self.ahead.pop(),False)
    def up(self):
        self.enter(self.folder.parent)
    def home(self):
        self.enter(Path.home())
    def activate(self,index):
        path=Path(self.model.filePath(index))
        if path.is_dir():
            self.enter(path)
        else:
            filemanager_open(path)
    def selected(self):
        if self.stack.currentWidget() is self.results:
            return [
                Path(item.text())
                for item in self.results.selectedItems()
            ]
        rows={
            index.siblingAtColumn(0)
            for index in self.icons.selectionModel().selectedIndexes()
        }
        return [Path(self.model.filePath(index)) for index in rows]
    def report(self):
        total=self.model.rowCount(self.icons.rootIndex())
        chosen=self.selected()
        if len(chosen) == 1:
            text=filemanager_item_text(chosen[0])
        elif chosen:
            text = f"{len(chosen)} {i18n_text('selected')}"
        else:
            text = f"{total} {i18n_text('items')}"
        self.status.emit(text + filemanager_free_text(self.folder))
    def search(self,pattern):
        self.results.clear()
        self.stack.setCurrentWidget(self.results)
        self.pattern=pattern.casefold()
        self.walker=os.walk(self.folder)
        self.timer.start(0)
    def search_step(self):
        step=next(self.walker,None) if self.walker else None
        if step is None or self.results.count() >= 500:
            self.stop_search()
            return
        root,folders,names=step
        for name in folders + names:
            if self.pattern in name.casefold():
                self.results.addItem(os.path.join(root,name))
        self.status.emit(f"{self.results.count()}")
    def stop_search(self):
        self.walker=None
        self.timer.stop()
    def search_context(self,point):
        item=self.results.itemAt(point)
        if item is None:return
        if not item.isSelected():
            self.results.clearSelection()
            item.setSelected(True)
        frame=self.parentWidget()
        while frame is not None and not isinstance(frame,FilemanagerWindow):
            frame=frame.parentWidget()
        if frame is not None:
            menu=frame.context_menu(True)
            menu.popup(self.results.viewport().mapToGlobal(point))
    def context(self,view,point):
        index=view.indexAt(point)
        selection=self.icons.selectionModel()
        if not index.isValid():
            selection.clear()
        elif not selection.isSelected(index):
            flags=QItemSelectionModel.SelectionFlag
            selection.setCurrentIndex(index,flags.ClearAndSelect | flags.Rows)
        frame=self.parentWidget()
        while not isinstance(frame,FilemanagerWindow):
            frame=frame.parentWidget()
        menu=frame.context_menu(index.isValid())
        menu.popup(view.viewport().mapToGlobal(point))
class FilemanagerWindow(WindowsFrame):
    icon_name= "folder"
    def __init__(self,folder=None):
        super().__init__(i18n_text("File manager"))
        self.mode= "icons"
        self.tabs=CoubicalsTabs(new_label="New tab")
        self.tabs.newRequested.connect(self.new_tab)
        self.pathbar=FilemanagerPathbar()
        self.sidebar=FilemanagerSidebar()
        self.tabs.tabCloseRequested.connect(self.close_tab)
        self.tabs.currentChanged.connect(lambda index:self.sync())
        self.set_work(self.build_splitter())
        self.build_actions()
        self.build_navigation()
        self.resize(760,480)
        self.add_tab(folder or Path.home())
    def showEvent(self,event):
        super().showEvent(event)
        QTimer.singleShot(0,self.order_favourites_menu)
    def order_favourites_menu(self):
        if sip.isdeleted(self):
            return
        from i18n import i18n_text as common_text
        actions=self.menu_bar.actions()
        labels=lambda key:{key,i18n_text(key),common_text(key)}
        favourite=next((a for a in actions if a.text().replace("&","") in labels("Favourites")),None)
        help_action=next((a for a in actions if a.text().replace("&","") in labels("Help")),None)
        if favourite is not None and help_action is not None and actions.index(favourite)!=actions.index(help_action)-1:
            self.menu_bar.removeAction(favourite)
            self.menu_bar.insertAction(help_action,favourite)
    def build_splitter(self):
        splitter=QSplitter(Qt.Orientation.Horizontal)
        splitter.addWidget(self.sidebar)
        splitter.addWidget(self.tabs)
        splitter.setStretchFactor(1,1)
        splitter.setCollapsible(0,False)
        splitter.setSizes([160,600])
        self.splitter=splitter
        self.sidebar_width=160
        return splitter
    def build_navigation(self):
        self.tool_bar.setMovable(False)
        for icon,callback in (
            ("SP_ArrowBack",lambda:self.tab().back()),
            ("SP_ArrowForward",lambda:self.tab().forward()),
            ("SP_ArrowUp",lambda:self.tab().up()),
            ("SP_DirHomeIcon",lambda:self.tab().home()),
        ):
            action=self.tool_bar.addAction(
                filemanager_standard_icon(icon), ""
            )
            action.triggered.connect(
                lambda checked=False,run=callback:run()
            )
        self.tool_bar.addWidget(self.pathbar)
        self.tool_bar.addAction(i18n_text('Path'),self.pathbar.edit)
        self.pathbar.chosen.connect(self.go_folder)
        self.sidebar.chosen.connect(self.go_folder)
        shortcut=QShortcut(QKeySequence("Ctrl+L"),self)
        shortcut.setContext(
            Qt.ShortcutContext.WidgetWithChildrenShortcut
        )
        shortcut.activated.connect(self.pathbar.edit)
        self.sync()
    def go_folder(self,folder):
        self.tab().enter(folder)
        self.tab().view().setFocus()
    def build_actions(self):
        for name,callback in (
            ("New tab",self.new_tab),
            ("New window",self.new_window),
            ("New folder",self.new_folder),
            ("Search",self.search),
            ("Close",self.close_current),
            ("Print",self.print_listing),
            ("Exit",self.close_window),
        ):
            action=self.add_action("File",name,callback)
            if name == "New tab":
                action.setShortcut(QKeySequence("Ctrl+T"))
        self.build_edit_actions()
        self.build_view_actions()
        shortcuts_bind(self, "Delete",self.delete)
        shortcuts_bind(self, "Rename",self.rename)
        for label,direction,key in (
            ("Next tab",1, "Ctrl+Tab"),
            ("Previous tab",-1, "Ctrl+Shift+Tab"),
        ):
            action=self.add_action("View",label,lambda step=direction:self.tabs.step(step))
            action.setShortcut(QKeySequence(key))
            action.setShortcutContext(Qt.ShortcutContext.WidgetWithChildrenShortcut)
    def build_edit_actions(self):
        history=filemanager_history()
        for name,callback in (
            ("Copy",self.copy),
            ("Cut",self.cut),
            ("Paste",self.paste),
            ("Undo",history.undo),
            ("Redo",history.redo),
        ):
            self.add_action("Edit",name,callback)
    def build_view_actions(self):
        for name,callback in (
            ("Zoom ++",lambda:icons_step(1)),
            ("Zoom --",lambda:icons_step(-1)),
            ("Zoom reset",lambda:icons_set_size(48)),
            ("Icon view",lambda:self.set_mode("icons")),
            ("Details view",lambda:self.set_mode("details")),
            ("Compact view",lambda:self.set_mode("compact")),
        ):
            self.add_action("View",name,callback)
        self.sidebar_action=self.add_action("View","Sidebar",self.toggle_sidebar)
        self.sidebar_action.setCheckable(True)
        self.sidebar_action.setChecked(True)
    def toggle_sidebar(self):
        if self.sidebar.isHidden():
            self.sidebar.show()
            available=max(self.splitter.width(),self.sidebar_width+1)
            self.splitter.setSizes([self.sidebar_width,max(1,available-self.sidebar_width)])
        else:
            size=self.splitter.sizes()[0]
            if size>0:self.sidebar_width=size
            self.sidebar.hide()
        self.sidebar_action.setChecked(not self.sidebar.isHidden())
    def tab(self):
        return self.tabs.currentWidget()
    def add_tab(self,folder):
        tab=FilemanagerTab(folder,self.mode)
        tab.moved.connect(self.sync)
        tab.status.connect(
            lambda text,tab=tab:self.show_status(tab,text)
        )
        self.tabs.setCurrentIndex(self.tabs.addTab(tab, ""))
        self.sync()
    def show_status(self,tab,text):
        if tab is self.tab():
            self.status_bar.showMessage(text)
    def sync(self):
        for index in range(self.tabs.count()):
            folder=self.tabs.widget(index).folder
            self.tabs.setTabText(index,filemanager_folder_name(folder))
        tab=self.tab()
        if tab is None:
            return
        self.file_path=tab.folder
        self.set_title(filemanager_folder_name(tab.folder))
        self.pathbar.show_folder(tab.folder)
        self.sidebar.mark(tab.folder)
        tab.report()
    def new_tab(self):
        self.add_tab(self.tab().folder)
    def new_window(self):
        filemanager_launch(self.tab().folder)
    def close_tab(self,index):
        if self.tabs.count() == 1:
            self.close_window()
            return
        tab=self.tabs.widget(index)
        tab.stop_search()
        self.tabs.removeTab(index)
        tab.deleteLater()
    def close_current(self):
        self.close_tab(self.tabs.currentIndex())
    def set_mode(self,mode):
        self.mode=mode
        self.tab().set_mode(mode)
    def ask(self,title,initial,callback):
        def done(text):
            if text:
                callback(text)
        DialogsInput(
            self,i18n_text(title),initial=initial
        ).launch(done)
    def create(self,title,operation):
        folder=self.tab().folder
        self.ask(
            title,
            i18n_text(title),
            lambda name:filemanager_created(
                filemanager_attempt(operation,folder,name)
            ),
        )
    def new_folder(self):
        self.create("New folder",folders_create)
    def new_file(self):
        self.create("New file",files_create)
    def search(self):
        tab=self.tab()
        self.ask("Search", "",tab.search)
    def copy(self,cut=False):
        paths=self.tab().selected()
        if paths:
            shortcuts_put_paths(paths,cut)
    def cut(self):
        self.copy(True)
    def paste(self):
        names,cut=shortcuts_take_paths()
        operation=folders_move if cut else folders_copy
        filemanager_apply(
            operation,
            [Path(name) for name in names],
            self.tab().folder,
        )
        if cut:
            QApplication.clipboard().clear()
    def can_trash_selection(self):
        tab=self.tab()
        if tab is None or filemanager_inside_trash(tab.folder):
            return False
        paths=tab.selected()
        return bool(paths) and all(not filemanager_inside_trash(path) for path in paths)
    def delete(self):
        if self.can_trash_selection():
            filemanager_apply(filemanager_trash,self.tab().selected())
    def rename(self):
        paths=self.tab().selected()
        if len(paths) != 1:
            return
        def apply(name):
            target=filemanager_attempt(
                folders_rename,paths[0],name
            )
            if target is not None and target != paths[0]:
                filemanager_history().record(
                    [[paths[0],target,None]]
                )
        self.ask("Rename",paths[0].name,apply)
    def open_selected(self):
        paths=self.tab().selected()
        if len(paths) == 1 and paths[0].is_dir():
            self.tab().enter(paths[0])
            return
        for path in paths:
            filemanager_open(path)
    def open_terminal(self):
        menu_launch("terminal",self.tab().folder)
    def open_with(self,route,paths):
        valid=[]
        for path in paths:
            try:
                if path.is_file() or path.is_dir():
                    valid.append(path)
            except OSError as error:
                log_warning(i18n_text("File manager"),str(error))
        if not valid:
            return
        if route == "media/player" and len(valid) > 1:
            window=menu_launch(route)
            if window is not None:
                window.open_dropped(valid)
            return
        for path in valid:
            menu_launch(route,path)
    def open_with_menu(self,menu,paths):
        submenu=menu.addMenu(i18n_text("Open with"))
        entries=filemanager_open_with_entries(paths)
        available=False
        for route,label,icon in entries:
            action=submenu.addAction(menu_blue_icon(icon),i18n_text(label))
            action.setProperty("coubicalsColorFileIcon",True)
            enabled=menu_available(route)
            action.setEnabled(enabled)
            available |= enabled
            action.triggered.connect(
                lambda checked=False,app=route,selected=paths:
                self.open_with(app,selected))
        submenu.setEnabled(available)
    def add_to_archive(self,paths):
        paths=tuple(Path(path) for path in paths)
        if not paths or not all(path.is_file() for path in paths):
            return
        window=menu_launch("utility/archive")
        if window is not None:
            window.add_paths(paths)
            window.save_as()
    def context_menu(self,on_item):
        menu=QMenu(self)
        menu.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        if on_item:
            paths=tuple(self.tab().selected())
            entries=[
                ("Open",self.open_selected),
                ("Cut",self.cut),
                ("Copy",self.copy),
                ("Rename",self.rename),
            ]
            if paths and all(path.is_file() for path in paths) and menu_available("utility/archive"):
                entries.append(("Add to ZIP archive",lambda selected=paths:self.add_to_archive(selected)))
            if self.can_trash_selection():
                entries.append(("Delete",self.delete))
        else:
            entries=[
                ("New folder",self.new_folder),
                ("New file",self.new_file),
                ("Paste",self.paste),
            ]
            if menu_available("terminal"):
                entries.append(
                    ("Open terminal here",self.open_terminal)
                )
        for name,callback in entries:
            action=menu.addAction(i18n_text(name))
            action.triggered.connect(
                lambda checked=False,run=callback:run()
            )
            if name == "Open":
                self.open_with_menu(menu,tuple(self.tab().selected()))
        if on_item:
            from ui.fileactions import fileaction_default_entry,fileaction_order
            fileaction_default_entry(menu,self,paths)
            fileaction_order(menu,i18n_text)
        return menu
    def print_listing(self):
        folder=self.tab().folder
        names=filemanager_attempt(os.listdir,folder)
        if names is None:
            return
        document=QTextDocument()
        document.setPlainText(
            "\n".join([str(folder), ""] + sorted(names))
        )
        dialogs_print(self,document.print)
def filemanager_launch(path=None):
    folder=Path(path) if path else Path.home()
    return windows_manager().open(FilemanagerWindow(folder))
files_register("folder",filemanager_launch)
