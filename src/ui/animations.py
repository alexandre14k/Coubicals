from pathlib import Path
from PyQt6 import sip
from PyQt6.QtCore import QParallelAnimationGroup,QPersistentModelIndex
from PyQt6.QtCore import QPoint,QPropertyAnimation,QRect,Qt,QTimer
from PyQt6.QtGui import QColor,QIcon,QPainter,QPolygon
from PyQt6.QtWidgets import (
    QApplication,
    QGraphicsOpacityEffect,
    QLabel,
    QStyle,
    QWidget,
)
from desktop import Desktop
from dialogs import DialogsBase
from filemanager import FilemanagerModel
from mouse import mouse_apply
from session import session_get,session_set
from trash import trash_dir
from windows import WindowsFrame,WindowsManager
def animations_enabled():
    if not hasattr(animations_enabled, "current"):
        animations_enabled.current=session_get("window_animations") != "0"
    return animations_enabled.current
def animations_set_enabled(enabled):
    enabled=bool(enabled)
    if enabled == animations_enabled():
        return
    animations_enabled.current=enabled
    session_set("window_animations", "1" if enabled else "0")
    if not enabled:
        for finish in tuple(animations_ghost.active):
            finish()
        for widget in QApplication.allWidgets():
            if isinstance(widget,WindowsFrame):
                widget.animation_minimized=False
            if isinstance(widget,Desktop):
                animations_reset(widget)
                widget.update()
        for owner,redraw in tuple(animations_flash.active.items()):
            if not sip.isdeleted(owner):
                animations_reset(owner)
                redraw()
        animations_flash.active.clear()
def animations_wrap(owner,name,hook):
    original=getattr(owner,name)
    def animations_method(self,*args):
        return hook(original,self,*args)
    setattr(owner,name,animations_method)
def animations_target(frame,root):
    for widget in root.findChildren(QWidget):
        if type(widget).__name__ == "Tasklist":
            button=widget.buttons.get(frame)
            if button is not None and button.isVisible():
                corner=button.mapToGlobal(QPoint(0,0))
                return QRect(root.mapFromGlobal(corner),button.size())
        if type(widget).__name__ == "TaskLabels" and widget.isVisible():
            center=root.mapFromGlobal(widget.mapToGlobal(widget.rect().center()))
            return QRect(center.x()-20,center.y()-15,40,30)
    return QRect(root.width() // 2,root.height() - 30,40,30)
def animations_area(frame,root):
    corner=frame.mapToGlobal(QPoint(0,0))
    return QRect(root.mapFromGlobal(corner),frame.size())
def animations_property(target,name,start,end,parent):
    animation=QPropertyAnimation(target,name,parent)
    animation.setDuration(220)
    animation.setStartValue(start)
    animation.setEndValue(end)
    return animation
def animations_ghost(root,pixmap,start,end,fade,done):
    ghost=QLabel(root)
    ghost.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
    ghost.setScaledContents(True)
    ghost.setPixmap(pixmap)
    ghost.setGeometry(start)
    effect=QGraphicsOpacityEffect(ghost)
    ghost.setGraphicsEffect(effect)
    group=QParallelAnimationGroup(ghost)
    group.addAnimation(
        animations_property(ghost, b"geometry",start,end,group)
    )
    group.addAnimation(
        animations_property(effect, b"opacity",*fade,group)
    )
    def finish(*args):
        if finish not in animations_ghost.active:
            return
        animations_ghost.active.discard(finish)
        if not sip.isdeleted(group):
            group.stop()
        try:
            done()
        finally:
            if not sip.isdeleted(ghost):
                ghost.hide()
                ghost.deleteLater()
    animations_ghost.active.add(finish)
    group.finished.connect(finish)
    ghost.destroyed.connect(finish)
    ghost.show()
    ghost.raise_()
    group.start()
animations_ghost.active=set()
def animations_opacity(frame,value):
    if sip.isdeleted(frame):
        return None
    if value is None:
        frame.setGraphicsEffect(None)
        return None
    effect=QGraphicsOpacityEffect(frame)
    effect.setOpacity(value)
    frame.setGraphicsEffect(effect)
    return effect
def animations_minimize(original,manager,frame):
    if not animations_enabled():
        frame.animation_minimized=False
        return original(manager,frame)
    root=manager.host.window()
    pixmap=frame.grab()
    start=animations_area(frame,root)
    original(manager,frame)
    frame.animation_minimized=True
    end=animations_target(frame,root)
    animations_ghost(
        root,pixmap,start,end,(1.0,0.2),lambda:None
    )
def animations_activate(original,manager,frame):
    restoring=getattr(frame, "animation_minimized",False)
    original(manager,frame)
    frame.animation_minimized=False
    if not restoring or not animations_enabled():
        return
    root=manager.host.window()
    pixmap=frame.grab()
    start=animations_target(frame,root)
    end=animations_area(frame,root)
    effect=animations_opacity(frame,0.0)
    def done():
        if not sip.isdeleted(frame) and frame.graphicsEffect() is effect:
            animations_opacity(frame,None)
    animations_ghost(root,pixmap,start,end,(0.2,1.0),done)
def animations_center_size(smoke):
    layout=smoke.layout()
    if layout.count() > 1:
        layout.takeAt(1)
    layout.setAlignment(
        smoke.size_label,Qt.AlignmentFlag.AlignCenter
    )
def animations_show_drag(original,frame,with_size):
    animations_center_size(frame.smoke)
    original(frame,with_size)
def animations_dialog_cursor(original,dialog,*args):
    mouse_apply(dialog.overlay)
    original(dialog,*args)
def animations_open_icon():
    pixmap=QStyle.StandardPixmap.SP_DirOpenIcon
    return QApplication.style().standardIcon(pixmap)
def animations_bin_full():
    try:
        return any(trash_dir().iterdir())
    except OSError:
        return False
def animations_full_bin_icon():
    theme=QIcon.fromTheme("user-trash-full")
    if not theme.isNull():
        return theme
    style=QApplication.style()
    base=style.standardIcon(QStyle.StandardPixmap.SP_TrashIcon)
    pixmap=base.pixmap(128,128)
    painter=QPainter(pixmap)
    painter.scale(pixmap.width() / 128,pixmap.height() / 128)
    painter.setPen(QColor("#555555"))
    painter.setBrush(QColor("#ffffff"))
    for x in (30,58):
        painter.drawPolygon(QPolygon([
            QPoint(x,36),QPoint(x + 8,8),QPoint(x + 28,40),
        ]))
    painter.end()
    return QIcon(pixmap)
def animations_later(owner,delay,callback):
    timer=QTimer(owner)
    timer.setSingleShot(True)
    timer.timeout.connect(callback)
    timer.timeout.connect(timer.deleteLater)
    timer.start(delay)
def animations_flash(owner,key,redraw):
    if not animations_enabled():
        return
    if getattr(owner, "animation_hover",None) == key:
        return
    owner.animation_hover=key
    owner.animation_open=key
    if not getattr(owner,"animation_cleanup_bound",False):
        owner.animation_cleanup_bound=True
        owner.destroyed.connect(lambda *args:animations_flash.active.pop(owner,None))
    animations_flash.active[owner]=redraw
    redraw()
    def animations_close():
        if getattr(owner, "animation_open",None) == key:
            owner.animation_open=None
            animations_flash.active.pop(owner,None)
            redraw()
    animations_later(owner,450,animations_close)
animations_flash.active={}
def animations_reset(owner):
    owner.animation_hover=None
    owner.animation_open=None
    animations_flash.active.pop(owner,None)
def animations_desktop_icon(original,desktop,path):
    if path == desktop.trash and animations_bin_full():
        return animations_full_bin_icon()
    if animations_enabled() and path == getattr(desktop, "animation_open",None):
        return animations_open_icon()
    return original(desktop,path)
def animations_desktop_move(original,desktop,event):
    original(desktop,event)
    if not animations_enabled():
        return
    path=desktop.item_at(event.position().toPoint())
    dragged={
        url.toLocalFile() for url in event.mimeData().urls()
    }
    folder=(
        path is not None and path != desktop.trash
        and path.is_dir() and str(path) not in dragged
    )
    if folder:
        animations_flash(desktop,path,desktop.update)
    else:
        desktop.animation_hover=None
def animations_desktop_leave(original,desktop,event):
    animations_reset(desktop)
    desktop.update()
    original(desktop,event)
def animations_desktop_drop(original,desktop,event):
    animations_reset(desktop)
    original(desktop,event)
def animations_desktop_poll(original,desktop):
    original(desktop)
    full=animations_bin_full()
    if full != getattr(desktop, "animation_full",None):
        desktop.animation_full=full
        desktop.update()
def animations_model_redraw(model,index):
    if not sip.isdeleted(model) and index.isValid():
        model.dataChanged.emit(
            model.index(index.row(),0,index.parent()),
            model.index(index.row(),0,index.parent()),
            [Qt.ItemDataRole.DecorationRole],
        )
def animations_model_can_drop(original,model,*args):
    if not animations_enabled():
        return original(model,*args)
    data,parent=args[0],args[-1]
    path=model.filePath(parent) if parent.isValid() else ""
    dragged={Path(url.toLocalFile()) for url in data.urls()}
    if path and model.isDir(parent) and Path(path) not in dragged:
        kept=QPersistentModelIndex(parent)
        animations_flash(
            model,path,
            lambda:animations_model_redraw(model,kept),
        )
    else:
        model.animation_hover=None
    return original(model,*args)
def animations_model_data(original,model,index,*args):
    role=args[0] if args else Qt.ItemDataRole.DisplayRole
    opened=getattr(model, "animation_open",None)
    decorated=role == Qt.ItemDataRole.DecorationRole
    if animations_enabled() and decorated and opened and index.column() == 0:
        if model.filePath(index) == opened:
            return animations_open_icon()
    return original(model,index,*args)
def animations_setup():
    if getattr(animations_setup, "installed",False):
        return
    animations_setup.installed=True
    for owner,name,hook in (
        (WindowsManager, "minimize",animations_minimize),
        (WindowsManager, "activate",animations_activate),
        (WindowsFrame, "show_smoke",animations_show_drag),
        (DialogsBase, "launch",animations_dialog_cursor),
        (Desktop, "icon",animations_desktop_icon),
        (Desktop, "dragMoveEvent",animations_desktop_move),
        (Desktop, "dragLeaveEvent",animations_desktop_leave),
        (Desktop, "dropEvent",animations_desktop_drop),
        (Desktop, "poll",animations_desktop_poll),
        (FilemanagerModel, "canDropMimeData",animations_model_can_drop),
        (FilemanagerModel, "data",animations_model_data),
    ):
        animations_wrap(owner,name,hook)
