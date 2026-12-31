from dialogs import dialogs_warning
import importlib
import importlib.util
import sys
import unicodedata
from pathlib import Path
from PyQt6.QtCore import QEvent,QObject,QPoint,QRect,Qt,QTimer
from PyQt6.QtGui import QColor,QPainter,QPen
from PyQt6.QtWidgets import (
    QAbstractButton,QAbstractScrollArea,QApplication,QMenu,QMessageBox,QPushButton,QTabBar,QToolButton,QWidget,
)
from PyQt6 import sip
from core import core_instance
from files import files_is_image,files_open,files_openers,files_text_read
from folders import folders_desktop_dir,folders_list
from i18n import i18n_text,i18n_subscribe,i18n_table
from icons import icons_get
from log import log_warning
from ui.tabs import (
    TAB_CLOSE_GAP,TAB_STYLE,tabs_is_close_button,tabs_paint_close,
    tabs_schedule_spacing,tabs_space_close_buttons,
)
from trash import trash_dir
APP_CATEGORIES=("develop", "game", "image", "internet", "media", "office", "utility")
APP_LABELS={
    "ide":("IDE", "computer"),
    "numbers":("Number Place", "computer"),
    "driving":("Driving simulator", "computer"),
    "filemanager":("File manager", "folder"),
    "texteditor":("Text editor", "file"),
    "viewer":("Image viewer", "desktop"),
    "player":("Media player", "desktop"),
    "hexeditor":("Hex editor", "computer"),
    "archive":("Archive manager", "folder"),
    "calculator":("Calculator", "computer"),
    "terminal":("Terminal", "computer"),
    "paint":("Image editor", "open"),
    "screenshot":("Screenshot", "computer"),
    "browser":("Web browser", "desktop"),
    "pdfviewer":("PDF viewer", "pdf"),
    "display":("Display", "desktop"),
}
def menu_categories(root=None):
    root=Path(root) if root is not None else Path(__file__).parent / "app"
    categories={}
    folders=[name for name in APP_CATEGORIES]
    if root.is_dir():
        folders.extend(sorted(p.name for p in root.iterdir()
                              if p.is_dir() and not p.name.startswith((".", "_"))
                              and p.name not in folders))
    for name in folders:
        entries=[]
        folder=root / name
        if folder.is_dir():
            for path in sorted(folder.glob("*.py")):
                if path.stem.startswith("_") or (name == "internet" and path.stem != "browser"):
                    continue
                label,icon=APP_LABELS.get(path.stem,(
                    path.stem.replace("_", " ").capitalize(), "computer"))
                entries.append((f"{name}/{path.stem}", label, icon))
        categories[name]=sorted(entries,key=lambda entry:entry[1].casefold())
    return categories
def menu_category_sort_key(category):
    label=i18n_text(category.capitalize()).casefold()
    return "".join(char for char in unicodedata.normalize("NFKD",label)
                   if not unicodedata.combining(char))
def menu_apps():
    return [entry for entries in menu_categories().values() for entry in entries] + [
        ("settings", "Settings", "info"),
    ]
def menu_module_name(module):
    return module.rsplit("/",1)[-1]
def menu_app_path(module):
    return Path(__file__).parent / "app" / (module + ".py")
def menu_available(module):
    loaded=menu_import(module)
    return callable(getattr(loaded, f"{menu_module_name(module)}_launch", None))
def menu_import(module):
    if module == "mail" or (module.startswith("internet/") and module != "internet/browser"):
        return None
    try:
        from ui.appabout import appabout_register
        if "/" not in module:
            return appabout_register(importlib.import_module(module),module)
        name=menu_module_name(module)
        path=menu_app_path(module).resolve()
        if not path.is_file():
            return None
        if module not in ("game/driving", "game/numbers"):
            folder=str(path.parent)
            if folder not in sys.path:
                sys.path.append(folder)
            existing=sys.modules.get(name)
            if existing is not None and Path(getattr(existing, "__file__", "") or ".").resolve() == path:
                return appabout_register(existing,module)
            spec=importlib.util.find_spec(name) if existing is None else None
            if spec is not None and spec.origin and Path(spec.origin).resolve() == path:
                return appabout_register(importlib.import_module(name),module)
        key= "coubicals_app_" + module.replace("/", "_")
        if key not in sys.modules:
            spec=importlib.util.spec_from_file_location(key,path)
            loaded=importlib.util.module_from_spec(spec)
            sys.modules[key]=loaded
            try:
                spec.loader.exec_module(loaded)
            except Exception:
                sys.modules.pop(key,None)
                raise
        return appabout_register(sys.modules[key],module)
    except Exception as error:
        log_warning(module,str(error))
        return None
def menu_icon(source):
    from iconstyle import action_icon
    return action_icon(icons_get(source) if isinstance(source,str) else source)
def menu_blue_icon(source):
    from iconstyle import blue_icon,blue_named_icon
    return blue_named_icon(source) if isinstance(source,str) else blue_icon(source)
def menu_refresh_icons(menu):
    for action in menu.actions():
        if action.property("coubicalsColorFileIcon"):
            continue
        icon=action.icon()
        if not icon.isNull():
            action.setIcon(menu_icon(icon))
def menu_snap_geometry(area,point,minimum,margin=12):
    if area.isEmpty() or not area.adjusted(-margin,-margin,margin,margin).contains(point):
        return None
    width,height=area.width(),area.height()
    px=(point.x() - area.left()) / max(1,width - 1)
    py=(point.y() - area.top()) / max(1,height - 1)
    left=abs(point.x() - area.left()) <= margin
    right=abs(point.x() - area.right()) <= margin
    top=abs(point.y() - area.top()) <= margin
    bottom=abs(point.y() - area.bottom()) <= margin
    corner_left=(top or bottom) and px <= 0.20
    corner_right=(top or bottom) and px >= 0.80
    corner_top=(left or right) and py <= 0.20
    corner_bottom=(left or right) and py >= 0.80
    half_width,half_height=width // 2,height // 2
    x,y,w,h=area.x(),area.y(),width,height
    if (top and corner_left) or (left and corner_top):
        w,h=half_width,half_height
    elif (top and corner_right) or (right and corner_top):
        x += half_width
        w,h=width - half_width,half_height
    elif (bottom and corner_left) or (left and corner_bottom):
        y += half_height
        w,h=half_width,height - half_height
    elif (bottom and corner_right) or (right and corner_bottom):
        x += half_width
        y += half_height
        w,h=width - half_width,height - half_height
    elif top and 0.25 <= px <= 0.75:
        pass
    elif bottom and 0.25 <= px <= 0.75:
        y += half_height
        h=height - half_height
    elif left:
        w=half_width
    elif right:
        x += half_width
        w=width - half_width
    else:
        return None
    if w < minimum.width() or h < minimum.height():
        return None
    return QRect(x,y,w,h)
def menu_magnetic_position(rect,siblings,area,margin=12):
    xs=[area.left() - rect.left(),area.right() - rect.right()]
    ys=[area.top() - rect.top(),area.bottom() - rect.bottom()]
    for other in siblings:
        if rect.top() <= other.bottom() + margin and rect.bottom() >= other.top() - margin:
            xs.extend((other.left() - rect.right() - 1,
                       other.right() + 1 - rect.left(),
                       other.left() - rect.left(),other.right() - rect.right()))
        if rect.left() <= other.right() + margin and rect.right() >= other.left() - margin:
            ys.extend((other.top() - rect.bottom() - 1,
                       other.bottom() + 1 - rect.top(),
                       other.top() - rect.top(),other.bottom() - rect.bottom()))
    def closest(values):
        return min((v for v in values if abs(v) <= margin),key=abs,default=0)
    target=rect.translated(closest(xs),closest(ys))
    return target.topLeft() if area.contains(target) else rect.topLeft()
class MenuSnapPreview(QWidget):
    def __init__(self,desktop):
        super().__init__(desktop)
        self.target=QRect()
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.setGeometry(desktop.rect())
    def show_target(self,target):
        self.target=QRect(target)
        self.setGeometry(self.parentWidget().rect())
        self.show()
        self.raise_()
        self.update()
    def paintEvent(self,event):
        painter=QPainter(self)
        try:
            painter.fillRect(self.rect(),QColor(0,0,0,115))
            painter.fillRect(self.target,QColor(53,141,238,58))
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.setPen(QPen(QColor("#9dd5ff"),3))
            painter.drawRect(self.target.adjusted(2,2,-2,-2))
        finally:
            painter.end()
def menu_center_window(frame):
    parent=frame.parentWidget()
    manager=getattr(frame, "manager",None)
    if parent is None or manager is None or frame not in getattr(manager, "windows",()):
        return
    if frame.property("coubicalsInitiallyCentered"):
        return
    area=parent.rect()
    if area.isEmpty():
        return
    frame.setProperty("coubicalsInitiallyCentered",True)
    if not getattr(frame, "maximized",False):
        frame.move(area.x() + max(0,(area.width() - frame.width()) // 2),
                   area.y() + max(0,(area.height() - frame.height()) // 2))
class MenuWindowSnap(QObject):
    def __init__(self,parent):
        super().__init__(parent)
        self.drag=None
        self.preview=None
        self.target=None
    def title_frame(self,widget):
        while isinstance(widget,QWidget):
            if isinstance(widget,QAbstractButton):
                return None
            if type(widget).__name__.lower() == "windowstitlebar":
                return getattr(widget, "frame",None)
            widget=widget.parentWidget()
        return None
    def clear_preview(self):
        self.target=None
        if self.preview is not None and not sip.isdeleted(self.preview):
            self.preview.hide()
            self.preview.deleteLater()
        self.preview=None
    def eventFilter(self,watched,event):
        kind=event.type()
        if kind == QEvent.Type.Show and isinstance(watched,QWidget):
            if (getattr(watched, "manager",None) is not None
                    and not watched.property("coubicalsInitiallyCentered")):
                QTimer.singleShot(0,lambda frame=watched:
                                  menu_center_window(frame) if not sip.isdeleted(frame) else None)
        if kind == QEvent.Type.MouseButtonPress:
            self.clear_preview()
            self.drag=None
            if event.button() == Qt.MouseButton.LeftButton:
                frame=self.title_frame(watched)
                if frame is not None:
                    self.drag=(frame,event.globalPosition().toPoint())
        elif kind == QEvent.Type.MouseMove and self.drag:
            frame,start=self.drag
            end=event.globalPosition().toPoint()
            if event.buttons() & Qt.MouseButton.LeftButton and (end - start).manhattanLength() >= QApplication.startDragDistance():
                QTimer.singleShot(0,lambda:self.drag_step(frame,end)
                                  if self.drag and self.drag[0] is frame else None)
        elif kind == QEvent.Type.MouseButtonRelease and self.drag:
            if event.button() != Qt.MouseButton.LeftButton:
                return False
            frame,start=self.drag
            self.drag=None
            end=event.globalPosition().toPoint()
            self.clear_preview()
            if (end - start).manhattanLength() >= QApplication.startDragDistance():
                QTimer.singleShot(0,lambda:self.snap(frame,end))
        elif kind == QEvent.Type.ApplicationDeactivate or (
                kind == QEvent.Type.KeyPress and event.key() == Qt.Key.Key_Escape):
            self.drag=None
            self.clear_preview()
        return False
    def valid_frame(self,frame):
        return (not sip.isdeleted(frame) and not frame.isHidden()
                and frame.parentWidget() is not None
                and not getattr(frame, "shaded",False))
    def target_for(self,frame,end):
        if not self.valid_frame(frame):
            return None
        parent=frame.parentWidget()
        minimum=frame.minimumSize().expandedTo(frame.minimumSizeHint())
        area=parent.rect()
        point=parent.mapFromGlobal(end)
        target=menu_snap_geometry(area,point,minimum)
        if target is not None:
            maximum=frame.maximumSize()
            if target.width() > maximum.width() or target.height() > maximum.height():
                return None
        return target
    def drag_step(self,frame,end):
        if not self.valid_frame(frame):
            self.clear_preview()
            return
        target=self.target_for(frame,end)
        if target is None:
            self.clear_preview()
        else:
            created=self.preview is None or sip.isdeleted(self.preview)
            if created:
                self.preview=MenuSnapPreview(frame.parentWidget())
            if created or target != self.target:
                self.target=target
                self.preview.show_target(target)
            else:
                self.preview.raise_()
        self.magnet(frame)
    def magnet(self,frame):
        if not self.valid_frame(frame) or getattr(frame, "maximized",False):
            return
        parent=frame.parentWidget()
        from windows import WindowsFrame
        siblings=[widget.geometry() for widget in parent.findChildren(
            WindowsFrame,options=Qt.FindChildOption.FindDirectChildrenOnly)
            if widget is not frame and widget.isVisible()
            and not getattr(widget, "maximized",False)]
        frame.move(menu_magnetic_position(frame.geometry(),siblings,parent.rect()))
    def snap(self,frame,end):
        if not self.valid_frame(frame):
            return
        parent=frame.parentWidget()
        target=self.target_for(frame,end)
        if target is None:
            self.magnet(frame)
            return
        if target == parent.rect():
            if not getattr(frame, "maximized",False):
                frame.toggle_maximize()
            return
        if getattr(frame, "maximized",False):
            frame.toggle_maximize()
        frame.setGeometry(target)
class MenuTabSpacing(QObject):
    def editor_owner(self,widget):
        while isinstance(widget,QWidget):
            name=type(widget).__name__.lower()
            if name in ("texteditorwindow", "hexeditorwindow", "archivewindow",
                        "playerwindow", "viewerwindow", "imageviewerwindow", "paintwindow",
                        "pdfviewerwindow"):
                return widget
            owner=getattr(widget, "_coubicals_drop_owner",None)
            if owner is not None and not sip.isdeleted(owner):
                return owner
            widget=widget.parentWidget()
        return None
    def editor_close_button(self,button):
        return tabs_is_close_button(button)
    def paint_editor_close(self,button):
        tabs_paint_close(button)
    def eventFilter(self,watched,event):
        kind=event.type()
        if kind == QEvent.Type.Paint and self.editor_close_button(watched):
            self.paint_editor_close(watched)
            return True
        if kind in (QEvent.Type.Enter,QEvent.Type.Leave) and self.editor_close_button(watched):
            watched.update()
        if kind in (QEvent.Type.Show,QEvent.Type.Polish):
            if isinstance(watched,QTabBar):
                self.adjust(watched)
            if isinstance(watched,QWidget):
                owner=self.editor_owner(watched)
                if owner is not None and not owner.acceptDrops():
                    owner.setAcceptDrops(True)
                if owner is not None and isinstance(watched,QTabBar):
                    watched.setAcceptDrops(True)
                if owner is not None and isinstance(watched,QAbstractScrollArea):
                    watched.viewport().setAcceptDrops(True)
                if owner is not None and type(owner).__name__.lower() == "playerwindow":
                    if not isinstance(watched,QMenu):
                        watched.setAcceptDrops(True)
        if kind in (QEvent.Type.ChildAdded,QEvent.Type.LayoutRequest,
                    QEvent.Type.Resize,QEvent.Type.Move,QEvent.Type.Show,
                    QEvent.Type.StyleChange):
            bar=watched if isinstance(watched,QTabBar) else (
                watched.parentWidget() if isinstance(watched,QWidget) else None)
            if isinstance(bar,QTabBar) and bar.property("coubicalsCloseSpacing"):
                self.schedule_close_spacing(bar)
        if isinstance(watched,QMenu) and kind == QEvent.Type.Show:
            menu_refresh_icons(watched)
        if kind in (QEvent.Type.DragEnter,QEvent.Type.DragMove,
                    QEvent.Type.Drop) and isinstance(watched,QWidget):
            owner=self.editor_owner(watched)
            if owner is not None and event.mimeData().hasUrls():
                if not event.possibleActions() & Qt.DropAction.CopyAction:
                    event.ignore()
                    return True
                event.setDropAction(Qt.DropAction.CopyAction)
                event.accept()
                if kind == QEvent.Type.Drop:
                    urls=list(event.mimeData().urls())
                    QTimer.singleShot(0,lambda:self.open_dropped(owner,urls)
                                      if not sip.isdeleted(owner) and owner.isVisible() else None)
                return True
        return False
    def open_dropped(self,owner,urls):
        paths=[Path(url.toLocalFile()) for url in urls if url.isLocalFile()]
        kind=type(owner).__name__.lower()
        if not paths or len(paths) != len(urls):
            if kind in ("archivewindow", "playerwindow", "pdfviewerwindow"):
                owner.error(i18n_text("Drop local files only"))
            else:
                dialogs_warning(owner,i18n_text("Open"),i18n_text("Drop local files only"))
            if not paths:
                return
        if kind == "archivewindow":
            owner.add_paths(paths)
            return
        if kind in ("playerwindow", "pdfviewerwindow"):
            owner.open_dropped(paths)
            return
        if kind in ("viewerwindow", "imageviewerwindow"):
            for path in paths:
                if path.is_file() and files_is_image(path):
                    menu_launch("viewer",path)
                else:
                    dialogs_warning(owner,i18n_text("Image viewer"),
                                        i18n_text("Unsupported image") + ": " + path.name)
            return
        if kind == "paintwindow":
            valid=[path for path in paths if path.is_file()
                     and (files_is_image(path) or path.suffix.lower() == ".cpaint")]
            if len(valid) != len(paths):
                owner.error(i18n_text("Unsupported image or drawing project"))
            if valid and owner.can_close() and owner.load(valid[0]):
                for path in valid[1:]:
                    menu_launch("paint",path)
            return
        if type(owner).__name__.lower() == "hexeditorwindow":
            if paths and owner.can_close():
                if owner.load(paths[0]):
                    for path in paths[1:]:
                        menu_launch("hexeditor",path)
            return
        for path in paths:
            try:
                files_text_read(path)
            except (OSError,ValueError) as error:
                dialogs_warning(owner,i18n_text("Text editor"),str(error))
                continue
            menu_launch("texteditor",path)
    def schedule_close_spacing(self,bar):
        tabs_schedule_spacing(bar)
    def space_close_buttons(self,bar):
        tabs_space_close_buttons(bar)
    def adjust(self,bar):
        if bar.property("coubicalsCloseSpacing"):
            self.schedule_close_spacing(bar)
            return
        owner=bar
        while owner is not None:
            name=type(owner).__name__.lower()
            if "texteditor" in name or "viewer" in name:
                bar.setProperty("coubicalsCloseSpacing",True)
                bar.setProperty("coubicalsEditorCloseSpacing",True)
                bar.setProperty("coubicalsCloseGap",TAB_CLOSE_GAP)
                bar.setStyleSheet(TAB_STYLE)
                self.schedule_close_spacing(bar)
                return
            owner=owner.parentWidget()
def menu_tab_spacing_setup():
    app=QApplication.instance()
    if app is None or hasattr(menu_tab_spacing_setup, "filter"):
        return
    menu_tab_spacing_setup.filter=MenuTabSpacing(app)
    app.installEventFilter(menu_tab_spacing_setup.filter)
    menu_tab_spacing_setup.snap=MenuWindowSnap(app)
    app.installEventFilter(menu_tab_spacing_setup.snap)
class TaskbarMenuIcons(QObject):
    """Keep the two launcher menus icon-only without changing their actions."""
    def __init__(self,app):
        super().__init__(app)
        self.app=app
        catalog=i18n_table()
        self.labels={
            key:{word.strip().casefold() for word in (key,*catalog.get(key,())) if word}
            for key in ("apps", "places")
        }
        i18n_subscribe(self.refresh)
    def taskbar(self,widget):
        while isinstance(widget,QWidget):
            if isinstance(widget,QMenu):
                return None
            if widget.objectName() == "taskbar":
                return widget
            widget=widget.parentWidget()
        return None
    def role(self,button):
        role=button.property("coubicalsTaskbarMenuRole")
        if role in ("apps", "places"):
            return role
        menu=button.menu() if callable(getattr(button, "menu",None)) else None
        name=type(menu).__name__
        if name == "MenuApps":
            return "apps"
        if name == "MenuPlaces":
            return "places"
        label=button.text().replace("&", "").strip().casefold()
        for key in ("apps", "places"):
            if label and (label in self.labels[key] or label == i18n_text(key).strip().casefold()):
                return key
        return None
    def apply(self,button):
        if not isinstance(button,(QPushButton,QToolButton)) or self.taskbar(button) is None:
            return
        role=self.role(button)
        if role is None:
            return
        if button.property("coubicalsTaskbarMenuRole") != role:
            button.setProperty("coubicalsTaskbarMenuRole",role)
        label=i18n_text(role)
        if button.toolTip() != label:
            button.setToolTip(label)
        if button.accessibleName() != label:
            button.setAccessibleName(label)
        if button.icon().isNull():
            button.setIcon(menu_blue_icon("desktop" if role == "apps" else "folder"))
        if button.text():
            button.setText("")
        if isinstance(button,QToolButton):
            style=Qt.ToolButtonStyle.ToolButtonIconOnly
            if button.toolButtonStyle() != style:
                button.setToolButtonStyle(style)
        css=("QPushButton::menu-indicator { image: none; width: 0px; }"
               "QToolButton::menu-indicator { image: none; width: 0px; }")
        if css not in button.styleSheet():
            button.setStyleSheet(button.styleSheet() + css)
        width=max(28,button.iconSize().width() + 10)
        if button.minimumWidth() != width or button.maximumWidth() != width:
            button.setFixedWidth(width)
    def refresh(self):
        for widget in self.app.allWidgets():
            if isinstance(widget,(QPushButton,QToolButton)) and not sip.isdeleted(widget):
                self.apply(widget)
    def eventFilter(self,watched,event):
        kind=event.type()
        if kind in (QEvent.Type.Show,QEvent.Type.Polish,QEvent.Type.LanguageChange):
            if isinstance(watched,(QPushButton,QToolButton)):
                self.apply(watched)
            elif isinstance(watched,QWidget) and watched.objectName() == "taskbar":
                for button in watched.findChildren(QAbstractButton):
                    self.apply(button)
        elif kind == QEvent.Type.LayoutRequest and isinstance(watched,QWidget):
            if watched.objectName() == "taskbar":
                for button in watched.findChildren(QAbstractButton):
                    self.apply(button)
        return False
def taskbar_menu_icons_setup():
    app=QApplication.instance()
    if app is None:
        return
    if not hasattr(taskbar_menu_icons_setup, "filter"):
        taskbar_menu_icons_setup.filter=TaskbarMenuIcons(app)
        app.installEventFilter(taskbar_menu_icons_setup.filter)
    taskbar_menu_icons_setup.filter.refresh()
def install_translation_guard():
    import i18n
    if getattr(i18n,"_coubicals_safe_notify",False):return
    listeners=getattr(i18n,"_i18n_listeners",None)
    if listeners is None:return
    def notify():
        from log import log_warning
        for reference in tuple(listeners):
            callback=reference()
            owner=getattr(callback,"__self__",None)
            if callback is None or (isinstance(owner,QObject) and sip.isdeleted(owner)):
                listeners.discard(reference)
                continue
            if isinstance(owner,QObject):
                for values in vars(owner).values():
                    if isinstance(values,list):
                        values[:]=[v for v in values if not (
                            isinstance(v,tuple) and len(v)==2 and
                            isinstance(v[0],QObject) and sip.isdeleted(v[0]))]
            try:
                callback()
            except RuntimeError as error:
                if "wrapped C/C++ object" not in str(error) or "deleted" not in str(error):
                    raise
                log_warning("i18n","stale translation widget skipped")
    i18n.i18n_notify=notify
    i18n._coubicals_safe_notify=True
def menu_setup():
    install_translation_guard()
    menu_tab_spacing_setup()
    from cursor.style import cursorstyle_setup
    cursorstyle_setup()
    from monitor import monitor_setup
    monitor_setup()
    from background import background_settings_setup
    background_settings_setup()
    from panel import panel_setup
    panel_setup()
    taskbar_menu_icons_setup()
    from ui.filetooltips import filetooltips_setup
    filetooltips_setup()
    for module,label,icon in menu_apps():
        if menu_available(module):
            menu_import(module)
    background_settings_setup()
    from favourites import favourites_setup
    favourites_setup()
def menu_launch(module,path=None):
    loaded=menu_import(module)
    name=menu_module_name(module)
    launcher = getattr(loaded, f"{name}_launch", None)
    if not callable(launcher):
        log_warning(module, "application cannot be launched")
        return
    if name == "filemanager":
        from favourites import favourites_setup
        favourites_setup(loaded)
    if name == "settings":
        from background import background_settings_setup
        background_settings_setup(loaded)
        from cursor.style import cursorstyle_setup
        cursorstyle_setup()
    window=launcher(path)
    if name == "settings":
        from monitor import monitor_settings_attach
        from fonts import fonts_settings_attach
        from cursor.style import cursorstyle_settings_attach
        from notifications import notifications_settings_attach
        monitor_settings_attach(window)
        fonts_settings_attach(window)
        cursorstyle_settings_attach(window)
        notifications_settings_attach(window)
    return window
class MenuModel(QMenu):
    def add_entry(self,text,callback,icon=None,enabled=True):
        action=self.addAction(text.replace("&", "&&"))
        if icon is not None:
            action.setIcon(menu_blue_icon(icon))
            action.setProperty("coubicalsColorFileIcon",True)
        action.setEnabled(enabled)
        action.triggered.connect(
            lambda checked=False:callback()
        )
        return action
    def popup_above(self,widget):
        rebuild=getattr(self, "rebuild",None)
        if callable(rebuild):
            rebuild()
        corner=widget.mapToGlobal(QPoint(0,0))
        screen=QApplication.screenAt(corner) or widget.screen()
        available=screen.availableGeometry()
        controller=core_instance()
        desktop=getattr(
            getattr(controller, "window",None), "desktop",None
        )
        if desktop is not None:
            origin=desktop.mapToGlobal(QPoint(0,0))
            bounds=QRect(origin,desktop.size())
            visible=available.intersected(bounds)
            if not visible.isEmpty():
                available=visible
        top=available.top()
        below=widget.mapToGlobal(QPoint(0,widget.height())).y()
        downward=available.bottom() - below > corner.y() - top
        room=max(available.bottom() - below + 1 if downward else corner.y() - top,1)
        self.setMaximumHeight(room)
        self.ensurePolished()
        size=self.sizeHint()
        height=min(size.height(),room)
        x=max(
            available.left(),
            min(corner.x(),available.right() - size.width() + 1),
        )
        y=max(top,below if downward else corner.y() - height)
        self.popup(QPoint(x,y))
class MenuApps(MenuModel):
    def __init__(self,parent=None):
        super().__init__(i18n_text("apps"),parent)
        self.setStyleSheet("QMenu { padding: 2px; }")
        menu_tab_spacing_setup()
        self.build()
        self.aboutToShow.connect(self.build)
    def build(self):
        for submenu in self.findChildren(QMenu,options=Qt.FindChildOption.FindDirectChildrenOnly):
            submenu.deleteLater()
        self.clear()
        for category,entries in sorted(menu_categories().items(),
                                        key=lambda item:menu_category_sort_key(item[0])):
            submenu=MenuModel(i18n_text(category.capitalize()),self)
            submenu.setIcon(menu_blue_icon("folder"))
            submenu.menuAction().setProperty("coubicalsColorFileIcon",True)
            for module,label,icon in entries:
                from ui.tasklabels import app_icon
                action=submenu.add_entry(i18n_text(label),lambda m=module:menu_launch(m),
                                         enabled=menu_available(module))
                action.setIcon(app_icon(module))
                action.setProperty("coubicalsColorFileIcon",True)
            if not entries:
                submenu.add_entry(i18n_text("No applications"),lambda:None,enabled=False)
            self.addMenu(submenu)
        self.addSeparator()
        self.add_entry(i18n_text("Settings"),lambda:menu_launch("settings"),
                       "info",menu_available("settings"))
        self.add_entry(i18n_text("Exit"),self.exit_environment, "close")
    def exit_environment(self):
        controller=core_instance()
        if controller is not None:
            controller.request_exit()
class MenuFolder(MenuModel):
    def __init__(self,title,folder,parent=None):
        super().__init__(title.replace("&", "&&"),parent)
        self.folder=Path(folder)
        self.setIcon(menu_blue_icon("folder"))
        self.menuAction().setProperty("coubicalsColorFileIcon",True)
        self.aboutToShow.connect(self.explore)
    def clear_entries(self):
        for child in self.findChildren(
            QMenu,options=Qt.FindChildOption.FindDirectChildrenOnly
        ):
            child.deleteLater()
        self.clear()
    def explore(self):
        self.clear_entries()
        self.add_entry(
            i18n_text("Open"),
            lambda:files_open(self.folder),
            "open",
            "folder" in files_openers(),
        )
        self.add_entry(
            i18n_text("Open terminal here"),
            lambda:menu_launch("terminal",self.folder),
            "computer",
            menu_available("terminal"),
        )
        self.addSeparator()
        self.explore_items()
    def explore_items(self):
        try:
            items=folders_list(self.folder)[:100]
        except PermissionError:
            self.add_entry(i18n_text("Access denied"),lambda:None,enabled=False)
            return
        except OSError as error:
            log_warning(i18n_text("places"),str(error))
            return
        for path in items:
            if path.is_dir():
                self.addMenu(MenuFolder(path.name,path,self))
            else:
                self.add_file(path)
    def add_file(self,path):
        from fileicons import fileicons_document_icon
        icon=fileicons_document_icon(path)
        action=self.add_entry(path.name,lambda:files_open(path), "file")
        if not icon.isNull():
            action.setProperty("coubicalsColorFileIcon",True)
            action.setIcon(icon)
class MenuPlaces(MenuModel):
    def __init__(self,parent=None):
        super().__init__(i18n_text("places"),parent)
        self.rebuild()
        self.aboutToShow.connect(self.rebuild)
    def rebuild(self):
        for submenu in self.findChildren(QMenu,options=Qt.FindChildOption.FindDirectChildrenOnly):
            submenu.deleteLater()
        self.clear()
        for label,folder in self.places():
            self.addMenu(MenuFolder(i18n_text(label),folder,self))
        from ui.devices import mounted_devices
        devices=mounted_devices()
        if devices:
            self.addSeparator()
            submenu=MenuModel(i18n_text("Mounted devices"),self)
            for label,path in devices:
                submenu.add_entry(label,lambda folder=path:files_open(folder), "folder")
            self.addMenu(submenu)
        from favourites import favourites_list
        entries=[item for item in favourites_list() if item["places"]]
        if entries:
            self.addSeparator()
            for item in entries:
                submenu=MenuFolder(item["name"],Path(item["path"]),self)
                submenu.setEnabled(Path(item["path"]).is_dir())
                self.addMenu(submenu)
    def places(self):
        return [
            ("Home",Path.home()),
            ("Desktop",folders_desktop_dir()),
            ("Trash",trash_dir()),
        ]
