import ctypes
import os
import re
import subprocess
import sys
import time
from pathlib import Path
from PyQt6.QtCore import QPoint,QRect,Qt,QTimer
from PyQt6.QtGui import QColor,QPainter
from PyQt6.QtWidgets import QHBoxLayout,QPushButton,QWidget
from battery import BatteryWidget
from menu import MenuModel
from notifications import notifications_instance,notifications_set_enabled,tr as notices_text
from sound import SoundButton
def tasktray_output(*command):
    try:
        return subprocess.run(
            command,
            capture_output=True,
            text=True,
            timeout=1,
            env={**os.environ, "LC_ALL": "C"},
            check=True,
        ).stdout
    except (OSError,subprocess.SubprocessError):
        return ""
def tasktray_linux_cpu():
    line=Path("/proc/stat").read_text().splitlines()[0]
    values=[int(item) for item in line.split()[1:9]]
    idle=values[3] + values[4]
    return sum(values) - idle,sum(values)
def tasktray_linux_memory():
    text=Path("/proc/meminfo").read_text()
    values=dict(re.findall(r"(\w+):\s+(\d+)",text))
    total=int(values["MemTotal"]) * 1024
    return total - int(values["MemAvailable"]) * 1024,total
def tasktray_linux_net():
    received=sent=0
    lines=Path("/proc/net/dev").read_text().splitlines()[2:]
    for line in lines:
        name,data=line.split(":",1)
        if name.strip() != "lo":
            fields=data.split()
            received += int(fields[0])
            sent += int(fields[8])
    return sent,received
def tasktray_mac_cpu():
    output=tasktray_output("ps", "-A", "-o", "%cpu")
    used=sum(float(item) for item in output.split()[1:])
    return min(used / (os.cpu_count() or 1),100.0)
def tasktray_mac_memory():
    total=tasktray_output("sysctl", "-n", "hw.memsize")
    stats=tasktray_output("vm_stat")
    page=re.search(r"page size of (\d+)",stats)
    names= "Pages (?:active|wired down|occupied by compressor)"
    pages=re.findall(names + r":\s+(\d+)",stats)
    if not total or page is None:
        raise OSError("memory unavailable")
    used=sum(map(int,pages)) * int(page.group(1))
    return used,int(total)
def tasktray_mac_net():
    received=sent=0
    for line in tasktray_output("netstat", "-ibn").splitlines():
        fields=line.split()
        if "<Link#" not in line or fields[0].startswith("lo"):
            continue
        received += int(fields[-5])
        sent += int(fields[-2])
    return sent,received
class TasktrayFileTime(ctypes.Structure):
    _fields_=[("low",ctypes.c_uint32),("high",ctypes.c_uint32)]
    def value(self):
        return (self.high << 32) | self.low
class TasktrayMemory(ctypes.Structure):
    _fields_=[
        ("length",ctypes.c_uint32),
        ("load",ctypes.c_uint32),
        ("total",ctypes.c_uint64),
        ("available",ctypes.c_uint64),
        ("other",ctypes.c_uint64 * 5),
    ]
class TasktrayInterface(ctypes.Structure):
    _fields_=[
        ("name",ctypes.c_uint16 * 256),
        ("head",ctypes.c_uint32 * 5),
        ("address",ctypes.c_ubyte * 8),
        ("admin",ctypes.c_uint32),
        ("status",ctypes.c_uint32),
        ("changed",ctypes.c_uint32),
        ("received",ctypes.c_uint32),
        ("incoming",ctypes.c_uint32 * 5),
        ("sent",ctypes.c_uint32),
        ("outgoing",ctypes.c_uint32 * 5),
        ("length",ctypes.c_uint32),
        ("description",ctypes.c_ubyte * 256),
    ]
def tasktray_windows_cpu():
    idle,kernel,user=(TasktrayFileTime() for _ in range(3))
    ctypes.windll.kernel32.GetSystemTimes(
        ctypes.byref(idle),
        ctypes.byref(kernel),
        ctypes.byref(user),
    )
    total=kernel.value() + user.value()
    return total - idle.value(),total
def tasktray_windows_memory():
    status=TasktrayMemory()
    status.length=ctypes.sizeof(status)
    call=ctypes.windll.kernel32.GlobalMemoryStatusEx
    if not call(ctypes.byref(status)):
        raise OSError("memory unavailable")
    return status.total - status.available,status.total
def tasktray_windows_table():
    size=ctypes.c_uint32(0)
    call=ctypes.windll.iphlpapi.GetIfTable
    call(None,ctypes.byref(size),False)
    data=ctypes.create_string_buffer(size.value)
    if call(data,ctypes.byref(size),False):
        return []
    count=ctypes.c_uint32.from_buffer(data).value
    rows=TasktrayInterface * count
    return rows.from_buffer(data,4)
def tasktray_windows_net():
    cards={}
    for row in tasktray_windows_table():
        kind=row.head[1]
        if kind in (6,71) and row.status >= 4:
            key=bytes(row.address)
            old=cards.get(key,(0,0))
            cards[key]=(
                max(old[0],row.sent),
                max(old[1],row.received),
            )
    return (
        sum(card[0] for card in cards.values()),
        sum(card[1] for card in cards.values()),
    )
def tasktray_readers():
    if sys.platform == "win32":
        return (
            tasktray_windows_cpu,
            tasktray_windows_memory,
            tasktray_windows_net,
        )
    if sys.platform == "darwin":
        return (
            tasktray_mac_cpu,
            tasktray_mac_memory,
            tasktray_mac_net,
        )
    return (
        tasktray_linux_cpu,
        tasktray_linux_memory,
        tasktray_linux_net,
    )
def tasktray_read(reader):
    try:
        return reader()
    except (OSError,ValueError,KeyError,IndexError):
        return None
class TasktrayBar(QWidget):
    def __init__(self,parent=None):
        super().__init__(parent)
        self.level=0.0
        self.setFixedSize(9,30)
    def show_level(self,level,text):
        self.level=min(max(level,0.0),1.0)
        self.setToolTip(text)
        self.update()
    def paintEvent(self,event):
        painter=QPainter(self)
        painter.fillRect(self.rect(),QColor("#000000"))
        height=round(self.level * (self.height() - 2))
        area=QRect(
            1,self.height() - 1 - height,self.width() - 2,height
        )
        painter.fillRect(area,QColor("#ffffff"))
class TasktrayMonitor(QWidget):
    def __init__(self,parent=None):
        super().__init__(parent)
        layout=QHBoxLayout(self)
        layout.setContentsMargins(0,0,0,0)
        layout.setSpacing(2)
        self.cpu,self.memory,self.sent,self.received=(
            TasktrayBar() for _ in range(4)
        )
        for bar in (self.cpu,self.memory,self.sent,self.received):
            layout.addWidget(bar)
        self.readers=tasktray_readers()
        self.last_cpu=None
        self.last_net=None
        self.peak=1024.0
        self.timer=QTimer(self)
        self.timer.timeout.connect(self.refresh)
        self.timer.start(2000)
        self.refresh()
    def refresh(self):
        cpu,memory,net=map(tasktray_read,self.readers)
        self.show_cpu(cpu)
        self.show_memory(memory)
        self.show_net(net)
    def show_cpu(self,sample):
        if sample is None:
            return
        if isinstance(sample,float):
            percent=sample
        else:
            old=self.last_cpu or (0,0)
            total=sample[1] - old[1]
            percent=(
                100 * (sample[0] - old[0]) / total if total else 0
            )
            self.last_cpu=sample
        self.cpu.show_level(percent / 100, f"CPU {percent:.0f}%")
    def show_memory(self,sample):
        if sample is None or not sample[1]:
            return
        used,total=sample
        text = f"RAM {used // 2**20}/{total // 2**20} MB"
        self.memory.show_level(used / total,text)
    def show_net(self,sample):
        if sample is None:
            return
        now=time.monotonic()
        rates=(0,0)
        if self.last_net is not None:
            old,then=self.last_net
            span=max(now - then,0.001)
            rates=tuple(
                max(new - before,0) / span
                for new,before in zip(sample,old)
            )
        self.last_net=(sample,now)
        self.peak=max(self.peak * 0.95,*rates,1024.0)
        bars=(self.sent,self.received)
        for bar,label,rate in zip(bars,("TX", "RX"),rates):
            text = f"{label} {rate:.0f} B/s"
            bar.show_level(rate / self.peak,text)
class TasktrayNotices(QPushButton):
    def __init__(self,center,parent=None):
        super().__init__(parent)
        self.center=center
        self.panel=None
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        center.changed.connect(self.refresh)
        self.clicked.connect(lambda checked=False:self.open_panel())
        self.refresh()
    def refresh(self):
        count=len(self.center.unread)
        self.setVisible(True)
        self.setText(f"✉ {count}" if count else "✉")
        label=notices_text("Notifications")
        if not self.center.enabled:
            label+=" — "+notices_text("Silent mode")
        self.setToolTip(label)
        self.setAccessibleName(label)
    def open_panel(self):
        if self.panel is not None:
            self.panel.deleteLater()
        self.panel=MenuModel(self.window())
        silent=self.panel.addAction(notices_text("Silent mode"))
        silent.setCheckable(True)
        silent.setChecked(not self.center.enabled)
        silent.toggled.connect(lambda checked:notifications_set_enabled(not checked))
        if self.center.unread:
            self.panel.addSeparator()
            for entry in self.center.unread:
                title,message=entry
                self.panel.add_entry(
                    f"{title}: {message[:60]}",
                    lambda entry=entry:self.center.inspect(entry),
                    "info",
                )
            self.panel.addSeparator()
            self.panel.add_entry("✕",self.center.consume)
        corner=self.mapToGlobal(QPoint(0,0))
        height=self.panel.sizeHint().height()
        self.panel.popup(QPoint(corner.x(),corner.y() - height))
class Tasktray(QWidget):
    def __init__(self,center,parent=None):
        super().__init__(parent)
        layout=QHBoxLayout(self)
        layout.setContentsMargins(0,0,0,0)
        layout.setSpacing(3)
        self.toggle_button=QPushButton("▸")
        self.toggle_button.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.toggle_button.clicked.connect(
            lambda checked=False:self.toggle()
        )
        layout.addWidget(self.toggle_button)
        self.content=QWidget()
        row=QHBoxLayout(self.content)
        row.setContentsMargins(0,0,0,0)
        row.setSpacing(4)
        self.notices=TasktrayNotices(center)
        self.monitor=TasktrayMonitor()
        for widget in (
            self.notices,
            self.monitor,
            SoundButton(),
            BatteryWidget(),
        ):
            row.addWidget(widget)
        layout.addWidget(self.content)
    def toggle(self):
        hidden=not self.content.isHidden()
        self.content.setHidden(hidden)
        self.toggle_button.setText("◂" if hidden else "▸")
def tasktray_setup(taskbar):
    tray=Tasktray(notifications_instance())
    taskbar.add_item("tasktray",tray)
    return tray