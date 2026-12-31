"""Paint the current pointer into a captured image before cropping or encoding."""
from PyQt6.QtCore import QPointF,Qt
from PyQt6.QtGui import QColor,QCursor,QPainter,QPainterPath,QPen
from PyQt6.QtWidgets import QApplication
def cursor_capture_sample():
    position=QCursor.pos()
    cursor=QApplication.overrideCursor()
    if cursor is None:
        widget=QApplication.widgetAt(position)
        cursor=widget.cursor() if widget is not None else QCursor(Qt.CursorShape.ArrowCursor)
    return position,QCursor(cursor)
def cursor_capture_arrow(painter):
    path=QPainterPath()
    path.moveTo(0.,0.)
    path.lineTo(0.,19.)
    path.lineTo(5.3,14.)
    path.lineTo(9.8,23.)
    path.lineTo(13.1,21.3)
    path.lineTo(8.7,12.7)
    path.lineTo(16.6,12.7)
    path.closeSubpath()
    painter.setPen(QPen(QColor("#161616"),1.5))
    painter.setBrush(QColor("#ffffff"))
    painter.drawPath(path)
def cursor_capture_lines(painter,segments):
    for color,width in (("#151515",3.4),("#ffffff",1.4)):
        pen=QPen(QColor(color),width)
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        painter.setPen(pen)
        for x0,y0,x1,y1 in segments:
            painter.drawLine(QPointF(x0,y0),QPointF(x1,y1))
def cursor_capture_standard(painter,shape):
    shapes=Qt.CursorShape
    if shape == shapes.IBeamCursor:
        cursor_capture_lines(painter,((0,-9,0,9),(-4,-9,4,-9),(-4,9,4,9)))
    elif shape == shapes.CrossCursor:
        cursor_capture_lines(painter,((-10,0,10,0),(0,-10,0,10)))
    elif shape in (shapes.SizeHorCursor,shapes.SizeVerCursor,
                   shapes.SizeFDiagCursor,shapes.SizeBDiagCursor,shapes.SizeAllCursor):
        painter.save()
        try:
            if shape == shapes.SizeVerCursor:painter.rotate(90)
            if shape == shapes.SizeFDiagCursor:painter.rotate(45)
            if shape == shapes.SizeBDiagCursor:painter.rotate(-45)
            horizontal=((-10,0,10,0),(-10,0,-5,-5),(-10,0,-5,5),
                        (10,0,5,-5),(10,0,5,5))
            cursor_capture_lines(painter,horizontal)
            if shape == shapes.SizeAllCursor:
                painter.rotate(90)
                cursor_capture_lines(painter,horizontal)
        finally:
            painter.restore()
    else:
        cursor_capture_arrow(painter)
def cursor_capture_paint(image,global_rect,sample=None):
    if image.isNull() or global_rect.isEmpty():
        return image
    position,cursor=sample if sample is not None else cursor_capture_sample()
    if not global_rect.contains(position) or cursor.shape() == Qt.CursorShape.BlankCursor:
        return image
    dpr=max(1e-6,float(image.devicePixelRatio()))
    sx=image.width()/dpr/global_rect.width()
    sy=image.height()/dpr/global_rect.height()
    painter=QPainter(image)
    try:
        painter.setRenderHint(QPainter.RenderHint.Antialiasing,True)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform,True)
        painter.scale(sx,sy)
        point=position-global_rect.topLeft()
        painter.translate(point.x(),point.y())
        pixmap=cursor.pixmap()
        if not pixmap.isNull():
            hotspot=cursor.hotSpot()
            painter.drawPixmap(QPointF(-hotspot.x(),-hotspot.y()),pixmap)
        else:
            cursor_capture_standard(painter,cursor.shape())
    finally:
        painter.end()
    return image
