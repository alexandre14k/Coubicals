import time
from PyQt6.QtCore import QObject,QPoint,QRect,QSize,Qt,QTimer
from PyQt6.QtGui import QImage,QPainter
from PyQt6.QtMultimedia import QVideoFrame,QVideoFrameInput
from ui.cursor.capture import cursor_capture_sample,cursor_capture_paint
FPS=30
QUALITY={
    "low":(960,540,.13),
    "medium":(1600,900,.18),
    "high":(None,None,.28),
}
def capture_size(width,height,quality):
    limit_w,limit_h,_=QUALITY.get(quality,QUALITY["high"])
    scale=min(1.,limit_w/width,limit_h/height) if limit_w else 1.
    return QSize(max(2,int(width*scale)//2*2),max(2,int(height*scale)//2*2))
def capture_bitrate(size,quality):
    _,_,density=QUALITY.get(quality,QUALITY["high"])
    return max(500000,min(80000000,round(size.width()*size.height()*FPS*density)))
class WidgetCapture(QObject):
    def __init__(self,widget,parent=None,quality="high",show_pointer=True):
        super().__init__(parent)
        self.widget=widget
        self.quality=quality
        self.show_pointer=show_pointer
        self.error_text=""
        self.active=False
        self.started_at=None
        self.last_index=-1
        self.timer=QTimer(self)
        self.timer.setTimerType(Qt.TimerType.PreciseTimer)
        self.timer.timeout.connect(self.send_frame)
        image=self.image()
        if image.isNull():
            raise RuntimeError("Screen recording unavailable")
        self.target=capture_size(image.width(),image.height(),quality)
        self.bitrate=capture_bitrate(self.target,quality)
        prototype=QVideoFrame(self.convert(image))
        fmt=prototype.surfaceFormat()
        fmt.setFrameRate(float(FPS))
        self.input=QVideoFrameInput(fmt,self)
    def image(self):
        sample=cursor_capture_sample() if self.show_pointer else None
        image=self.widget.grab().toImage()
        if sample is not None:
            rect=QRect(self.widget.mapToGlobal(QPoint(0,0)),self.widget.size())
            cursor_capture_paint(image,rect,sample)
        return image
    def convert(self,image):
        image=image.convertToFormat(QImage.Format.Format_RGB32)
        image.setDevicePixelRatio(1.)
        if image.size()==self.target:
            return image
        image=image.scaled(self.target,Qt.AspectRatioMode.KeepAspectRatio,
                           Qt.TransformationMode.SmoothTransformation)
        if image.size()==self.target:
            return image
        frame=QImage(self.target,QImage.Format.Format_RGB32)
        frame.fill(Qt.GlobalColor.black)
        painter=QPainter(frame)
        try:
            painter.drawImage((frame.width()-image.width())//2,
                              (frame.height()-image.height())//2,image)
        finally:
            painter.end()
        return frame
    def start(self):
        self.active=True
        self.started_at=time.monotonic()
        self.last_index=-1
        self.timer.start(1000//FPS)
    def stop(self):
        self.active=False
        self.timer.stop()
    def isActive(self):
        return self.active
    def error(self):
        return 1 if self.error_text else 0
    def errorString(self):
        return self.error_text
    def send_frame(self):
        if not self.active:
            return
        try:
            now=time.monotonic()
            index=int((now-self.started_at)*FPS)
            if index<=self.last_index:
                return
            image=self.image()
            if image.isNull():
                return
            frame=QVideoFrame(self.convert(image))
            frame.setStartTime(index*1000000//FPS)
            frame.setEndTime((index+1)*1000000//FPS)
            if self.input.sendVideoFrame(frame):
                self.last_index=index
        except (RuntimeError,TypeError,AttributeError) as error:
            self.error_text=str(error)
            self.stop()
