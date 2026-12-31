from PyQt6.QtCore import QEvent,QPointF,QRectF,QSize,Qt
from PyQt6.QtGui import QColor,QIcon,QPainter,QPen,QPixmap
from PyQt6.QtGui import QPolygonF
from PyQt6.QtWidgets import QHBoxLayout,QPushButton,QWidget,QSizePolicy,QMenu
from i18n import I18nModel,i18n_text
from menu import MenuApps,MenuPlaces,menu_setup
class TaskbarEffectsI18n(I18nModel):
    translations={
        "Notifications":("Notifications", "Benachrichtigungen", "Notifiche", "Notificaciones"),
        "Window animations":("Animations des fenêtres", "Fensteranimationen", "Animazioni delle finestre", "Animaciones de ventanas"),
    }
def taskbar_slots():
    return ["tasklist", "meteo", "keyboard", "monitor", "tasktray", "agenda"]
def taskbar_points(pairs):
    return QPolygonF([QPointF(x,y) for x,y in pairs])
def taskbar_paint_apps(painter):
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(QColor("#fcfcfc"))
    for x in (3,14):
        for y in (3,14):
            painter.drawRoundedRect(QRectF(x,y,7,7),1.5,1.5)
def taskbar_paint_places(painter):
    painter.drawPolygon(taskbar_points([
        (3,5),(9,5),(12,8),(21,8),(21,19),(3,19),
    ]))
    painter.drawLine(QPointF(3,11),QPointF(21,11))
def taskbar_paint_expand(painter):
    for corner in (
        [(3,9),(3,3),(9,3)],[(15,3),(21,3),(21,9)],
        [(21,15),(21,21),(15,21)],[(9,21),(3,21),(3,15)],
    ):
        painter.drawPolyline(taskbar_points(corner))
def taskbar_paint_shrink(painter):
    for corner in (
        [(9,3),(9,9),(3,9)],[(15,3),(15,9),(21,9)],
        [(21,15),(15,15),(15,21)],[(3,15),(9,15),(9,21)],
    ):
        painter.drawPolyline(taskbar_points(corner))
def taskbar_icon(paint):
    pixmap=QPixmap(48,48)
    pixmap.fill(Qt.GlobalColor.transparent)
    painter=QPainter(pixmap)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.scale(2,2)
    painter.setPen(QPen(QColor("#fcfcfc"),2))
    paint(painter)
    painter.end()
    return QIcon(pixmap)
class Taskbar(QWidget):
    def __init__(self,parent=None):
        super().__init__(parent)
        self.setObjectName("taskbar")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground)
        self.setFixedHeight(36)
        layout=QHBoxLayout(self)
        layout.setContentsMargins(4,2,4,2)
        layout.setSpacing(4)
        self.apps_button=self.add_button(
            layout,i18n_text("apps"),taskbar_paint_apps
        )
        self.places_button=self.add_button(
            layout,i18n_text("places"),taskbar_paint_places
        )
        self.build_fullscreen(layout)
        self.areas={}
        self.task_labels=None
        for name in taskbar_slots():
            self.add_area(layout,name)
    def show_context_menu(self,position):
        from animations import animations_enabled,animations_set_enabled
        menu=QMenu(self)
        action=menu.addAction(TaskbarEffectsI18n()("Window animations"))
        action.setCheckable(True)
        action.setChecked(animations_enabled())
        action.toggled.connect(animations_set_enabled)
        from notifications import notifications_enabled,notifications_set_enabled
        notices=menu.addAction(TaskbarEffectsI18n()('Notifications'))
        notices.setCheckable(True)
        notices.setChecked(notifications_enabled())
        notices.toggled.connect(notifications_set_enabled)
        try:
            menu.exec(position)
        finally:
            menu.deleteLater()
    def contextMenuEvent(self,event):
        self.show_context_menu(event.globalPos())
        event.accept()
    def build_fullscreen(self,layout):
        self.fullscreen_button=self.add_button(
            layout, "",taskbar_paint_expand
        )
        self.fullscreen_button.setToolTip(i18n_text("Fullscreen"))
        self.fullscreen_button.clicked.connect(
            lambda checked=False:self.toggle_fullscreen()
        )
    def show_fullscreen_icon(self):
        full=self.window().isFullScreen()
        paint=taskbar_paint_shrink if full else taskbar_paint_expand
        self.fullscreen_button.setIcon(taskbar_icon(paint))
    def toggle_fullscreen(self):
        host=self.window()
        if host.isFullScreen():
            host.showMaximized()
        else:
            host.showFullScreen()
    def eventFilter(self,watched,event):
        if event.type() == QEvent.Type.ContextMenu and (
                watched in tuple(getattr(self,name,None) for name in (
                    "apps_button", "places_button", "fullscreen_button", "task_labels"))):
            self.show_context_menu(event.globalPos())
            event.accept()
            return True
        if watched is self.window() and event.type() == QEvent.Type.WindowStateChange:
            self.show_fullscreen_icon()
        return False
    def add_button(self,layout,text,paint):
        button=QPushButton(text)
        button.setIcon(taskbar_icon(paint))
        button.setIconSize(QSize(20,20))
        button.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        button.installEventFilter(self)
        layout.addWidget(button)
        return button
    def add_area(self,layout,name):
        area=QWidget()
        inner=QHBoxLayout(area)
        inner.setContentsMargins(0,0,0,0)
        inner.setSpacing(2)
        layout.addWidget(area,1 if name == "tasklist" else 0)
        self.areas[name]=area
        if name == "tasklist":
            area.setSizePolicy(QSizePolicy.Policy.Ignored,QSizePolicy.Policy.Preferred)
            area.setMinimumWidth(0)
    def add_item(self,name,widget):
        if name=="tasklist":
            from ui.tasklabels import TaskLabels
            self.areas[name].layout().addWidget(widget)
            widget.hide()
            self.task_labels=TaskLabels(self,True)
            self.task_labels.installEventFilter(self)
            self.areas[name].layout().addWidget(self.task_labels,1)
            self.areas[name].show()
            return
        self.areas[name].layout().addWidget(widget)
        if name == "tasktray":
            widget.toggle()
            self.add_item("monitor",widget.monitor)
    def connect_menus(self):
        self.apps_menu=MenuApps(self.window())
        self.places_menu=MenuPlaces(self.window())
        self.apps_button.clicked.connect(
            lambda checked=False:self.apps_menu.popup_above(
                self.apps_button
            )
        )
        self.places_button.clicked.connect(
            lambda checked=False:self.places_menu.popup_above(
                self.places_button
            )
        )
def taskbar_instance():
    return getattr(taskbar_instance, "current",None)
def taskbar_setup(window):
    menu_setup()
    taskbar=Taskbar()
    window.add_panel(taskbar)
    taskbar.connect_menus()
    window.installEventFilter(taskbar)
    taskbar_instance.current=taskbar
    from meteo import meteo_setup
    meteo_setup(taskbar)
    return taskbar
