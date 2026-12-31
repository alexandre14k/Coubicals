from collections import OrderedDict
from PyQt6.QtCore import QRectF,QSize,Qt
from PyQt6.QtGui import QColor,QImage,QPainter,QTransform
from PyQt6.QtMultimedia import QVideoSink
from PyQt6.QtWidgets import QWidget
class PlayerVideoSurface(QWidget):
    def __init__(self,parent=None):
        super().__init__(parent)
        self.image=QImage()
        self.history=OrderedDict()
        self.seek_target=None
        self.sink=QVideoSink(self)
        self.sink.videoFrameChanged.connect(self.receive)
        self.subtitle= ""
        if hasattr(self.sink, "subtitleTextChanged"):
            self.sink.subtitleTextChanged.connect(self.receive_subtitle)
        self.setMinimumSize(40,30)
    def receive(self,frame):
        if not frame.isValid():
            return
        stamp=frame.startTime() // 1000
        if self.seek_target is not None and stamp >= 0:
            if abs(stamp - self.seek_target) > 1800:
                return
        try:
            image=frame.toImage()
        except (RuntimeError,ValueError):
            return
        if image.isNull():
            return
        self.seek_target=None
        rotation=getattr(frame, "rotation",None) or getattr(frame, "rotationAngle",None)
        if callable(rotation):
            angle=rotation()
            angle=getattr(angle, "value",angle)
            if angle:
                image=image.transformed(QTransform().rotate(int(angle)))
        mirrored=getattr(frame, "mirrored",None) or getattr(frame, "isMirrored",None)
        if callable(mirrored) and mirrored():
            image=image.mirrored(True,False)
        self.image=image
        if stamp >= 0:
            key=stamp // 500
            if key not in self.history:
                preview=image.scaled(QSize(480,270),Qt.AspectRatioMode.KeepAspectRatio,
                                       Qt.TransformationMode.FastTransformation)
                self.history[key]=preview
                while len(self.history) > 48:
                    self.history.popitem(last=False)
            else:
                self.history.move_to_end(key)
        self.update()
    def prepare_seek(self,position):
        self.seek_target=position
        if self.history:
            key=min(self.history,key=lambda item:abs(item * 500 - position))
            if abs(key * 500 - position) <= 750:
                self.image=self.history[key]
                self.subtitle= ""
                self.update()
    def finish_seek(self):
        self.seek_target=None
    def receive_subtitle(self,text):
        self.subtitle=text
        self.update()
    def clear(self):
        self.image=QImage()
        self.history.clear()
        self.seek_target=None
        self.subtitle= ""
        self.update()
    def paintEvent(self,event):
        painter=QPainter(self)
        try:
            painter.fillRect(self.rect(),QColor("black"))
            if self.image.isNull():
                return
            size=self.image.size().scaled(self.size(),Qt.AspectRatioMode.KeepAspectRatio)
            target=QRectF((self.width() - size.width()) / 2,
                            (self.height() - size.height()) / 2,
                            size.width(),size.height())
            painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
            painter.drawImage(target,self.image)
            if self.subtitle:
                area=target.adjusted(8,target.height() * 0.65,-8,-8)
                flags=Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignBottom
                flags=flags.value | Qt.TextFlag.TextWordWrap.value
                bounds=painter.boundingRect(area,flags,self.subtitle).adjusted(-5,-2,5,2)
                painter.fillRect(bounds,QColor(0,0,0,170))
                painter.setPen(QColor("white"))
                painter.drawText(area,flags,self.subtitle)
        finally:
            painter.end()
