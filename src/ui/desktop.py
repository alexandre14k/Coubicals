import json
import os
from pathlib import Path
from PyQt6.QtCore import QFileSystemWatcher,QMimeData,QPoint
from PyQt6.QtCore import QRect,Qt,QTimer,QUrl
from PyQt6.QtGui import QColor,QDrag,QKeySequence,QPainter
from PyQt6.QtWidgets import QApplication,QMenu
from background import BackgroundWidget
from dialogs import DialogsInput
from files import files_create,files_open
from folders import (
    folders_copy,
    folders_create,
    folders_desktop_dir,
    folders_list,
    folders_move,
    folders_rename,
)
from i18n import i18n_text
from icons import icons_get,icons_notifier,icons_size,icons_step
from iconstyle import coubicals_icon
from log import log_warning
from session import session_get,session_set
from shortcuts import (
    shortcuts_put_paths,
    shortcuts_sequence,
    shortcuts_take_paths,
)
from themes import themes_accent
from trash import trash_dir,trash_holds,trash_label,trash_put_all
from windows import windows_manager
from ui.dropfeedback import drop_folder_valid,drop_paint,drop_paths
from ui.annotation import DesktopAnnotations,DesktopShortcutOverlay
def desktop_load_positions():
    try:
        data=json.loads(session_get("desktop_positions") or "{}")
        return {
            name:(int(cell[0]),int(cell[1]))
            for name,cell in data.items()
        }
    except (ValueError,TypeError,AttributeError,IndexError):
        return {}
def desktop_store_positions(positions):
    session_set("desktop_positions",json.dumps(positions))
def desktop_attempt(operation,*args):
    try:
        return operation(*args)
    except (OSError,ValueError) as error:
        log_warning(i18n_text("Desktop"),str(error))
        return None
def desktop_entry_state(entry):
    try:
        info=entry.stat()
    except OSError:
        return (entry.name,0,0,0)
    return (entry.name,info.st_mode,info.st_size,info.st_mtime_ns)
def desktop_snapshot(folder):
    try:
        with os.scandir(folder) as entries:
            return sorted(
                desktop_entry_state(entry) for entry in entries
                if not entry.name.startswith(".")
            )
    except OSError:
        return None
DESKTOP_ARRANGEMENTS={
    "vertical-left-top": "Vertical left top",
    "vertical-right-top": "Vertical right top",
    "horizontal-left-top": "Horizontal left top",
    "horizontal-right-top": "Horizontal right top",
    "horizontal-left-bottom": "Horizontal left bottom",
    "horizontal-right-bottom": "Horizontal right bottom",
    "vertical-left-bottom": "Vertical bottom left",
    "vertical-right-bottom": "Vertical bottom right",
}
def desktop_grid(columns,rows,mode):
    direction,side,height=mode.split("-")
    xs=range(columns) if side == "left" else range(columns - 1,-1,-1)
    ys=range(rows) if height == "top" else range(rows - 1,-1,-1)
    if direction == "vertical":
        return [(x,y) for x in xs for y in ys]
    return [(x,y) for y in ys for x in xs]
def desktop_clipboard_paths(folder):
    names,cut=shortcuts_take_paths()
    paths=[]
    for name in names:
        if not name:
            continue
        path=Path(name)
        if path.is_absolute() and drop_folder_valid(folder,[path]):
            paths.append(path)
    return paths,cut
class Desktop(BackgroundWidget):
    def __init__(self,folder=None,parent=None):
        super().__init__(parent)
        self.folder=folder or folders_desktop_dir()
        self.trash=trash_dir()
        self.positions=desktop_load_positions()
        self.cells={}
        self.selected=set()
        self.drop_target=None
        self.arrangement=session_get("desktop_arrangement") or "vertical-left-top"
        if self.arrangement not in DESKTOP_ARRANGEMENTS:
            self.arrangement= "vertical-left-top"
        self.press=None
        self.band=None
        self.band_base=set()
        self.setMouseTracking(True)
        self.setAcceptDrops(True)
        self.setFocusPolicy(Qt.FocusPolicy.ClickFocus)
        self.annotations=DesktopAnnotations(self)
        self.shortcut_overlay=DesktopShortcutOverlay(self)
        self.shortcut_overlay.set_enabled(session_get("desktop_show_shortcuts") == "1")
        self.watcher=QFileSystemWatcher([str(self.folder)],self)
        self.watcher.directoryChanged.connect(self.refresh)
        self.snapshot=None
        self.timer=QTimer(self)
        self.timer.timeout.connect(self.poll)
        self.timer.start(1000)
        icons_notifier().changed.connect(self.refresh)
        self.refresh()
    def cell_width(self):
        return icons_size() + 56
    def cell_height(self):
        return icons_size() + 44
    def rows(self):
        return max(self.height() // self.cell_height(),1)
    def columns(self):
        return max(self.width() // self.cell_width(),1)
    def cell_rect(self,cell):
        width,height=self.cell_width(),self.cell_height()
        return QRect(
            cell[0] * width,cell[1] * height,width,height
        )
    def cell_at(self,point):
        return (
            max(point.x() // self.cell_width(),0),
            max(point.y() // self.cell_height(),0),
        )
    def fits(self,cell):
        return (
            0 <= cell[0] < self.columns()
            and 0 <= cell[1] < self.rows()
        )
    def free_cell(self,used,near=None):
        rows=self.rows()
        every=[
            cell for cell in desktop_grid(self.columns(),rows,self.arrangement)
            if cell not in used
        ]
        if every and near is None:
            return every[0]
        if every:
            return min(
                every,
                key=lambda cell:(
                    abs(cell[0] - near[0]) + abs(cell[1] - near[1]),
                    cell,
                ),
            )
        column=self.columns()
        while True:
            for row in range(rows):
                if (column,row) not in used:
                    return (column,row)
            column += 1
    def entries(self):
        return desktop_attempt(folders_list,self.folder) or []
    def watch(self):
        folder=str(self.folder)
        if folder not in self.watcher.directories():
            if self.folder.is_dir():
                self.watcher.addPath(folder)
    def poll(self):
        if desktop_snapshot(self.folder) != self.snapshot:
            self.refresh()
    def refresh(self,*ignored):
        self.watch()
        self.snapshot=desktop_snapshot(self.folder)
        items=self.entries()
        first=desktop_grid(self.columns(),self.rows(),self.arrangement)[0]
        self.cells={self.trash:first}
        used={first}
        waiting=[]
        for path in items:
            cell=self.positions.get(path.name)
            if cell and cell not in used and self.fits(cell):
                self.cells[path]=cell
                used.add(cell)
            else:
                waiting.append(path)
        for path in waiting:
            cell=self.free_cell(used)
            self.cells[path]=cell
            used.add(cell)
        self.selected &= set(self.cells)
        if self.drop_target not in self.cells:
            self.drop_target=None
        self.update()
    def item_at(self,point):
        cell=self.cell_at(point)
        for path,position in self.cells.items():
            if position == cell:
                area=self.cell_rect(cell).adjusted(4,2,-4,-2)
                return path if area.contains(point) else None
        return None
    def label(self,path):
        return trash_label() if path == self.trash else path.name
    def icon(self,path):
        if path == self.trash:
            return icons_get("trash")
        return icons_get("folder" if path.is_dir() else "file")
    def paintEvent(self,event):
        super().paintEvent(event)
        painter=QPainter(self)
        try:
            for path,cell in self.cells.items():
                self.paint_item(painter,path,self.cell_rect(cell))
            if self.band is not None:
                fill=QColor(themes_accent())
                painter.setPen(fill)
                fill.setAlpha(80)
                painter.setBrush(fill)
                painter.drawRect(self.band)
        finally:
            painter.end()
    def paint_item(self,painter,path,rect):
        inner=rect.adjusted(4,2,-4,-2)
        if path in self.selected:
            painter.fillRect(inner,QColor(themes_accent()))
        size=icons_size()
        place=QRect(
            rect.x() + (rect.width() - size) // 2,
            rect.y() + 6,
            size,
            size,
        )
        self.icon(path).paint(painter,place)
        text_rect=inner.adjusted(2,size + 8,-2,0)
        text=painter.fontMetrics().elidedText(
            self.label(path),
            Qt.TextElideMode.ElideMiddle,
            text_rect.width(),
        )
        flags=(
            Qt.AlignmentFlag.AlignHCenter
            | Qt.AlignmentFlag.AlignTop
        )
        painter.setPen(QColor("#000000"))
        painter.drawText(text_rect.translated(1,1),flags,text)
        painter.setPen(QColor("#ffffff"))
        painter.drawText(text_rect,flags,text)
        if path == self.drop_target:
            drop_paint(painter,inner)
    def movable(self):
        return [
            path for path in self.cells
            if path in self.selected and not trash_holds(path)
        ]
    def mousePressEvent(self,event):
        point=event.position().toPoint()
        if self.childAt(point) is not None:
            return
        self.setFocus()
        path=self.item_at(point)
        control=bool(
            event.modifiers() & Qt.KeyboardModifier.ControlModifier
        )
        left=event.button() == Qt.MouseButton.LeftButton
        if path is None:
            if not control:
                self.selected.clear()
            if left:
                self.press=point
                self.band=QRect(point,point)
                self.band_base=set(self.selected)
        elif control and left:
            self.selected ^= {path}
        elif path not in self.selected:
            self.selected={path}
        if path is not None and left:
            self.press=point
        self.update()
    def mouseMoveEvent(self,event):
        point=event.position().toPoint()
        if self.band is not None:
            self.stretch_band(point)
            return
        if not event.buttons() & Qt.MouseButton.LeftButton:
            self.hover(point)
            return
        if self.press is None:
            return
        distance=(point - self.press).manhattanLength()
        if distance >= QApplication.startDragDistance():
            self.start_drag()
    def stretch_band(self,point):
        self.band=QRect(self.press,point).normalized()
        touched={
            path for path,cell in self.cells.items()
            if self.band.intersects(
                self.cell_rect(cell).adjusted(8,6,-8,-6)
            )
        }
        self.selected=self.band_base | touched
        self.update()
    def hover(self,point):
        path=self.item_at(point)
        if path is None or path == self.trash:
            self.unsetCursor()
        else:
            self.setCursor(Qt.CursorShape.OpenHandCursor)
    def mouseReleaseEvent(self,event):
        self.press=None
        self.band=None
        self.update()
    def mouseDoubleClickEvent(self,event):
        point=event.position().toPoint()
        if self.childAt(point) is not None:
            return
        path=self.item_at(point)
        if path is not None:
            self.press=None
            files_open(path)
    def start_drag(self):
        paths=self.movable()
        origin=self.item_at(self.press)
        self.press=None
        if not paths or origin not in paths:
            return
        data=QMimeData()
        data.setUrls(
            [QUrl.fromLocalFile(str(path)) for path in paths]
        )
        drag=QDrag(self)
        drag.setMimeData(data)
        drag.setPixmap(self.icon(origin).pixmap(icons_size()))
        self.drag_origin=self.cells[origin]
        QApplication.setOverrideCursor(
            Qt.CursorShape.ClosedHandCursor
        )
        try:
            drag.exec(
                Qt.DropAction.MoveAction | Qt.DropAction.CopyAction,
                Qt.DropAction.MoveAction,
            )
        finally:
            QApplication.restoreOverrideCursor()
            self.set_drop_target(None)
        self.refresh()
    def accepts(self,event):
        point=event.position().toPoint()
        return (
            event.mimeData().hasUrls()
            and self.childAt(point) is None
        )
    def set_drop_target(self,target):
        if target != self.drop_target:
            self.drop_target=target
            self.update()
    def dragEnterEvent(self,event):
        if drop_paths(event.mimeData()):
            event.acceptProposedAction()
        else:
            event.ignore()
    def dragMoveEvent(self,event):
        paths=drop_paths(event.mimeData())
        if self.accepts(event) and paths:
            target=self.item_at(event.position().toPoint())
            if target == self.trash:
                paths=[path for path in paths if not trash_holds(path)]
            self.set_drop_target(
                target if drop_folder_valid(target,paths) else None
            )
            event.acceptProposedAction()
        else:
            self.set_drop_target(None)
            event.ignore()
    def dragLeaveEvent(self,event):
        self.set_drop_target(None)
        super().dragLeaveEvent(event)
    def dropEvent(self,event):
        self.set_drop_target(None)
        if not self.accepts(event) or not drop_paths(event.mimeData()):
            event.ignore()
            return
        point=event.position().toPoint()
        paths=[
            type(self.folder)(url.toLocalFile())
            for url in event.mimeData().urls()
            if url.isLocalFile()
        ]
        target=self.item_at(point)
        copy=event.dropAction() == Qt.DropAction.CopyAction
        event.acceptProposedAction()
        if target == self.trash:
            trash_put_all(
                [path for path in paths if not trash_holds(path)]
            )
        elif (
            target is not None
            and target.is_dir()
            and target not in paths
        ):
            self.transfer(paths,target,copy)
        elif event.source() is self and not copy:
            self.rearrange(paths,self.cell_at(point))
        else:
            self.receive(paths,self.cell_at(point),copy)
        self.refresh()
    def transfer(self,paths,folder,copy):
        operation=folders_copy if copy else folders_move
        results=[
            desktop_attempt(operation,path,folder)
            for path in paths
        ]
        return [path for path in results if path is not None]
    def rearrange(self,paths,cell):
        shift=(
            cell[0] - self.drag_origin[0],
            cell[1] - self.drag_origin[1],
        )
        used={
            position for path,position in self.cells.items()
            if path not in paths
        }
        for path in paths:
            old=self.cells[path]
            new=(old[0] + shift[0],old[1] + shift[1])
            if new in used or not self.fits(new):
                new=self.free_cell(used,new)
            used.add(new)
            self.positions[path.name]=new
        self.remember()
    def receive(self,paths,cell,copy):
        used=set(self.cells.values())
        for path in self.transfer(paths,self.folder,copy):
            new=self.free_cell(used,cell)
            used.add(new)
            self.positions[path.name]=new
        self.remember()
    def remember(self):
        for path,cell in self.cells.items():
            if path != self.trash:
                self.positions.setdefault(path.name,cell)
        desktop_store_positions(self.positions)
    def create_item(self,title,operation):
        def done(name):
            if name:
                desktop_attempt(operation,self.folder,name)
                self.refresh()
        DialogsInput(
            self,i18n_text(title),initial=i18n_text(title)
        ).launch(done)
    def new_folder(self):
        self.create_item("New folder",folders_create)
    def new_file(self):
        self.create_item("New file",files_create)
    def rename_selected(self):
        paths=self.movable()
        if len(paths) != 1:
            return
        path=paths[0]
        def done(name):
            if not name or name == path.name:
                return
            if desktop_attempt(folders_rename,path,name):
                self.positions[name]=self.cells.get(path,(0,1))
                self.positions.pop(path.name,None)
                desktop_store_positions(self.positions)
            self.refresh()
        DialogsInput(
            self,i18n_text("Rename"),initial=path.name
        ).launch(done)
    def open_selected(self):
        for path in [p for p in self.cells if p in self.selected]:
            files_open(path)
    def delete_selected(self):
        trash_put_all(self.movable())
        self.refresh()
    def copy_selected(self,cut=False):
        paths=self.movable()
        if paths:
            shortcuts_put_paths(paths,cut)
    def cut_selected(self):
        self.copy_selected(True)
    def can_paste(self):
        paths,_=desktop_clipboard_paths(self.folder)
        return bool(paths)
    def paste(self):
        paths,cut=desktop_clipboard_paths(self.folder)
        if not paths:
            return
        self.transfer(paths,self.folder,not cut)
        if cut:
            QApplication.clipboard().clear()
        self.refresh()
    def select_all(self):
        self.selected=set(self.cells)
        self.update()
    def key_actions(self):
        return {
            "Copy":self.copy_selected,
            "Cut":self.cut_selected,
            "Paste":self.paste,
            "Delete":self.delete_selected,
            "Rename":self.rename_selected,
            "Select all":self.select_all,
        }
    def keyPressEvent(self,event):
        if not self.hasFocus():
            event.ignore()
            return
        if event.modifiers() & Qt.KeyboardModifier.ControlModifier:
            if event.key() in (Qt.Key.Key_Equal,Qt.Key.Key_Plus):
                icons_step(1)
                return
            if event.key() == Qt.Key.Key_Minus:
                icons_step(-1)
                return
        if event.key() in (Qt.Key.Key_Return,Qt.Key.Key_Enter):
            self.open_selected()
            return
        pressed=QKeySequence(event.keyCombination())
        for name,action in self.key_actions().items():
            if pressed == shortcuts_sequence(name):
                action()
                return
        event.ignore()
    def wheelEvent(self,event):
        control=Qt.KeyboardModifier.ControlModifier
        point=event.position().toPoint()
        delta=event.angleDelta().y()
        if (
            event.modifiers() & control
            and delta
            and self.childAt(point) is None
        ):
            icons_step(1 if delta > 0 else -1)
    def contextMenuEvent(self,event):
        point=event.pos()
        if self.childAt(point) is not None:
            return
        self.press=None
        self.band=None
        self.update()
        self.popup_context(event.globalPos(),point)
    def popup_context(self,position,point):
        if point is None:
            point=self.mapFromGlobal(position)
        menu=self.context_menu(point)
        self._context=menu
        menu.aboutToHide.connect(menu.deleteLater)
        menu.popup(position)
    def set_annotation(self,checked):
        self.press=None
        self.band=None
        self.annotations.set_enabled(checked)
        self.update()
    def set_shortcut_subtitles(self,checked):
        session_set("desktop_show_shortcuts", "1" if checked else "0")
        self.shortcut_overlay.set_enabled(checked)
    def launch_app(self,module,path=None):
        from menu import menu_launch
        return menu_launch(module,path)
    def arrange_items(self,mode):
        if mode not in DESKTOP_ARRANGEMENTS:
            return
        self.arrangement=mode
        session_set("desktop_arrangement",mode)
        first=desktop_grid(self.columns(),self.rows(),mode)[0]
        used={first}
        self.positions={}
        for path in self.entries():
            cell=self.free_cell(used)
            used.add(cell)
            self.positions[path.name]=cell
        desktop_store_positions(self.positions)
        self.refresh()
    def cascade_windows(self):
        manager=windows_manager()
        if manager is None or not manager.windows:
            return
        frames=list(manager.windows)
        for frame in frames:
            if getattr(frame, "maximized",False):
                frame.toggle_maximize()
            frame.set_shaded(True)
            frame.show()
        area=manager.host.rect()
        margin,gap=6,3
        height=max(frame.height() for frame in frames)
        width=max(frame.width() for frame in frames)
        rows=max(1,(area.height() - 2 * margin + gap) // (height + gap))
        columns=max(1,(area.width() - 2 * margin + gap) // (width + gap))
        columns=min(columns,max(1,(len(frames) + rows - 1) // rows))
        rows=max(rows,(len(frames) + columns - 1) // columns)
        step=min(height + gap,max(1,(area.height() - 2 * margin - height)
                                    // max(1,rows - 1)))
        for index,frame in enumerate(frames):
            column,row=divmod(index,rows)
            x=margin + column * (width + gap)
            y=margin + row * step
            frame.move(x,y)
            frame.raise_()
        manager.activate(frames[-1])
        manager.changed.emit()
    def arrangement_menu(self,menu):
        submenu=menu.addMenu(i18n_text("Arrange items"))
        for mode,label in DESKTOP_ARRANGEMENTS.items():
            action=submenu.addAction(i18n_text(label))
            action.setCheckable(True)
            action.setChecked(mode == self.arrangement)
            action.triggered.connect(
                lambda checked=False,value=mode:self.arrange_items(value)
            )
    def context_menu(self,point):
        from menu import menu_available
        menu=QMenu(self)
        path=self.item_at(point) if point is not None else None
        if path is None:
            entries=[
                ("New folder",self.new_folder,True),
                ("New file",self.new_file,True),
                ("Paste",self.paste,self.can_paste()),
                ("Screenshot",
                 lambda:self.launch_app("screenshot"),
                 menu_available("screenshot")),
                ("Settings",
                 lambda:self.launch_app("settings"),
                 menu_available("settings")),
                ("Terminal",
                 lambda:self.launch_app("terminal",self.folder),
                 menu_available("terminal")),
            ]
        elif trash_holds(path):
            self.selected={path}
            entries=[("Open",self.open_selected,True)]
        else:
            if path not in self.selected:
                self.selected={path}
            entries=[
                ("Open",self.open_selected,True),
                ("Cut",self.cut_selected,True),
                ("Copy",self.copy_selected,True),
                ("Rename",self.rename_selected,True),
                ("Delete",self.delete_selected,True),
            ]
        self.update()
        for name,callback,enabled in entries:
            action=menu.addAction(i18n_text(name))
            action.setEnabled(enabled)
            action.triggered.connect(
                lambda checked=False,run=callback:run()
            )
            if name == "Paste":
                menu.aboutToShow.connect(
                    lambda item=action:item.setEnabled(self.can_paste())
                )
        if path is None:
            menu.addSeparator()
            self.arrangement_menu(menu)
            cascade=menu.addAction(i18n_text("Cascade windows"))
            manager=windows_manager()
            cascade.setEnabled(bool(manager and manager.windows))
            cascade.triggered.connect(lambda checked=False:self.cascade_windows())
        menu.addSeparator()
        annotate=menu.addAction(i18n_text("Annotate"))
        annotate.setCheckable(True)
        annotate.setChecked(self.annotations.enabled)
        annotate.toggled.connect(self.set_annotation)
        clear=menu.addAction(i18n_text("Clear annotations"))
        clear.setEnabled(bool(self.annotations.strokes))
        clear.triggered.connect(lambda checked=False:self.annotations.clear())
        shortcuts=menu.addAction(i18n_text("Show shortcuts"))
        shortcuts.setCheckable(True)
        shortcuts.setChecked(self.shortcut_overlay.enabled)
        shortcuts.toggled.connect(self.set_shortcut_subtitles)
        return menu
    def resizeEvent(self,event):
        super().resizeEvent(event)
        self.refresh()
        if hasattr(self, "annotations"):
            self.annotations.setGeometry(self.rect())
        if hasattr(self, "shortcut_overlay"):
            self.shortcut_overlay.raise_label()
def desktop_setup(window):
    desktop=Desktop()
    window.set_desktop(desktop)
    icon=coubicals_icon()
    if not icon.isNull():
        QApplication.setWindowIcon(icon)
        window.setWindowIcon(icon)
    windows_manager(desktop)
    return desktop
