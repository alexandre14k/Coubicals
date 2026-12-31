import cmath
import math
import struct
import time
from collections import deque
from functools import lru_cache
from PyQt6.QtCore import QPointF,QRectF,Qt,QTimer
from PyQt6.QtGui import QActionGroup,QBrush,QColor,QLinearGradient,QPainter,QPainterPath,QPen
from PyQt6.QtMultimedia import QAudioFormat
from PyQt6.QtWidgets import QLabel,QMenu,QSlider,QWidget
from i18n import i18n_app
i18n_text=i18n_app('media/player')
FFT_SIZE=8192
BAR_COUNT=128
MODES=(
    ("bars", "Spectrum bars (linear)"),
    ("log", "FFT spectrum (logarithmic)"),
    ("wave", "Linear waveform"),
    ("space", "Space warp"),
)
@lru_cache(maxsize=3)
def visualiser_fft_plan(size):
    bits=size.bit_length() - 1
    order = tuple(int(f"{i:0{bits}b}"[::-1], 2) for i in range(size))
    stages=[]
    length=2
    while length <= size:
        stages.append((length,tuple(
            cmath.exp(-2j * math.pi * index / length)
            for index in range(length // 2)
        )))
        length *= 2
    return order,tuple(stages)
@lru_cache(maxsize=3)
def visualiser_window(size):
    return tuple(
        0.5 - 0.5 * math.cos(2 * math.pi * i / (size - 1))
        for i in range(size)
    )
def visualiser_fft(values):
    size=len(values)
    order,stages=visualiser_fft_plan(size)
    result=[complex(values[index]) for index in order]
    for length,factors in stages:
        half=length // 2
        for start in range(0,size,length):
            for offset,factor in enumerate(factors):
                index=start + offset
                other=index + half
                even=result[index]
                odd=result[other] * factor
                result[index]=even + odd
                result[other]=even - odd
    return result
def visualiser_mix(first,second,ratio):
    return tuple(round(a + (b - a) * ratio) for a,b in zip(first,second))
def visualiser_peak(level,peak,hold,opacity,elapsed):
    if level >= peak and level > 0.015:
        return level,0.30,1.0
    hold=max(0.0,hold - elapsed)
    if hold > 0:
        return peak,hold,opacity
    peak=max(level,peak - 0.30 * elapsed)
    opacity=max(0.0,opacity - 0.65 * elapsed)
    if peak <= 0.015:
        return 0.0,0.0,0.0
    return peak,hold,opacity
def visualiser_spectrum(samples,rate,count=BAR_COUNT,logarithmic=False):
    if not samples or rate <= 0:
        return [0.0] * count
    values=list(samples)[-FFT_SIZE:]
    values=[0.0] * (FFT_SIZE - len(values)) + values
    mean=sum(values) / FFT_SIZE
    windowed=[(value - mean) * weight
                for value,weight in zip(values,visualiser_window(FFT_SIZE))]
    spectrum=visualiser_fft(windowed)
    high=min(16000.0,rate / 2)
    low=min(20.0,high / 2) if logarithmic else 0.0
    if high <= 0:
        return [0.0] * count
    ratio=(high / low) ** (1 / count) if logarithmic else 1.0
    result=[]
    for index in range(count):
        lower=low * ratio ** index if logarithmic else high * index / count
        upper=lower * ratio if logarithmic else high * (index + 1) / count
        start=max(1,int(math.ceil(lower * FFT_SIZE / rate)))
        end=min(FFT_SIZE // 2,int(math.ceil(upper * FFT_SIZE / rate)))
        if start >= FFT_SIZE // 2:
            result.append(0.0)
            continue
        end=max(start + 1,end)
        magnitude=max(abs(value) for value in spectrum[start:end]) * 4 / FFT_SIZE
        db=20 * math.log10(max(magnitude,1e-8))
        result.append(max(0.0,min(1.0,(db + 65) / 65)))
    return result
class PlayerVisualiser(QWidget):
    def __init__(self,parent=None):
        super().__init__(parent)
        self.mode= "log"
        self.wave_color=QColor("#c4efff")
        self.wave_gain=1.0
        self.wave=[]
        self.energy=0.0
        self.average_energy=0.0
        self.beat=0.0
        self.phase=0.0
        self.travel=0.0
        self.samples=deque(maxlen=FFT_SIZE)
        self.sample_rate=0
        self.fresh=False
        self.levels=[0.0] * BAR_COUNT
        self.targets=[0.0] * BAR_COUNT
        self.peaks=[0.0] * BAR_COUNT
        self.peak_hold=[0.0] * BAR_COUNT
        self.peak_opacity=[0.0] * BAR_COUNT
        self.last_frame=time.monotonic()
        self.timer=QTimer(self)
        self.timer.setInterval(33)
        self.timer.setTimerType(Qt.TimerType.PreciseTimer)
        self.timer.timeout.connect(self.animate)
        self.setMinimumHeight(80)
    def set_running(self,running):
        if running:
            if not self.timer.isActive():
                self.last_frame=time.monotonic()
                self.timer.start()
        else:
            self.timer.stop()
            self.samples.clear()
            self.wave=[]
            self.energy=self.average_energy=self.beat=0.0
            self.fresh=False
            self.levels=[0.0] * BAR_COUNT
            self.targets=self.levels.copy()
            self.peaks=self.levels.copy()
            self.peak_hold=self.levels.copy()
            self.peak_opacity=self.levels.copy()
            self.update()
    def feed(self,buffer):
        if not self.timer.isActive() or not buffer.isValid():
            return
        fmt=buffer.format()
        channels=fmt.channelCount()
        formats={
            QAudioFormat.SampleFormat.UInt8:("B",128.0,128.0),
            QAudioFormat.SampleFormat.Int16:("h",32768.0,0.0),
            QAudioFormat.SampleFormat.Int32:("i",2147483648.0,0.0),
            QAudioFormat.SampleFormat.Float:("f",1.0,0.0),
        }
        if channels < 1 or fmt.sampleFormat() not in formats:
            return
        code,scale,offset=formats[fmt.sampleFormat()]
        size=struct.calcsize("=" + code)
        frames=buffer.frameCount()
        if frames <= 0:
            return
        pointer=buffer.constData()
        if pointer is None:
            return
        raw=(pointer.asstring(buffer.byteCount())
               if hasattr(pointer, "asstring") else bytes(pointer))
        if self.sample_rate != fmt.sampleRate():
            self.samples.clear()
            self.sample_rate=fmt.sampleRate()
        for frame in range(max(0,frames - FFT_SIZE),frames):
            pos=frame * channels * size
            if pos + size > len(raw):
                break
            value=(struct.unpack_from("=" + code,raw,pos)[0] - offset) / scale
            self.samples.append(max(-1.0,min(1.0,value))
                                if math.isfinite(value) else 0.0)
        self.fresh=True
    def set_mode(self,mode):
        if mode not in dict(MODES) or mode == self.mode:
            return
        self.mode=mode
        self.last_frame=time.monotonic()
        for name in ("levels", "targets", "peaks", "peak_hold", "peak_opacity"):
            setattr(self,name,[0.0] * BAR_COUNT)
        self.fresh=bool(self.samples)
        self.update()
    def contextMenuEvent(self,event):
        menu=QMenu(self)
        group=QActionGroup(menu)
        group.setExclusive(True)
        for key,label in MODES:
            action=menu.addAction(i18n_text(label))
            action.setCheckable(True)
            action.setChecked(key == self.mode)
            group.addAction(action)
            action.triggered.connect(lambda checked=False,m=key:self.set_mode(m))
        if self.mode=="wave":
            menu.addSeparator()
            menu.addAction(i18n_text("Waveform color"),self.choose_wave_color)
            menu.addAction(i18n_text("Displayed amplitude"),self.choose_wave_gain)
        menu.exec(event.globalPos())
        menu.deleteLater()
    def choose_wave_color(self):
        from dialogs import dialogs_color
        color=dialogs_color(self.wave_color,self,i18n_text("Waveform color"))
        if color.isValid():
            self.wave_color=QColor(color)
            self.update()
    def choose_wave_gain(self):
        from dialogs import DialogsBase
        original=self.wave_gain
        dialog=DialogsBase(self,i18n_text("Displayed amplitude"))
        slider=QSlider(Qt.Orientation.Horizontal)
        slider.setRange(5,80)
        slider.setValue(round(original*20))
        value=QLabel(f"{original:.2f}×")
        value.setAlignment(Qt.AlignmentFlag.AlignCenter)
        dialog.content.addWidget(value)
        dialog.content.addWidget(slider)
        def preview(n):
            self.wave_gain=n/20.
            value.setText(f"{self.wave_gain:.2f}×")
            self.update()
        slider.valueChanged.connect(preview)
        def finish(accepted):
            if not accepted:self.wave_gain=original
            self.update()
        dialog.launch(finish)
    def animate(self):
        now=time.monotonic()
        raw_elapsed=max(0.0,now - self.last_frame)
        elapsed=min(0.1,raw_elapsed)
        self.last_frame=now
        if self.fresh:
            if self.mode in ("bars", "log"):
                self.targets=visualiser_spectrum(
                    self.samples,self.sample_rate,logarithmic=self.mode == "log")
            latest=list(self.samples)[-2048:]
            self.wave=latest
            rms=math.sqrt(sum(x * x for x in latest) / max(1,len(latest)))
            onset=max(0.0,rms - self.average_energy * 1.25)
            self.average_energy += (rms - self.average_energy) * 0.10
            self.energy += (min(1.0,rms * 2.5) - self.energy) * 0.45
            self.beat=max(self.beat * 0.80,min(1.0,onset * 6.0))
            self.fresh=False
        else:
            self.targets=[value * 0.92 for value in self.targets]
            self.energy *= 0.96
            self.beat *= 0.88
        if self.mode in ("bars", "log"):
            for index,target in enumerate(self.targets):
                speed=0.65 if target > self.levels[index] else 0.22
                self.levels[index] += (target - self.levels[index]) * speed
                peak=visualiser_peak(
                    max(target,self.levels[index]),self.peaks[index],
                    self.peak_hold[index],self.peak_opacity[index],elapsed,
                )
                self.peaks[index],self.peak_hold[index],self.peak_opacity[index]=peak
        self.phase += elapsed * (0.22 + 1.5 * self.energy + 1.2 * self.beat)
        self.travel += elapsed * (0.10 + 0.85 * self.energy + 1.3 * self.beat)
        self.update()
    def draw_bars(self,painter,bounds):
        painter.setPen(Qt.PenStyle.NoPen)
        cell=bounds.width() / BAR_COUNT
        gap=min(2.0,cell * 0.20)
        width=max(0.0,cell - gap)
        bottom=bounds.bottom()
        available=max(0.0,bounds.height())
        for index,level in enumerate(self.levels):
            x=bounds.left() + index * cell + gap / 2
            height=level * available
            if height > 0.0:
                top=bottom - height
                ratio=index / max(1,BAR_COUNT - 1)
                base=visualiser_mix((8,40,135),(210,242,255),ratio)
                top_color=visualiser_mix(base,(255,255,255),0.28)
                bottom_color=visualiser_mix(base,(0,0,0),0.43)
                gradient=QLinearGradient(0,top,0,bottom)
                gradient.setColorAt(0.0,QColor(*top_color))
                gradient.setColorAt(0.45,QColor(*base))
                gradient.setColorAt(1.0,QColor(*bottom_color))
                painter.fillRect(QRectF(x,top,width,height),QBrush(gradient))
            if self.peaks[index] > 0.015 and self.peak_opacity[index] > 0:
                peak_y=bottom - self.peaks[index] * available
                red=QColor(255,45,45,round(self.peak_opacity[index] * 255))
                painter.fillRect(QRectF(x,peak_y,width,1.5),red)
    def draw_log(self,painter):
        bounds=QRectF(38,22,max(1,self.width() - 46),max(1,self.height() - 30))
        self.draw_bars(painter,bounds)
        high=min(16000.0,self.sample_rate / 2) if self.sample_rate else 16000.0
        low=min(20.0,high / 2)
        painter.setPen(QPen(QColor("#395166"),1))
        metrics=painter.fontMetrics()
        last_label=-1000
        for hz in (20,50,100,200,500,1000,2000,5000,10000,16000):
            if not low <= hz <= high:
                continue
            x=bounds.left() + bounds.width() * math.log(hz / low) / math.log(high / low)
            painter.setPen(QPen(QColor("#395166"),1))
            painter.drawLine(QPointF(x,bounds.top()),QPointF(x,bounds.bottom()))
            label = f"{hz / 1000:g}k" if hz >= 1000 else str(hz)
            left=min(self.width() - metrics.horizontalAdvance(label) - 2,
                       x - metrics.horizontalAdvance(label) / 2)
            if left > last_label + 4:
                painter.setPen(QColor("#b9d1e4"))
                painter.drawText(QPointF(left,15),label)
                last_label=left + metrics.horizontalAdvance(label)
        for db in (-60,-45,-30,-15,0):
            y=bounds.bottom() - (db + 65) / 65 * bounds.height()
            painter.setPen(QColor("#395166"))
            painter.drawLine(QPointF(bounds.left(),y),QPointF(bounds.right(),y))
            painter.setPen(QColor("#b9d1e4"))
            painter.drawText(QPointF(2,y + 4),str(db))
        painter.setPen(QColor("#b9d1e4"))
        painter.drawText(QPointF(2,15), "Hz")
    def draw_wave(self,painter):
        width,height=self.width(),self.height()
        middle=height / 2
        painter.setPen(QPen(QColor("#30465a"),1))
        for fraction in (0.25,0.50,0.75):
            y=height * fraction
            painter.drawLine(QPointF(0,y),QPointF(width,y))
        wave=self.wave or [0.0,0.0]
        path=QPainterPath()
        count=min(len(wave),max(2,width * 2))
        for i in range(count):
            value=max(-1.,min(1.,wave[i * (len(wave) - 1) // max(1,count - 1)]*self.wave_gain))
            point=QPointF(i * width / max(1,count - 1),middle - value * middle * 0.92)
            if i == 0:
                path.moveTo(point)
            else:
                path.lineTo(point)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        for color,stroke in ((self.wave_color.darker(200),4.),(self.wave_color,1.3)):
            gradient=QLinearGradient(0.,0.,max(1.,float(width)),0.)
            for position,alpha in ((0.,0),(.14,255),(.86,255),(1.,0)):
                shade=QColor(color);shade.setAlpha(alpha)
                gradient.setColorAt(position,shade)
            painter.setPen(QPen(QBrush(gradient),stroke))
            painter.drawPath(path)
    def draw_space(self,painter):
        width,height=self.width(),self.height()
        cx,cy=width*.5,height*.5
        radius=math.hypot(width,height)*.58
        rails=12
        twist=math.tau*1.35
        spin=self.phase*.33+self.travel*.45
        painter.setRenderHint(QPainter.RenderHint.Antialiasing,True)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        def project(t,angle):
            r=radius*.015*(1.9/.015)**t
            theta=angle+twist*t+spin
            return QPointF(cx+r*math.cos(theta),cy+r*math.sin(theta))
        for i in range(rails):
            angle=i*math.tau/rails
            path=QPainterPath()
            for k in range(97):
                point=project(k/96.,angle)
                if k:path.lineTo(point)
                else:path.moveTo(point)
            hue=(i/rails+self.phase*.035)%1.
            painter.setPen(QPen(QColor.fromHsvF(hue,.78,.26,.45),4.5+self.beat*1.5))
            painter.drawPath(path)
            painter.setPen(QPen(QColor.fromHsvF(hue,.75,.9,.88),1.25+self.energy*.7))
            painter.drawPath(path)
        for i in range(16):
            t=(i/16.+self.travel*.38)%1.
            alpha=min(1.,t/.10,(1.-t)/.12)*.62
            path=QPainterPath()
            for k in range(rails+1):
                point=project(t,k*math.tau/rails)
                if k:path.lineTo(point)
                else:path.moveTo(point)
            painter.setPen(QPen(QColor.fromHsvF((t*.40+self.phase*.035)%1.,.75,.8,alpha),.8+1.15*t))
            painter.drawPath(path)
    def paintEvent(self,event):
        self.paint_frame(self)
    def paint_frame(self,device):
        painter=QPainter(device)
        if not painter.isActive():return
        try:
            painter.fillRect(self.rect(),QColor("#000000"))
            if self.mode == "bars":
                self.draw_bars(painter,QRectF(0,6,self.width(),max(0,self.height()-12)))
            elif self.mode == "log":
                self.draw_log(painter)
            elif self.mode == "wave":
                self.draw_wave(painter)
            elif self.mode == "space":
                self.draw_space(painter)
        finally:painter.end()
