from time import monotonic
from PyQt6.QtCore import (
    QEvent,
    QObject,
    QPointF,
    QRectF,
    Qt,
    QVariantAnimation,
)
from PyQt6.QtGui import (
    QColor,
    QCursor,
    QPainter,
    QPen,
    QPixmap,
    QPolygonF,
)
from PyQt6.QtWidgets import QApplication,QCheckBox,QWidget
from i18n import i18n_text
from session import session_get,session_set
def mouse_styles():
    return ["default", "white", "black"]
def mouse_sizes():
    return [16,24,32,48,64]
def mouse_style():
    style=session_get("cursor_style")
    return style if style in mouse_styles() else "default"
def mouse_size():
    try:
        size=int(session_get("cursor_size"))
    except (TypeError,ValueError):
        return 24
    return size if size in mouse_sizes() else 24
def mouse_click_effect():
    return session_get("cursor_click_effect") == "1"
def mouse_colors(style):
    if style == "black":
        return QColor("#000000"),QColor("#ffffff")
    return QColor("#ffffff"),QColor("#000000")
def mouse_polygon(points):
    return QPolygonF([QPointF(x,y) for x,y in points])
def mouse_arrow():
    return mouse_polygon([
        (1,1),(1,19),(5.5,15),(8.5,22),
        (12,20.5),(9,14),(15,14),
    ])
def mouse_pen(color,width):
    pen=QPen(color,width)
    pen.setCapStyle(Qt.PenCapStyle.RoundCap)
    pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
    return pen
def mouse_lines(painter,points,fill,outline):
    polygon=mouse_polygon(points)
    painter.setPen(mouse_pen(outline,4))
    painter.drawPolyline(polygon)
    painter.setPen(mouse_pen(fill,2))
    painter.drawPolyline(polygon)
def mouse_double_arrow(painter,fill,outline,angle):
    painter.save()
    painter.translate(12,12)
    painter.rotate(angle)
    lines=[
        [(-9,0),(9,0)],
        [(-5,-4),(-9,0),(-5,4)],
        [(5,-4),(9,0),(5,4)],
    ]
    for points in lines:
        mouse_lines(painter,points,fill,outline)
    painter.restore()
def mouse_ibeam(painter,fill,outline):
    lines=[
        [(12,3),(12,21)],
        [(7,3),(17,3)],
        [(7,21),(17,21)],
    ]
    for points in lines:
        mouse_lines(painter,points,fill,outline)
def mouse_hand(painter,fill,outline,pointing=False):
    if pointing:
        points=[
            (8,2),(11,2),(11,10),
            (13,8),(16,9),(19,11),
            (20,15),(17,22),(9,22),
            (4,14),(5,12),(8,15),
        ]
    else:
        points=[
            (4,8),(7,8),(7,12),
            (8,3),(11,3),(11,10),
            (12,2),(15,3),(15,10),
            (17,5),(19,6),(19,13),
            (21,11),(22,14),(18,22),
            (9,22),(3,13),
        ]
    painter.setPen(mouse_pen(outline,1.5))
    painter.setBrush(fill)
    painter.drawPolygon(mouse_polygon(points))
def mouse_cross(painter,fill,outline):
    mouse_lines(
        painter,[(12,2),(12,22)],fill,outline
    )
    mouse_lines(
        painter,[(2,12),(22,12)],fill,outline
    )
def mouse_circle(painter,fill,outline):
    painter.setBrush(Qt.BrushStyle.NoBrush)
    painter.setPen(mouse_pen(outline,5))
    painter.drawEllipse(QRectF(4,4,16,16))
    painter.setPen(mouse_pen(fill,3))
    painter.drawEllipse(QRectF(4,4,16,16))
def mouse_draw(painter,shape,fill,outline):
    kinds=Qt.CursorShape
    if shape == kinds.ArrowCursor:
        painter.setPen(mouse_pen(outline,1.5))
        painter.setBrush(fill)
        painter.drawPolygon(mouse_arrow())
    elif shape == kinds.IBeamCursor:
        mouse_ibeam(painter,fill,outline)
    elif shape in (kinds.SizeHorCursor,kinds.SplitHCursor):
        mouse_double_arrow(painter,fill,outline,0)
    elif shape in (kinds.SizeVerCursor,kinds.SplitVCursor):
        mouse_double_arrow(painter,fill,outline,90)
    elif shape == kinds.SizeFDiagCursor:
        mouse_double_arrow(painter,fill,outline,45)
    elif shape == kinds.SizeBDiagCursor:
        mouse_double_arrow(painter,fill,outline,-45)
    elif shape == kinds.SizeAllCursor:
        mouse_double_arrow(painter,fill,outline,0)
        mouse_double_arrow(painter,fill,outline,90)
    elif shape == kinds.PointingHandCursor:
        mouse_hand(painter,fill,outline,True)
    elif shape in (kinds.OpenHandCursor,kinds.ClosedHandCursor):
        mouse_hand(painter,fill,outline)
    elif shape == kinds.CrossCursor:
        mouse_cross(painter,fill,outline)
    elif shape in (kinds.WaitCursor,kinds.BusyCursor):
        mouse_circle(painter,fill,outline)
    elif shape == kinds.ForbiddenCursor:
        mouse_circle(painter,fill,outline)
        mouse_lines(
            painter,[(6,6),(18,18)],fill,outline
        )
    else:
        return False
    return True
def mouse_pixmap(style,size,shape=Qt.CursorShape.ArrowCursor):
    pixmap=QPixmap(size,size)
    pixmap.fill(Qt.GlobalColor.transparent)
    fill,outline=mouse_colors(style)
    painter=QPainter(pixmap)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.scale(size / 24,size / 24)
    supported=mouse_draw(painter,shape,fill,outline)
    painter.end()
    return pixmap if supported else QPixmap()
def mouse_hotspot(shape,size):
    kinds=Qt.CursorShape
    if shape == kinds.ArrowCursor:
        point=(1,1)
    elif shape == kinds.PointingHandCursor:
        point=(9,2)
    else:
        point=(12,12)
    return tuple(round(value * size / 24) for value in point)
def mouse_build_cursor(style,size,shape):
    pixmap=mouse_pixmap(style,size,shape)
    if pixmap.isNull():
        return QCursor(shape)
    x,y=mouse_hotspot(shape,size)
    return QCursor(pixmap,x,y)
class MouseClickEffect(QWidget):
    def __init__(self,parent,point):
        super().__init__(parent)
        self.progress=0.0
        self.setAttribute(
            Qt.WidgetAttribute.WA_TransparentForMouseEvents
        )
        self.setAttribute(
            Qt.WidgetAttribute.WA_NoSystemBackground
        )
        self.setFixedSize(72,72)
        self.move(point.x() - 36,point.y() - 36)
        self.animation=QVariantAnimation(self)
        self.animation.setStartValue(0.0)
        self.animation.setEndValue(1.0)
        self.animation.setDuration(350)
        self.animation.valueChanged.connect(self.animate)
        self.animation.finished.connect(self.deleteLater)
        self.show()
        self.raise_()
        self.animation.start()
    def animate(self,value):
        self.progress=float(value)
        self.update()
    def paintEvent(self,event):
        painter=QPainter(self)
        painter.setRenderHint(
            QPainter.RenderHint.Antialiasing
        )
        radius=5 + 24 * self.progress
        opacity=max(0,round(255 * (1 - self.progress)))
        painter.setPen(
            QPen(QColor(255,30,30,opacity),3)
        )
        painter.setBrush(
            QColor(255,30,30,opacity // 5)
        )
        painter.drawEllipse(
            QPointF(36,36),radius,radius
        )
class MouseController(QObject):
    def __init__(self,application):
        super().__init__(application)
        self.style=mouse_style()
        self.size=mouse_size()
        self.effect=mouse_click_effect()
        self.cursors={}
        self.applying=False
        self.last_click=None
        self.last_time=0.0
        application.installEventFilter(self)
    def cursor(self,shape):
        if shape not in self.cursors:
            self.cursors[shape]=mouse_build_cursor(
                self.style,self.size,shape
            )
        return self.cursors[shape]
    def original_shape(self,widget,force=False):
        explicit=widget.testAttribute(
            Qt.WidgetAttribute.WA_SetCursor
        )
        stored=widget.property("thunderMouseShape")
        if not explicit:
            widget.setProperty("thunderMouseShape",None)
            if force or widget.isWindow():
                return Qt.CursorShape.ArrowCursor
            return None
        shape=widget.cursor().shape()
        if shape == Qt.CursorShape.BitmapCursor:
            if stored is None:
                return None
            return Qt.CursorShape(stored)
        return shape
    def apply(self,widget,force=False):
        if self.applying:
            return
        self.applying=True
        try:
            shape=self.original_shape(widget,force)
            if shape is None:
                return
            cursor=self.cursor(shape)
            if cursor.shape() != Qt.CursorShape.BitmapCursor:
                return
            widget.setProperty(
                "thunderMouseShape",shape.value
            )
            widget.setCursor(cursor)
        finally:
            self.applying=False
    def apply_all(self):
        for widget in QApplication.allWidgets():
            self.apply(widget)
    def configure(self,style,size):
        self.style=style
        self.size=size
        self.cursors.clear()
        self.apply_all()
    def show_click(self,widget,event):
        if not self.effect:
            return
        point=event.globalPosition().toPoint()
        stamp=(
            event.timestamp(),
            point.x(),
            point.y(),
            event.button(),
        )
        now=monotonic()
        if stamp == self.last_click:
            if now - self.last_time < 0.03:
                return
        self.last_click=stamp
        self.last_time=now
        host=widget.window()
        local=host.mapFromGlobal(point)
        MouseClickEffect(host,local)
    def eventFilter(self,watched,event):
        if not isinstance(watched,QWidget):
            return False
        kind=event.type()
        if kind in (QEvent.Type.Show,QEvent.Type.CursorChange):
            self.apply(watched)
        elif kind in (
            QEvent.Type.MouseButtonPress,
            QEvent.Type.MouseButtonDblClick,
        ):
            self.show_click(watched,event)
        return False
def mouse_controller():
    if not hasattr(mouse_controller, "instance"):
        mouse_controller.instance=MouseController(
            QApplication.instance()
        )
    return mouse_controller.instance
def mouse_cursor(shape=Qt.CursorShape.ArrowCursor):
    return mouse_controller().cursor(shape)
def mouse_apply(widget):
    mouse_controller().apply(widget,True)
def mouse_apply_all():
    mouse_controller().apply_all()
def mouse_set(style,size):
    if style not in mouse_styles() or size not in mouse_sizes():
        return
    session_set("cursor_style",style)
    session_set("cursor_size",size)
    mouse_controller().configure(style,size)
def mouse_set_click_effect(enabled):
    session_set("cursor_click_effect",int(enabled))
    mouse_controller().effect=bool(enabled)
def mouse_settings_setup():
    import settings
    original=settings.settings_mouse_tab
    def build():
        page=original()
        checkbox=QCheckBox(i18n_text("Click effect"))
        checkbox.setChecked(mouse_click_effect())
        checkbox.toggled.connect(mouse_set_click_effect)
        page.layout().addRow(checkbox)
        return page
    settings.settings_mouse_tab=build
def mouse_setup():
    mouse_controller()
    mouse_settings_setup()
    mouse_apply_all()