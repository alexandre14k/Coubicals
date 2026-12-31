from collections import OrderedDict
from PyQt6.QtCore import QPoint,QRect,QSize,Qt
from PyQt6.QtGui import QColor,QFont,QIcon,QImage,QPainter,QPen,QPixmap,QPolygon
from session import session_get
BLUE=(38,114,189)
BLUE_DARK=(17,63,130)
BLUE_LIGHT=(112,184,246)
_cache=OrderedDict()
def action_icon(source):
    if source.isNull():
        return source
    color=QColor("#ffffff" if session_get("theme") == "dark" else "#000000")
    result=QIcon()
    for size in (16,20,24,32,48,64):
        pixmap=source.pixmap(QSize(size,size))
        if pixmap.isNull():
            continue
        painter=QPainter(pixmap)
        try:
            painter.setCompositionMode(QPainter.CompositionMode.CompositionMode_SourceIn)
            painter.fillRect(pixmap.rect(),color)
        finally:
            painter.end()
        result.addPixmap(pixmap)
    return result if not result.isNull() else source
def blue_icon(source,key=None):
    if source.isNull():
        return source
    key=("blue",key if key is not None else source.cacheKey())
    if key in _cache:
        _cache.move_to_end(key)
        return QIcon(_cache[key])
    result=QIcon()
    for size in (16,24,32,48,64,96,128):
        pixmap=source.pixmap(QSize(size,size))
        if pixmap.isNull():
            continue
        image=pixmap.toImage().convertToFormat(QImage.Format.Format_ARGB32)
        values=[]
        low,high=255,0
        for y in range(image.height()):
            for x in range(image.width()):
                pixel=image.pixel(x,y)
                alpha=(pixel >> 24) & 255
                level=(54 * ((pixel >> 16) & 255) + 183 * ((pixel >> 8) & 255) + 19 * (pixel & 255)) // 256
                values.append((alpha,level))
                if alpha > 64:
                    low,high=min(low,level),max(high,level)
        for i,(alpha,level) in enumerate(values):
            if not alpha:
                continue
            if high - low < 25:
                rgb=BLUE
            else:
                fraction=max(0.0,min(1.0,(level - low) / (high - low)))
                rgb=tuple(round(a + (b - a) * fraction)
                            for a,b in zip(BLUE_DARK,BLUE_LIGHT))
            image.setPixel(i % image.width(),i // image.width(),(alpha << 24) | (rgb[0] << 16) | (rgb[1] << 8) | rgb[2])
        result.addPixmap(QPixmap.fromImage(image))
    result=result if not result.isNull() else source
    _cache[key]=QIcon(result)
    if len(_cache) > 96:
        _cache.popitem(last=False)
    return result
def coubicals_icon():
    if hasattr(coubicals_icon, "cached"):
        return QIcon(coubicals_icon.cached)
    icon=QIcon()
    for size in (16,24,32,48,64,128,256):
        pixmap=QPixmap(size,size)
        pixmap.fill(QColor("#303030"))
        painter=QPainter(pixmap)
        try:
            painter.setRenderHint(QPainter.RenderHint.Antialiasing)
            painter.scale(size / 128,size / 128)
            pen=QPen(QColor("#ffffff"))
            pen.setWidthF(8.0)
            pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
            pen.setCapStyle(Qt.PenCapStyle.RoundCap)
            painter.setPen(pen)
            painter.setBrush(Qt.BrushStyle.NoBrush)
            top=QPoint(64,14)
            left=QPoint(20,39)
            right=QPoint(108,39)
            center=QPoint(64,64)
            lower_left=QPoint(20,89)
            lower_right=QPoint(108,89)
            bottom=QPoint(64,114)
            painter.drawPolygon(QPolygon([
                top,right,lower_right,bottom,lower_left,left,
            ]))
            for point in (left,right,bottom):
                painter.drawLine(center,point)
        finally:
            painter.end()
        icon.addPixmap(pixmap)
    coubicals_icon.cached=icon
    return QIcon(icon)
def pdf_icon():
    if not hasattr(pdf_icon, "cached"):
        pixmap=QPixmap(128,128)
        pixmap.fill(Qt.GlobalColor.transparent)
        painter=QPainter(pixmap)
        try:
            painter.setRenderHint(QPainter.RenderHint.Antialiasing)
            painter.setPen(QColor("#777777"))
            painter.setBrush(QColor("#ffffff"))
            painter.drawPolygon(QPolygon([
                QPoint(17,5),QPoint(81,5),QPoint(111,35),
                QPoint(111,123),QPoint(17,123),
            ]))
            painter.setBrush(QColor("#dadde1"))
            painter.drawPolygon(QPolygon([
                QPoint(81,5),QPoint(81,35),QPoint(111,35),
            ]))
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor("#bb242c"))
            painter.drawRoundedRect(QRect(9,55,110,53),7,7)
            font=QFont("Sans Serif")
            font.setBold(True)
            font.setPixelSize(36)
            painter.setFont(font)
            painter.setPen(QColor("#ffffff"))
            painter.drawText(QRect(9,55,110,53),
                             Qt.AlignmentFlag.AlignCenter, "PDF")
        finally:
            painter.end()
        pdf_icon.cached=QIcon(pixmap)
    return QIcon(pdf_icon.cached)
def display_icon():
    if hasattr(display_icon, "cached"):
        return QIcon(display_icon.cached)
    icon=QIcon()
    for size in (16,20,24,32,48,64,96,128):
        pixmap=QPixmap(size,size)
        pixmap.fill(Qt.GlobalColor.transparent)
        painter=QPainter(pixmap)
        try:
            painter.setRenderHint(QPainter.RenderHint.Antialiasing)
            painter.scale(size / 128,size / 128)
            painter.setPen(QPen(QColor("#ab673e"),3))
            painter.setBrush(QColor("#fff6e9"))
            painter.drawPolygon(QPolygon([
                QPoint(17,5),QPoint(80,5),QPoint(110,35),
                QPoint(110,123),QPoint(17,123),
            ]))
            painter.setBrush(QColor("#f4cba7"))
            painter.drawPolygon(QPolygon([
                QPoint(80,5),QPoint(80,35),QPoint(110,35),
            ]))
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor("#c04d20"))
            painter.drawRoundedRect(QRect(8,41,112,67),7,7)
            painter.setBrush(QColor("#fffaf3"))
            painter.drawRect(QRect(18,51,92,45))
            painter.setBrush(QColor("#d96730"))
            painter.drawPie(QRect(24,57,34,34),25 * 16,280 * 16)
            painter.setBrush(QColor("#f3af72"))
            painter.drawPie(QRect(24,57,34,34),305 * 16,80 * 16)
            painter.setBrush(QColor("#a44a27"))
            for y,width in ((59,35),(70,32),(81,24)):
                painter.drawRoundedRect(QRect(65,y,width,5),2,2)
        finally:
            painter.end()
        icon.addPixmap(pixmap)
    display_icon.cached=icon
    return QIcon(icon)
def archive_icon():
    if hasattr(archive_icon, "cached"):
        return QIcon(archive_icon.cached)
    icon=QIcon()
    for size in (16,20,24,32,48,64,96,128):
        pixmap=QPixmap(size,size)
        pixmap.fill(Qt.GlobalColor.transparent)
        painter=QPainter(pixmap)
        try:
            painter.setRenderHint(QPainter.RenderHint.Antialiasing)
            painter.scale(size / 128,size / 128)
            painter.setPen(QPen(QColor("#79512d"),3))
            painter.setBrush(QColor("#e9c997"))
            painter.drawPolygon(QPolygon([
                QPoint(17,5),QPoint(80,5),QPoint(111,35),
                QPoint(111,123),QPoint(17,123),
            ]))
            painter.setBrush(QColor("#b68853"))
            painter.drawPolygon(QPolygon([
                QPoint(80,5),QPoint(80,35),QPoint(111,35),
            ]))
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor("#604d3b"))
            painter.drawRoundedRect(QRect(49,7,29,86),2,2)
            painter.setBrush(QColor("#efefea"))
            for y in range(10,78,13):
                painter.drawRect(QRect(51,y,15,7))
                painter.drawRect(QRect(62,y + 6,14,7))
            painter.setPen(QPen(QColor("#514537"),3))
            painter.setBrush(QColor("#e2e4e6"))
            painter.drawRoundedRect(QRect(47,76,33,36),6,6)
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor("#604d3b"))
            painter.drawRoundedRect(QRect(56,88,15,13),3,3)
        finally:
            painter.end()
        icon.addPixmap(pixmap)
    archive_icon.cached=icon
    return QIcon(icon)
def blue_named_icon(name):
    if name == "pdf":
        return pdf_icon()
    if name == "display":
        return display_icon()
    if name == "archive":
        return archive_icon()
    from icons import icons_get
    return blue_icon(icons_get(name),("named",name))
