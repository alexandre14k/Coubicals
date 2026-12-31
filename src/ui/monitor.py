from dialogs import dialogs_color
import time
from PyQt6.QtCore import QObject,QRect,QTimer,pyqtSignal
from PyQt6.QtGui import QColor,QIcon,QPainter,QPixmap
from PyQt6.QtWidgets import (
    QColorDialog,QFormLayout,QHBoxLayout,QPushButton,QTabWidget,
    QWidget,
)
from i18n import i18n_text
from session import session_get,session_set
def monitor_defaults():
    return {
        "cpu": "#f2d13d",
        "mem": "#ff982d",
        "rx": "#45c85b",
        "tx": "#ed4a4a",
    }
def monitor_color(kind):
    stored = QColor(session_get(f"monitor_{kind}_color"))
    if stored.isValid():
        return stored
    return QColor(monitor_defaults()[kind])
class MonitorNotifier(QObject):
    changed=pyqtSignal()
def monitor_notifier():
    if not hasattr(monitor_notifier, "instance"):
        monitor_notifier.instance=MonitorNotifier()
    return monitor_notifier.instance
def monitor_set_color(kind,color):
    if kind not in monitor_defaults():
        return
    color=QColor(color)
    if color.isValid():
        session_set(f"monitor_{kind}_color", color.name())
        monitor_notifier().changed.emit()
class MonitorBar(QWidget):
    def __init__(self,kind,parent=None):
        super().__init__(parent)
        self.kind=kind
        self.level=0.0
        self.setFixedSize(9,30)
        monitor_notifier().changed.connect(self.update)
    def show_level(self,level,text):
        self.level=min(max(level,0),1)
        self.setToolTip(text)
        self.update()
    def paintEvent(self,event):
        painter=QPainter(self)
        try:
            painter.fillRect(self.rect(),QColor("#000000"))
            height=round(self.level * (self.height() - 2))
            area=QRect(
                1,self.height() - height - 1,
                self.width() - 2,height,
            )
            painter.fillRect(area,monitor_color(self.kind))
        finally:
            painter.end()
class MonitorWidget(QWidget):
    def __init__(self,parent=None):
        super().__init__(parent)
        from tasktray import tasktray_readers,tasktray_read
        self.readers=tasktray_readers()
        self.read=tasktray_read
        self.last_cpu=None
        self.last_net=None
        self.peak=8.0
        layout=QHBoxLayout(self)
        layout.setContentsMargins(0,0,0,0)
        layout.setSpacing(2)
        self.cpu=MonitorBar("cpu")
        self.memory=MonitorBar("mem")
        self.received=MonitorBar("rx")
        self.sent=MonitorBar("tx")
        for bar in (self.cpu,self.memory,self.received,self.sent):
            layout.addWidget(bar)
        self.timer=QTimer(self)
        self.timer.setInterval(1000)
        self.timer.timeout.connect(self.refresh)
        self.timer.start()
        self.net_timer=QTimer(self)
        self.net_timer.setInterval(500)
        self.net_timer.timeout.connect(self.refresh_net)
        self.net_timer.start()
        self.refresh()
        self.refresh_net()
    def refresh(self):
        cpu=self.read(self.readers[0])
        memory=self.read(self.readers[1])
        if isinstance(cpu,float):
            self.cpu.show_level(cpu / 100, f"CPU {cpu:.0f}%")
        elif cpu is not None:
            if self.last_cpu is not None:
                used=cpu[0] - self.last_cpu[0]
                total=cpu[1] - self.last_cpu[1]
                if total > 0:
                    percent=min(max(100 * used / total,0),100)
                    self.cpu.show_level(percent / 100, f"CPU {percent:.0f}%")
            self.last_cpu=cpu
        if memory is not None and memory[1]:
            used,total=memory
            text = f"RAM {used // 2**20}/{total // 2**20} MiB"
            self.memory.show_level(used / total,text)
    def refresh_net(self):
        sample=self.read(self.readers[2])
        if sample is None:
            return
        now=time.monotonic()
        tx=rx=0.0
        if self.last_net is not None:
            old,then=self.last_net
            span=max(now - then,0.001)
            tx=max(sample[0] - old[0],0) * 8 / (1000 * span)
            rx=max(sample[1] - old[1],0) * 8 / (1000 * span)
        self.last_net=sample,now
        self.peak=max(8.0,tx,rx,self.peak * 0.95)
        self.received.show_level(rx / self.peak, f"RX {rx:.1f} kbits/sec")
        self.sent.show_level(tx / self.peak, f"TX {tx:.1f} kbits/sec")
class MonitorSettings(QWidget):
    def __init__(self,parent=None):
        super().__init__(parent)
        self.buttons={}
        layout=QFormLayout(self)
        for key,label in (
            ("cpu", "CPU"),("mem", "Memory"),
            ("rx", "RX"),("tx", "TX"),
        ):
            button=QPushButton()
            button.clicked.connect(
                lambda checked=False,kind=key:self.pick(kind)
            )
            self.buttons[key]=button
            layout.addRow(i18n_text(label),button)
        reset=QPushButton(i18n_text("Default"))
        reset.clicked.connect(self.reset)
        layout.addRow(reset)
        monitor_notifier().changed.connect(self.refresh)
        self.refresh()
    def refresh(self):
        for kind,button in self.buttons.items():
            color=monitor_color(kind)
            pixmap=QPixmap(18,18)
            pixmap.fill(color)
            button.setIcon(QIcon(pixmap))
            button.setText(color.name().upper())
    def pick(self,kind):
        color=dialogs_color(
            monitor_color(kind),self,i18n_text("Color")
        )
        if color.isValid():
            monitor_set_color(kind,color)
    def reset(self):
        for kind,color in monitor_defaults().items():
            session_set(f"monitor_{kind}_color", color)
        monitor_notifier().changed.emit()
def monitor_settings_attach(window):
    if window is None:
        return
    tabs=getattr(window, "tabs",None)
    if not isinstance(tabs,QTabWidget):
        tabs=window.findChild(QTabWidget)
    if tabs is None or tabs.property("coubicalsMonitorSettings"):
        return
    tabs.setProperty("coubicalsMonitorSettings",True)
    tabs.addTab(MonitorSettings(tabs),i18n_text("Monitor"))
def monitor_setup():
    import tasktray
    if hasattr(tasktray, "TasktrayMonitor"):
        tasktray.TasktrayMonitor=MonitorWidget
