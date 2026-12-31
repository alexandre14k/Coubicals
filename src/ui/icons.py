from PyQt6.QtCore import QEvent,QObject,QSize,Qt,pyqtSignal
from PyQt6.QtGui import QKeySequence,QShortcut
from PyQt6.QtWidgets import QAbstractScrollArea,QApplication,QStyle
from session import session_get,session_set
def icons_pixmaps():
    pixmaps=QStyle.StandardPixmap
    return {
        "folder":pixmaps.SP_DirIcon,
        "file":pixmaps.SP_FileIcon,
        "trash":pixmaps.SP_TrashIcon,
        "computer":pixmaps.SP_ComputerIcon,
        "home":pixmaps.SP_DirHomeIcon,
        "desktop":pixmaps.SP_DesktopIcon,
        "open":pixmaps.SP_DialogOpenButton,
        "save":pixmaps.SP_DialogSaveButton,
        "close":pixmaps.SP_DialogCloseButton,
        "info":pixmaps.SP_MessageBoxInformation,
        "warning":pixmaps.SP_MessageBoxWarning,
    }
def icons_get(name):
    pixmaps=icons_pixmaps()
    pixmap=pixmaps.get(name,pixmaps["file"])
    return QApplication.style().standardIcon(pixmap)
def icons_clamp(size):
    return min(max(size,24),128)
def icons_size():
    try:
        return icons_clamp(int(session_get("icon_size")))
    except ValueError:
        return 48
def icons_qsize():
    return QSize(icons_size(),icons_size())
class IconsNotifier(QObject):
    changed=pyqtSignal(int)
def icons_notifier():
    if not hasattr(icons_notifier, "instance"):
        icons_notifier.instance=IconsNotifier()
    return icons_notifier.instance
def icons_set_size(size):
    size=icons_clamp(size)
    if size == icons_size():
        return
    session_set("icon_size",size)
    icons_notifier().changed.emit(size)
def icons_step(direction):
    icons_set_size(icons_size() + 8 * direction)
class IconsZoom(QObject):
    def __init__(self,widget,callback):
        super().__init__(widget)
        self.callback=callback
        icons_notifier().changed.connect(self.apply)
        widget.installEventFilter(self)
        if isinstance(widget,QAbstractScrollArea):
            widget.viewport().installEventFilter(self)
        self.add_shortcut(widget, "Ctrl+=",1)
        self.add_shortcut(widget, "Ctrl++",1)
        self.add_shortcut(widget, "Ctrl+-",-1)
    def add_shortcut(self,widget,keys,direction):
        shortcut=QShortcut(QKeySequence(keys),widget)
        shortcut.setContext(
            Qt.ShortcutContext.WidgetWithChildrenShortcut
        )
        shortcut.activated.connect(lambda:icons_step(direction))
    def apply(self,size):
        self.callback(size)
    def eventFilter(self,watched,event):
        if event.type() != QEvent.Type.Wheel:
            return False
        control=Qt.KeyboardModifier.ControlModifier
        if not event.modifiers() & control:
            return False
        delta=event.angleDelta().y()
        if delta:
            icons_step(1 if delta > 0 else -1)
        return True
def icons_attach(widget,callback):
    zoom=IconsZoom(widget,callback)
    callback(icons_size())
    return zoom