from PyQt6.QtCore import QEvent,QObject,QPoint,QRect,Qt,QTimer
from PyQt6.QtWidgets import QApplication,QFrame,QMenu,QScrollArea,QSizePolicy,QWidget
from PyQt6 import sip
from i18n import i18n_text
from session import session_get,session_set
PANEL_NEUTRAL_STYLE = """
#taskbar QPushButton, #taskbar QToolButton,
#taskbar QPushButton:hover, #taskbar QToolButton:hover,
#taskbar QPushButton:focus, #taskbar QToolButton:focus,
#taskbar QPushButton:pressed, #taskbar QToolButton:pressed,
#taskbar QPushButton:checked, #taskbar QToolButton:checked {
    background: transparent;
    border-color: transparent;
    outline: none;
}
"""
class PanelPlacement(QObject):
    def __init__(self,app):
        super().__init__(app)
        self.bar=None
        self.wrapper=None
        self.pending=False
    def find_bar(self,widget):
        while isinstance(widget,QWidget):
            if isinstance(widget,QMenu):
                return None
            if widget is self.wrapper or widget.objectName() == "taskbar":
                return self.bar if widget is self.wrapper else widget
            widget=widget.parentWidget()
        return None
    def schedule(self):
        if not self.pending:
            self.pending=True
            QTimer.singleShot(0,self.resize_panel)
    def eventFilter(self,watched,event):
        kind=event.type()
        if kind == QEvent.Type.Show and isinstance(watched,QWidget):
            if watched.objectName() == "taskbar" and self.bar is not watched:
                self.bar=watched
                QTimer.singleShot(0,self.restore)
        if self.wrapper is not None and not sip.isdeleted(self.wrapper):
            if ((kind == QEvent.Type.Resize and watched is self.wrapper.parentWidget())
                    or (kind == QEvent.Type.LayoutRequest and watched is self.bar)):
                self.schedule()
        if kind == QEvent.Type.ContextMenu:
            if isinstance(watched,QWidget) and watched.objectName() == "desktopRecorder":
                return False
            bar=self.find_bar(watched)
            if bar is not None and self.wrapper is not None:
                self.context(event.globalPos())
                return True
        if kind == QEvent.Type.Wheel and self.wrapper is not None:
            if self.find_bar(watched) is self.bar:
                delta=event.angleDelta()
                if delta.x() or event.modifiers() & Qt.KeyboardModifier.ShiftModifier:
                    scroll=self.wrapper.horizontalScrollBar()
                    scroll.setValue(scroll.value() - (delta.x() or delta.y()))
                    return True
        return False
    def restore(self):
        bar=self.bar
        if bar is None or sip.isdeleted(bar) or bar.parentWidget() is None:
            return
        from ui.recorder import recorder_attach
        recorder_attach(bar)
        if PANEL_NEUTRAL_STYLE not in bar.styleSheet():
            bar.setStyleSheet(bar.styleSheet() + PANEL_NEUTRAL_STYLE)
        if self.wrapper is None or sip.isdeleted(self.wrapper):
            parent=bar.parentWidget()
            layout=parent.layout()
            if layout is None or not hasattr(layout, "insertWidget"):
                return
            index=layout.indexOf(bar)
            if index < 0:
                return
            height=bar.height() if bar.minimumHeight() != bar.maximumHeight() else bar.minimumHeight()
            self.wrapper=QScrollArea(parent)
            self.wrapper.setObjectName("taskbarWidthWrapper")
            self.wrapper.setFrameShape(QFrame.Shape.NoFrame)
            self.wrapper.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            self.wrapper.setWidgetResizable(True)
            self.wrapper.setSizePolicy(QSizePolicy.Policy.Expanding,QSizePolicy.Policy.Fixed)
            self.wrapper.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
            self.wrapper.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
            self.wrapper.setFixedHeight(max(1,height))
            self.wrapper.setToolTip(i18n_text("Shift+wheel to scroll hidden taskbar items"))
            layout.removeWidget(bar)
            self.wrapper.setWidget(bar)
            layout.insertWidget(index,self.wrapper,0)
            self.wrapper.show()
            bar.show()
        self.place(session_get("taskbar_position") or "bottom")
        for key in ("taskbar_half_width", "taskbar_compact"):
            if session_get(key) == "1":
                session_set(key, "0")
    def place(self,position):
        panel=self.wrapper
        if panel is None or sip.isdeleted(panel) or panel.parentWidget() is None:
            return
        layout=panel.parentWidget().layout()
        if layout is None or not hasattr(layout, "insertWidget"):
            return
        index=layout.indexOf(panel)
        if index < 0:
            return
        desired=0 if position == "top" else layout.count() - 1
        if index != desired:
            layout.removeWidget(panel)
            layout.insertWidget(0 if position == "top" else layout.count(),panel,0)
        session_set("taskbar_position",position)
        self.resize_panel()
    def resize_panel(self):
        self.pending=False
        panel=self.wrapper
        if panel is None or sip.isdeleted(panel) or panel.parentWidget() is None:
            return
        layout=panel.parentWidget().layout()
        if layout is None:
            return
        panel.setMinimumWidth(0)
        panel.setMaximumWidth(16777215)
        layout.setAlignment(panel,Qt.AlignmentFlag(0))
        if self.bar is not None and not sip.isdeleted(self.bar):
            minimum=max(0,self.bar.minimumSizeHint().width())
            if self.bar.minimumWidth() != minimum:
                self.bar.setMinimumWidth(minimum)
    def context(self,position):
        menu=QMenu(self.bar)
        for side in ("top", "bottom"):
            action=menu.addAction(i18n_text("Move to " + side))
            action.setCheckable(True)
            action.setChecked((session_get("taskbar_position") or "bottom") == side)
            action.triggered.connect(lambda checked=False,s=side:self.place(s))
        if hasattr(self.bar,"add_task_options"):
            menu.addSeparator()
            self.bar.add_task_options(menu)
        menu.aboutToHide.connect(menu.deleteLater)
        menu.popup(position)
def panel_setup():
    app=QApplication.instance()
    if app is not None and not hasattr(panel_setup, "filter"):
        panel_setup.filter=PanelPlacement(app)
        app.installEventFilter(panel_setup.filter)
def panel_popup_position(widget,size,right=False,gap=0):
    origin=widget.mapToGlobal(QPoint(0,0))
    screen=QApplication.screenAt(origin) or widget.screen()
    bounds=screen.availableGeometry()
    from core import core_instance
    desktop=getattr(getattr(core_instance(), "window",None), "desktop",None)
    if desktop is not None:
        desktop_rect=QRect(desktop.mapToGlobal(QPoint()),desktop.size())
        visible=bounds.intersected(desktop_rect)
        if not visible.isEmpty():
            bounds=visible
    x=origin.x() + (widget.width() - size.width() if right else 0)
    if session_get("taskbar_position") == "top":
        y=origin.y() + widget.height() + gap
    else:
        y=origin.y() - size.height() - gap
    return QPoint(max(bounds.left(),min(x,bounds.right() - size.width() + 1)),
                  max(bounds.top(),min(y,bounds.bottom() - size.height() + 1)))
