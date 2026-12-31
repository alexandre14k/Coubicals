from PyQt6.QtCore import QEvent,QObject,QPoint,QRect,Qt
from PyQt6.QtCore import pyqtSignal
from PyQt6.QtWidgets import (
    QApplication,
    QFrame,
    QHBoxLayout,
    QLabel,
    QMenuBar,
    QPushButton,
    QStackedWidget,
    QStatusBar,
    QToolBar,
    QVBoxLayout,
    QWidget,
)
from dialogs import DialogsAbout
from i18n import i18n_text
from mouse import mouse_apply
from shortcuts import shortcuts_action,shortcuts_defaults
def windows_style():
    return (
        "#windowsFrame { background: palette(window);"
        " border: 1px solid palette(shadow); }"
        "#windowsTitle { color: palette(placeholder-text);"
        " font-weight: bold; }"
        '#windowsTitle[active="true"]'
        " { color: palette(window-text); }"
        "#windowsSmoke { background: rgba(60, 60, 60, 150); }"
        "#windowsSize { color: #ffffff; background: #242424;"
        " padding: 3px 6px; }"
    )
class WindowsTitleBar(QWidget):
    def __init__(self,frame):
        super().__init__()
        self.frame=frame
        self.grab_offset=None
        self.setFixedHeight(30)
        layout=QHBoxLayout(self)
        layout.setContentsMargins(4,2,4,2)
        layout.setSpacing(2)
        self.add_button(layout, "✕",frame.close_window)
        self.add_button(layout, "□",frame.toggle_maximize)
        self.add_button(layout, "–",frame.minimize)
        self.label=QLabel()
        self.label.setObjectName("windowsTitle")
        self.label.setTextFormat(Qt.TextFormat.PlainText)
        self.label.setMinimumWidth(1)
        layout.addSpacing(6)
        layout.addWidget(self.label,1)
    def add_button(self,layout,text,callback):
        button=QPushButton(text)
        button.setFixedSize(24,22)
        button.setStyleSheet("padding: 0;")
        button.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        button.clicked.connect(lambda checked=False:callback())
        layout.addWidget(button)
    def mousePressEvent(self,event):
        if event.button() != Qt.MouseButton.LeftButton:
            return
        position=event.globalPosition().toPoint()
        self.grab_offset=position - self.frame.pos()
    def mouseMoveEvent(self,event):
        if self.grab_offset is None or self.frame.maximized:
            return
        position=event.globalPosition().toPoint()
        self.frame.show_smoke(False)
        self.frame.move_inside(position - self.grab_offset)
    def mouseReleaseEvent(self,event):
        self.grab_offset=None
        self.frame.hide_smoke()
    def mouseDoubleClickEvent(self,event):
        self.frame.toggle_maximize()
    def wheelEvent(self,event):
        delta=event.angleDelta().y()
        if delta:
            self.frame.set_shaded(delta > 0)
        event.accept()
class WindowsSmoke(QWidget):
    def __init__(self):
        super().__init__()
        self.setObjectName("windowsSmoke")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground)
        layout=QVBoxLayout(self)
        layout.setContentsMargins(0,0,0,0)
        self.size_label=QLabel()
        self.size_label.setObjectName("windowsSize")
        layout.addWidget(
            self.size_label,
            0,
            Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignLeft,
        )
        layout.addStretch(1)
class WindowsFrame(QFrame):
    title_changed=pyqtSignal()
    closed=pyqtSignal()
    def __init__(self,title):
        super().__init__()
        self.manager=None
        self.maximized=False
        self.shaded=False
        self.normal_geometry=QRect()
        self.shaded_height=0
        self.resize_edges=None
        self.press_position=QPoint()
        self.press_geometry=QRect()
        self.setObjectName("windowsFrame")
        self.setStyleSheet(windows_style())
        self.setMouseTracking(True)
        self.setFocusPolicy(Qt.FocusPolicy.ClickFocus)
        self.setMinimumSize(300,300)
        self.build_layout()
        self.build_menus()
        self.set_title(title)
        self.resize(640,440)
    def build_layout(self):
        outer=QVBoxLayout(self)
        outer.setContentsMargins(5,5,5,5)
        self.inner=QWidget()
        outer.addWidget(self.inner)
        layout=QVBoxLayout(self.inner)
        layout.setContentsMargins(0,0,0,0)
        layout.setSpacing(0)
        self.title_bar=WindowsTitleBar(self)
        self.stack=QStackedWidget()
        self.smoke=WindowsSmoke()
        self.body=self.build_body()
        self.stack.addWidget(self.body)
        self.stack.addWidget(self.smoke)
        layout.addWidget(self.title_bar)
        layout.addWidget(self.stack,1)
    def build_body(self):
        body=QWidget()
        layout=QVBoxLayout(body)
        layout.setContentsMargins(0,0,0,0)
        layout.setSpacing(0)
        self.menu_bar=QMenuBar()
        self.menu_bar.setNativeMenuBar(False)
        self.tool_bar=QToolBar()
        self.work=QWidget()
        self.work_layout=QVBoxLayout(self.work)
        self.work_layout.setContentsMargins(0,0,0,0)
        self.status_bar=QStatusBar()
        self.status_bar.setSizeGripEnabled(False)
        layout.addWidget(self.menu_bar)
        layout.addWidget(self.tool_bar)
        layout.addWidget(self.work,1)
        layout.addWidget(self.status_bar)
        return body
    def build_menus(self):
        self.menus={
            name:self.menu_bar.addMenu(i18n_text(name))
            for name in ["File", "Edit", "View", "Help"]
        }
        self.add_action("Help", "About",self.show_about)
    def add_action(self,menu,name,callback,icon=None):
        action=shortcuts_action(self,name,callback)
        if name not in shortcuts_defaults():
            action.setShortcuts([])
        if icon is not None:
            action.setIcon(icon)
            self.tool_bar.addAction(action)
        self.menus[menu].addAction(action)
        self.addAction(action)
        return action
    def set_work(self,widget):
        self.work_layout.addWidget(widget)
        widget.setFocus()
    def set_title(self,title):
        self.title=title
        self.title_bar.label.setText(title)
        self.title_changed.emit()
    def set_active(self,active):
        label=self.title_bar.label
        label.setProperty("active",active)
        label.style().unpolish(label)
        label.style().polish(label)
    def show_about(self):
        DialogsAbout(self).launch()
    def can_close(self):
        return True
    def close_window(self):
        if not self.can_close():
            return
        self.closed.emit()
        if self.manager:
            self.manager.remove(self)
        self.hide()
        self.deleteLater()
    def minimize(self):
        if self.manager:
            self.manager.minimize(self)
    def toggle_maximize(self):
        self.set_shaded(False)
        if self.maximized:
            self.maximized=False
            self.setGeometry(self.normal_geometry)
        else:
            self.normal_geometry=self.geometry()
            self.maximized=True
            self.fill_parent()
    def fill_parent(self):
        if self.maximized and self.parentWidget():
            self.setGeometry(self.parentWidget().rect())
    def set_shaded(self,shaded):
        if shaded == self.shaded:
            return
        self.shaded=shaded
        if shaded:
            self.shaded_height=self.height()
            self.stack.hide()
            self.setMinimumHeight(0)
            self.resize(self.width(),42)
        else:
            self.stack.show()
            self.setMinimumHeight(300)
            self.resize(self.width(),self.shaded_height)
    def show_smoke(self,with_size):
        self.stack.setCurrentWidget(self.smoke)
        self.smoke.size_label.setVisible(with_size)
        self.smoke.size_label.setText(
            f"{self.width()} x {self.height()}"
        )
    def hide_smoke(self):
        self.stack.setCurrentWidget(self.body)
    def bounded_geometry(self,rect):
        parent=self.parentWidget()
        if parent is None:
            return rect
        area=parent.rect()
        width=min(max(1,rect.width()),max(1,area.width()))
        height=min(max(1,rect.height()),max(1,area.height()))
        x=min(max(rect.x(),0),max(0,area.width()-width))
        y=min(max(rect.y(),0),max(0,area.height()-height))
        return QRect(x,y,width,height)
    def keep_inside(self):
        if self.parentWidget() is None or getattr(self, "_bounding",False):
            return
        self._bounding=True
        try:
            area=self.parentWidget().rect()
            self.setMinimumSize(min(300,max(1,area.width())),
                                0 if self.shaded else min(300,max(1,area.height())))
            target=self.bounded_geometry(self.geometry())
            if target != self.geometry():
                self.setGeometry(target)
        finally:
            self._bounding=False
    def move_inside(self,point):
        self.keep_inside()
        self.move(self.bounded_geometry(QRect(point,self.size())).topLeft())
    def edges_at(self,point):
        if self.maximized or self.shaded:
            return (0,0)
        horizontal=(
            -1 if point.x() < 8
            else 1 if point.x() > self.width() - 8
            else 0
        )
        vertical=(
            -1 if point.y() < 8
            else 1 if point.y() > self.height() - 8
            else 0
        )
        return (horizontal,vertical)
    def edge_cursor(self,edges):
        shapes=Qt.CursorShape
        if edges == (0,0):
            return None
        if edges[1] == 0:
            return shapes.SizeHorCursor
        if edges[0] == 0:
            return shapes.SizeVerCursor
        if edges[0] == edges[1]:
            return shapes.SizeFDiagCursor
        return shapes.SizeBDiagCursor
    def resized_geometry(self,delta):
        rect=QRect(self.press_geometry)
        horizontal,vertical=self.resize_edges
        area=self.parentWidget().rect()
        x,y=rect.x(),rect.y()
        right,bottom=x + rect.width(),y + rect.height()
        min_w,min_h=self.minimumWidth(),self.minimumHeight()
        if horizontal < 0:
            x=max(0,min(right-min_w,x+delta.x()))
        elif horizontal > 0:
            right=min(area.width(),max(x+min_w,right+delta.x()))
        if vertical < 0:
            y=max(0,min(bottom-min_h,y+delta.y()))
        elif vertical > 0:
            bottom=min(area.height(),max(y+min_h,bottom+delta.y()))
        return self.bounded_geometry(QRect(x,y,right-x,bottom-y))
    def mousePressEvent(self,event):
        edges=self.edges_at(event.position().toPoint())
        if edges != (0,0):
            self.resize_edges=edges
            self.press_position=event.globalPosition().toPoint()
            self.press_geometry=self.geometry()
    def mouseMoveEvent(self,event):
        if self.resize_edges is None:
            edges=self.edges_at(event.position().toPoint())
            shape=self.edge_cursor(edges)
            if shape is None:
                self.unsetCursor()
            else:
                self.setCursor(shape)
            return
        position=event.globalPosition().toPoint()
        delta=position - self.press_position
        self.setGeometry(self.resized_geometry(delta))
        self.show_smoke(True)
    def mouseReleaseEvent(self,event):
        self.resize_edges=None
        self.hide_smoke()
    def showEvent(self,event):
        mouse_apply(self.inner)
        super().showEvent(event)
class WindowsManager(QObject):
    changed=pyqtSignal()
    def __init__(self,host):
        super().__init__(host)
        self.host=host
        self.windows=[]
        self.active=None
        QApplication.instance().installEventFilter(self)
    def open(self,window):
        window.manager=self
        window.setParent(self.host)
        offset=30 + 24 * (len(self.windows) % 8)
        window.move(offset,offset)
        window.keep_inside()
        self.windows.append(window)
        window.title_changed.connect(self.changed.emit)
        window.show()
        self.activate(window)
        return window
    def activate(self,window):
        window.keep_inside()
        window.show()
        window.raise_()
        if window is self.active:
            return
        self.active=window
        for item in self.windows:
            item.set_active(item is window)
        focus=QApplication.focusWidget()
        if focus is None or not window.isAncestorOf(focus):
            window.setFocus()
        self.changed.emit()
    def activate_top(self):
        self.active=None
        visible=[
            item for item in self.host.children()
            if item in self.windows and not item.isHidden()
        ]
        if visible:
            self.activate(visible[-1])
        else:
            self.changed.emit()
    def minimize(self,window):
        window.hide()
        window.set_active(False)
        self.activate_top()
    def toggle(self,window):
        if window is self.active and not window.isHidden():
            self.minimize(window)
        else:
            self.activate(window)
    def remove(self,window):
        if window in self.windows:
            self.windows.remove(window)
        window.hide()
        self.activate_top()
    def owner_of(self,widget):
        while isinstance(widget,QWidget):
            if widget in self.windows:
                return widget
            widget=widget.parentWidget()
        return None
    def eventFilter(self,watched,event):
        kind=event.type()
        if kind == QEvent.Type.MouseButtonPress:
            window=self.owner_of(watched)
            if window is not None:
                self.activate(window)
        elif kind == QEvent.Type.Resize and watched is self.host:
            for window in self.windows:
                window.fill_parent()
                window.keep_inside()
        elif kind in (QEvent.Type.Move,QEvent.Type.Resize) and watched in self.windows:
            watched.keep_inside()
        return False
def windows_manager(host=None):
    if host is not None:
        current=getattr(windows_manager, "current",None)
        if current is None or current.host is not host:
            windows_manager.current=WindowsManager(host)
    return getattr(windows_manager, "current",None)