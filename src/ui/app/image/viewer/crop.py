from math import ceil,floor
from PyQt6.QtCore import QPointF,QRect,QRectF,Qt,pyqtSignal
from PyQt6.QtGui import QColor,QImage,QPainter,QPen
from PyQt6.QtWidgets import QWidget
def viewer_crop_clamp(value,low,high):
    return min(max(value,low),high)
def viewer_crop_bounds(x0,y0,x1,y1,width,height):
    return (
        viewer_crop_clamp(min(x0,x1),0,width),
        viewer_crop_clamp(min(y0,y1),0,height),
        viewer_crop_clamp(max(x0,x1),0,width),
        viewer_crop_clamp(max(y0,y1),0,height),
    )
def viewer_crop_move(bounds,dx,dy,width,height):
    left,top,right,bottom=bounds
    dx=viewer_crop_clamp(dx,-left,width - right)
    dy=viewer_crop_clamp(dy,-top,height - bottom)
    return left + dx,top + dy,right + dx,bottom + dy
def viewer_crop_resize(bounds,edges,dx,dy,width,height):
    left,top,right,bottom=bounds
    if "l" in edges:
        left=viewer_crop_clamp(left + dx,0,right - 1)
    if "r" in edges:
        right=viewer_crop_clamp(right + dx,left + 1,width)
    if "t" in edges:
        top=viewer_crop_clamp(top + dy,0,bottom - 1)
    if "b" in edges:
        bottom=viewer_crop_clamp(bottom + dy,top + 1,height)
    return left,top,right,bottom
class ViewerCanvas(QWidget):
    crop_changed=pyqtSignal()
    def __init__(self):
        super().__init__()
        self.image=QImage()
        self.zoom=1.0
        self.crop_enabled=False
        self.selection=None
        self.drag_origin=None
        self.drag_selection=None
        self.drag_mode=None
        self.setMouseTracking(True)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.resize(1,1)
    def show_image(self,image,zoom):
        self.image=QImage(image)
        self.cancel_crop()
        self.apply_zoom(zoom)
    def apply_zoom(self,zoom):
        self.zoom=viewer_crop_clamp(float(zoom),0.05,16.0)
        self.resize(max(1,round(self.image.width() * self.zoom)),
                    max(1,round(self.image.height() * self.zoom)))
        self.update()
    def begin_crop(self):
        if self.image.isNull():
            return
        self.crop_enabled=True
        self.selection=None
        self.drag_origin=self.drag_selection=self.drag_mode=None
        self.setFocus()
        self.setCursor(Qt.CursorShape.CrossCursor)
        self.update()
        self.crop_changed.emit()
    def cancel_crop(self):
        previous=self.crop_enabled or self.selection is not None
        self.crop_enabled=False
        self.selection=None
        self.drag_origin=self.drag_selection=self.drag_mode=None
        self.unsetCursor()
        self.update()
        if previous:
            self.crop_changed.emit()
    def crop_pixels(self):
        if self.selection is None or self.image.isNull():
            return QRect()
        left,top,right,bottom=self.selection
        if right <= left or bottom <= top:
            return QRect()
        x0=max(0,floor(left))
        y0=max(0,floor(top))
        x1=min(self.image.width(),ceil(right))
        y1=min(self.image.height(),ceil(bottom))
        return QRect(x0,y0,x1 - x0,y1 - y0)
    def image_point(self,point):
        return QPointF(
            viewer_crop_clamp(point.x() * self.image.width() / max(self.width(),1),
                              0,self.image.width()),
            viewer_crop_clamp(point.y() * self.image.height() / max(self.height(),1),
                              0,self.image.height()),
        )
    def view_selection(self):
        rect=self.crop_pixels()
        if rect.isEmpty():
            return QRectF()
        sx=self.width() / max(self.image.width(),1)
        sy=self.height() / max(self.image.height(),1)
        return QRectF(rect.x() * sx,rect.y() * sy,
                      rect.width() * sx,rect.height() * sy)
    def hit_mode(self,point):
        rect=self.view_selection()
        if rect.isEmpty():
            return "new"
        x,y=point.x(),point.y()
        margin=7
        horizontal= ""
        vertical= ""
        if rect.top() - margin <= y <= rect.bottom() + margin:
            left,right=abs(x - rect.left()),abs(x - rect.right())
            if min(left,right) <= margin:
                horizontal= "l" if left <= right else "r"
        if rect.left() - margin <= x <= rect.right() + margin:
            top,bottom=abs(y - rect.top()),abs(y - rect.bottom())
            if min(top,bottom) <= margin:
                vertical= "t" if top <= bottom else "b"
        if horizontal or vertical:
            return horizontal + vertical
        return "move" if rect.contains(point) else "new"
    def update_cursor(self,mode):
        shape=Qt.CursorShape
        self.setCursor({
            "move":shape.SizeAllCursor,
            "l":shape.SizeHorCursor, "r":shape.SizeHorCursor,
            "t":shape.SizeVerCursor, "b":shape.SizeVerCursor,
            "lt":shape.SizeFDiagCursor, "rb":shape.SizeFDiagCursor,
            "lb":shape.SizeBDiagCursor, "rt":shape.SizeBDiagCursor,
        }.get(mode,shape.CrossCursor))
    def mousePressEvent(self,event):
        if not self.crop_enabled or event.button() != Qt.MouseButton.LeftButton:
            super().mousePressEvent(event)
            return
        self.drag_mode=self.hit_mode(event.position())
        self.drag_origin=self.image_point(event.position())
        self.drag_selection=self.selection
        if self.drag_mode == "new":
            x,y=self.drag_origin.x(),self.drag_origin.y()
            self.selection=(x,y,x,y)
            self.crop_changed.emit()
            self.update()
        self.update_cursor(self.drag_mode)
        event.accept()
    def update_selection(self,point):
        point=self.image_point(point)
        x,y=point.x(),point.y()
        start=self.drag_origin
        dx,dy=x - start.x(),y - start.y()
        width,height=self.image.width(),self.image.height()
        if self.drag_mode == "new":
            bounds=viewer_crop_bounds(start.x(),start.y(),x,y,width,height)
        elif self.drag_mode == "move":
            bounds=viewer_crop_move(self.drag_selection,dx,dy,width,height)
        else:
            bounds=viewer_crop_resize(self.drag_selection,self.drag_mode,
                                        dx,dy,width,height)
        if bounds != self.selection:
            self.selection=bounds
            self.update()
            self.crop_changed.emit()
    def mouseMoveEvent(self,event):
        if not self.crop_enabled:
            super().mouseMoveEvent(event)
            return
        if self.drag_origin is not None and event.buttons() & Qt.MouseButton.LeftButton:
            self.update_selection(event.position())
        else:
            self.update_cursor(self.hit_mode(event.position()))
        event.accept()
    def mouseReleaseEvent(self,event):
        if self.crop_enabled and event.button() == Qt.MouseButton.LeftButton:
            if self.drag_origin is not None:
                self.update_selection(event.position())
            pixels=self.crop_pixels()
            self.selection=None if pixels.isEmpty() else (
                pixels.x(),pixels.y(),
                pixels.x() + pixels.width(),pixels.y() + pixels.height(),
            )
            self.drag_origin=self.drag_selection=self.drag_mode=None
            self.update()
            self.crop_changed.emit()
            self.update_cursor(self.hit_mode(event.position()))
            event.accept()
            return
        super().mouseReleaseEvent(event)
    def keyPressEvent(self,event):
        if self.crop_enabled and event.key() == Qt.Key.Key_Escape:
            self.cancel_crop()
            event.accept()
            return
        super().keyPressEvent(event)
    def paint_crop(self,painter):
        selected=self.view_selection()
        area=QRectF(self.rect())
        smoke=QColor(0,0,0,140)
        if selected.isEmpty():
            painter.fillRect(area,smoke)
            return
        for rect in (
            QRectF(0,0,area.width(),selected.top()),
            QRectF(0,selected.bottom(),area.width(),area.height() - selected.bottom()),
            QRectF(0,selected.top(),selected.left(),selected.height()),
            QRectF(selected.right(),selected.top(),
                   area.width() - selected.right(),selected.height()),
        ):
            if not rect.isEmpty():
                painter.fillRect(rect,smoke)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.setPen(QPen(QColor("#ffffff"),1))
        painter.drawRect(selected)
        painter.setBrush(QColor("#ffffff"))
        painter.setPen(QPen(QColor("#303030"),1))
        for x in (selected.left(),selected.center().x(),selected.right()):
            for y in (selected.top(),selected.center().y(),selected.bottom()):
                if x == selected.center().x() and y == selected.center().y():
                    continue
                painter.drawRect(QRectF(x - 3,y - 3,6,6))
        pixels=self.crop_pixels()
        label = f"{pixels.width()} x {pixels.height()} px"
        metrics=painter.fontMetrics()
        width=metrics.horizontalAdvance(label) + 10
        height=metrics.height() + 6
        x=viewer_crop_clamp(selected.left() + 8,0,max(0,area.width() - width))
        y=viewer_crop_clamp(selected.top() + 8,0,max(0,area.height() - height))
        box=QRectF(x,y,width,height)
        painter.fillRect(box,QColor(30,30,30,210))
        painter.setPen(QColor("#ffffff"))
        painter.drawText(box,Qt.AlignmentFlag.AlignCenter,label)
    def paintEvent(self,event):
        if self.image.isNull():
            return
        painter=QPainter(self)
        try:
            painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform,self.zoom < 1)
            painter.drawImage(QRectF(self.rect()),self.image,QRectF(self.image.rect()))
            if self.crop_enabled:
                self.paint_crop(painter)
        finally:
            painter.end()
