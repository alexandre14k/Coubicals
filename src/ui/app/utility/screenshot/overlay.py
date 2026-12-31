from PyQt6.QtCore import Qt,QPoint,QRect,pyqtSignal
from PyQt6.QtGui import QColor,QPainter,QPen
from PyQt6.QtWidgets import QWidget
from i18n import i18n_app
i18n_text=i18n_app('utility/screenshot')
class ScreenshotOverlay(QWidget):
    finished=pyqtSignal(object)
    def __init__(self,screen,snapshot):
        super().__init__()
        self.screen_target=screen
        self.snapshot=snapshot
        self.selection=QRect()
        self.original=QRect()
        self.anchor=QPoint()
        self.mode=None
        self.handle=(0,0)
        self.setWindowFlags(
            Qt.WindowType.Tool
            | Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
        )
        self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        self.setMouseTracking(True)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setCursor(Qt.CursorShape.CrossCursor)
        self.setGeometry(screen.geometry())
    def launch(self):
        self.winId()
        self.windowHandle().setScreen(self.screen_target)
        self.setGeometry(self.screen_target.geometry())
        self.showFullScreen()
        self.raise_()
        self.activateWindow()
        self.setFocus()
    def bounded_point(self,point):
        return QPoint(
            min(max(point.x(),0),self.width()),
            min(max(point.y(),0),self.height()),
        )
    def rectangle(self,first,second):
        return QRect(
            min(first.x(),second.x()),
            min(first.y(),second.y()),
            abs(first.x() - second.x()),
            abs(first.y() - second.y()),
        )
    def handles(self):
        if self.selection.isEmpty():
            return []
        area=self.selection
        left=area.x()
        top=area.y()
        right=left + area.width()
        bottom=top + area.height()
        cx=(left + right) // 2
        cy=(top + bottom) // 2
        return [
            ((-1,-1),QPoint(left,top)),
            ((1,-1),QPoint(right,top)),
            ((-1,1),QPoint(left,bottom)),
            ((1,1),QPoint(right,bottom)),
            ((0,-1),QPoint(cx,top)),
            ((0,1),QPoint(cx,bottom)),
            ((-1,0),QPoint(left,cy)),
            ((1,0),QPoint(right,cy)),
        ]
    def handle_at(self,point):
        for direction,position in self.handles():
            area=QRect(
                position.x() - 6,position.y() - 6,13,13,
            )
            if area.contains(point):
                return direction
        return None
    def move_selection(self,point):
        delta=point - self.anchor
        width=self.original.width()
        height=self.original.height()
        x=self.original.x() + delta.x()
        y=self.original.y() + delta.y()
        x=min(max(x,0),self.width() - width)
        y=min(max(y,0),self.height() - height)
        self.selection=QRect(x,y,width,height)
    def resize_selection(self,point):
        dx=point.x() - self.anchor.x()
        dy=point.y() - self.anchor.y()
        left=self.original.x()
        top=self.original.y()
        right=left + self.original.width()
        bottom=top + self.original.height()
        horizontal,vertical=self.handle
        if horizontal < 0:
            left=min(max(left + dx,0),right - 1)
        elif horizontal > 0:
            right=max(min(right + dx,self.width()),left + 1)
        if vertical < 0:
            top=min(max(top + dy,0),bottom - 1)
        elif vertical > 0:
            bottom=max(min(bottom + dy,self.height()),top + 1)
        self.selection=QRect(
            left,top,right - left,bottom - top,
        )
    def update_cursor(self,point):
        handle=self.handle_at(point)
        if handle in ((-1,-1),(1,1)):
            shape=Qt.CursorShape.SizeFDiagCursor
        elif handle in ((1,-1),(-1,1)):
            shape=Qt.CursorShape.SizeBDiagCursor
        elif handle in ((-1,0),(1,0)):
            shape=Qt.CursorShape.SizeHorCursor
        elif handle in ((0,-1),(0,1)):
            shape=Qt.CursorShape.SizeVerCursor
        elif self.selection.contains(point):
            shape=Qt.CursorShape.SizeAllCursor
        else:
            shape=Qt.CursorShape.CrossCursor
        self.setCursor(shape)
    def pixel_rect(self):
        if self.selection.isEmpty():
            return QRect()
        sx=self.snapshot.width() / max(self.width(),1)
        sy=self.snapshot.height() / max(self.height(),1)
        area=self.selection
        left=round(area.x() * sx)
        top=round(area.y() * sy)
        right=round((area.x() + area.width()) * sx)
        bottom=round((area.y() + area.height()) * sy)
        return QRect(
            left,top,right - left,bottom - top,
        ).intersected(self.snapshot.rect())
    def draw_dimensions(self,painter):
        area=self.pixel_rect()
        if area.isEmpty():
            return
        text = f"{area.width()} × {area.height()} px"
        metrics=painter.fontMetrics()
        width=metrics.horizontalAdvance(text) + 18
        height=metrics.height() + 10
        x=self.selection.center().x() - width // 2
        y=self.selection.top() - height - 12
        if y < 0:
            y=self.selection.bottom() + 12
        x=min(max(x,0),max(self.width() - width,0))
        y=min(max(y,0),max(self.height() - height,0))
        area=QRect(x,y,width,height)
        painter.fillRect(area,QColor(20,20,20,225))
        painter.setPen(QColor("white"))
        painter.drawText(area,Qt.AlignmentFlag.AlignCenter,text)
    def draw_instructions(self,painter):
        text=i18n_text("Enter to confirm, Esc to cancel")
        metrics=painter.fontMetrics()
        width=metrics.horizontalAdvance(text) + 24
        height=metrics.height() + 12
        x=max((self.width() - width) // 2,0)
        y=max(self.height() - height - 16,0)
        area=QRect(x,y,width,height)
        painter.fillRect(area,QColor(20,20,20,225))
        painter.setPen(QColor("white"))
        painter.drawText(area,Qt.AlignmentFlag.AlignCenter,text)
    def draw_selection(self,painter):
        if self.selection.isEmpty():
            return
        painter.save()
        painter.setClipRect(self.selection)
        painter.drawPixmap(self.rect(),self.snapshot)
        painter.restore()
        painter.setPen(QPen(QColor("white"),1))
        painter.drawRect(self.selection.adjusted(0,0,-1,-1))
        for _,position in self.handles():
            area=QRect(
                position.x() - 4,position.y() - 4,8,8,
            )
            painter.fillRect(area,QColor("white"))
            painter.setPen(QPen(QColor("#303030"),1))
            painter.drawRect(area)
        self.draw_dimensions(painter)
    def paintEvent(self,event):
        painter=QPainter(self)
        try:
            painter.drawPixmap(self.rect(),self.snapshot)
            painter.fillRect(self.rect(),QColor(0,0,0,145))
            self.draw_selection(painter)
            self.draw_instructions(painter)
        finally:
            painter.end()
    def mousePressEvent(self,event):
        if event.button() != Qt.MouseButton.LeftButton:
            return
        point=self.bounded_point(event.position().toPoint())
        self.anchor=point
        self.original=QRect(self.selection)
        handle=self.handle_at(point)
        if handle is not None:
            self.mode= "resize"
            self.handle=handle
        elif self.selection.contains(point):
            self.mode= "move"
        else:
            self.mode= "draw"
            self.selection=QRect()
        self.update()
    def mouseMoveEvent(self,event):
        point=self.bounded_point(event.position().toPoint())
        if self.mode == "draw":
            self.selection=self.rectangle(self.anchor,point)
        elif self.mode == "move":
            self.move_selection(point)
        elif self.mode == "resize":
            self.resize_selection(point)
        else:
            self.update_cursor(point)
        self.update()
    def mouseReleaseEvent(self,event):
        if event.button() != Qt.MouseButton.LeftButton:
            return
        self.mouseMoveEvent(event)
        self.mode=None
        self.update_cursor(event.position().toPoint())
        self.update()
    def confirm(self):
        rectangle=self.pixel_rect()
        if rectangle.isEmpty():
            return
        image=self.snapshot.copy(rectangle).toImage()
        image.setDevicePixelRatio(1.0)
        self.hide()
        self.finished.emit(image)
        self.close()
    def abort(self):
        self.hide()
        self.finished.emit(None)
        self.close()
    def keyPressEvent(self,event):
        key=event.key()
        if key == Qt.Key.Key_Escape:
            self.abort()
        elif key in (Qt.Key.Key_Return,Qt.Key.Key_Enter):
            self.confirm()
        else:
            super().keyPressEvent(event)
