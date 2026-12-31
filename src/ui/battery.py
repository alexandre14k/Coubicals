import ctypes
import re
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path
from PyQt6.QtCore import QRect,Qt,QTimer
from PyQt6.QtGui import QColor,QPainter
from PyQt6.QtWidgets import QWidget
from i18n import i18n_text
@dataclass(frozen=True)
class BatteryState:
    percent:int | None
    seconds:int | None=None
    charging:bool=False
    plugged:bool=False
def battery_sys_root():
    return Path("/sys/class/power_supply")
def battery_value(folder,name):
    try:
        return (folder / name).read_text().strip()
    except OSError:
        return ""
def battery_number(folder,*names):
    for name in names:
        text=battery_value(folder,name)
        if text.lstrip("-").isdigit():
            return abs(int(text))
    return None
def battery_linux_seconds(folder,charging):
    now=battery_number(folder, "energy_now", "charge_now")
    full=battery_number(folder, "energy_full", "charge_full")
    rate=battery_number(folder, "power_now", "current_now")
    if now is None or not rate or (charging and full is None):
        return None
    left=full - now if charging else now
    return max(int(left / rate * 3600),0)
def battery_linux_folders():
    return sorted(battery_sys_root().glob("*"))
def battery_linux_cord():
    for folder in battery_linux_folders():
        kind=battery_value(folder, "type")
        external=kind == "Mains" or kind.startswith("USB")
        if battery_value(folder, "scope") == "Device":
            continue
        if external and battery_value(folder, "online") == "1":
            return True
    return False
def battery_linux_cell():
    for folder in battery_linux_folders():
        if battery_value(folder, "type") != "Battery":
            continue
        if battery_value(folder, "scope") == "Device":
            continue
        if battery_number(folder, "capacity") is not None:
            return folder
    return None
def battery_linux():
    folder=battery_linux_cell()
    if folder is None:
        return BatteryState(None,plugged=True)
    percent=min(battery_number(folder, "capacity"),100)
    status=battery_value(folder, "status")
    charging=status == "Charging"
    seconds=None
    if status in ("Charging", "Discharging"):
        seconds=battery_linux_seconds(folder,charging)
    plugged=battery_linux_cord() or status in ("Charging", "Full")
    return BatteryState(percent,seconds,charging,plugged)
def battery_mac_output():
    try:
        return subprocess.run(
            ["pmset", "-g", "batt"],
            capture_output=True,
            text=True,
            timeout=2,
            check=True,
        ).stdout
    except (OSError,subprocess.SubprocessError):
        return None
def battery_mac_seconds(output):
    remaining=re.search(r"(\d+):(\d\d) remaining",output)
    if remaining is None:
        return None
    hours,minutes=map(int,remaining.groups())
    return hours * 3600 + minutes * 60 or None
def battery_mac():
    output=battery_mac_output()
    if output is None:
        return None
    percent=re.search(r"(\d+)%",output)
    if percent is None:
        return BatteryState(None,plugged=True)
    return BatteryState(
        int(percent.group(1)),
        battery_mac_seconds(output),
        "; charging;" in output,
        "AC Power" in output,
    )
class BatteryWindowsStatus(ctypes.Structure):
    _fields_=[
        ("line",ctypes.c_ubyte),
        ("flag",ctypes.c_ubyte),
        ("percent",ctypes.c_ubyte),
        ("reserved",ctypes.c_ubyte),
        ("seconds",ctypes.c_uint32),
        ("full_seconds",ctypes.c_uint32),
    ]
def battery_windows():
    status=BatteryWindowsStatus()
    call=ctypes.windll.kernel32.GetSystemPowerStatus
    if not call(ctypes.byref(status)):
        return None
    plugged=status.line == 1
    if status.flag & 128 or status.percent > 100:
        return BatteryState(None,plugged=True) if plugged else None
    seconds=status.seconds
    if seconds == 0xFFFFFFFF:
        seconds=None
    return BatteryState(
        status.percent,seconds,bool(status.flag & 8),plugged
    )
def battery_read():
    if sys.platform == "win32":
        return battery_windows()
    if sys.platform == "darwin":
        return battery_mac()
    return battery_linux()
def battery_bars(percent):
    return min((percent + 24) // 25,4)
def battery_color(percent):
    if percent is None:
        return "#ffffff"
    bars=battery_bars(percent)
    if bars <= 1:
        return "#ff3b30"
    return "#ffd60a" if bars == 2 else "#ffffff"
def battery_level_line(state):
    if state.percent is None:
        return "AC"
    line = f"{i18n_text('Battery')}: {state.percent}%"
    return line + (" (AC)" if state.plugged else "")
def battery_tooltip(state):
    lines=[battery_level_line(state)]
    if state.seconds is not None:
        hours,rest=divmod(state.seconds,3600)
        lines.append(
            f"{i18n_text('Remaining')}: {hours}:{rest // 60:02d}"
        )
    return "\n".join(lines)
def battery_paint_plug(painter,percent):
    color=QColor(battery_color(percent))
    painter.fillRect(QRect(4,2,2,7),QColor("#ffffff"))
    painter.fillRect(QRect(10,2,2,7),QColor("#ffffff"))
    painter.fillRect(QRect(2,9,12,8),color)
    painter.fillRect(QRect(4,17,8,3),color)
    painter.fillRect(QRect(7,20,2,9),QColor("#ffffff"))
def battery_paint_cell(painter,percent):
    painter.fillRect(QRect(5,1,6,3),QColor("#ffffff"))
    painter.setPen(QColor("#ffffff"))
    painter.setBrush(Qt.BrushStyle.NoBrush)
    painter.drawRect(QRect(2,4,11,23))
    color=QColor(battery_color(percent))
    for bar in range(battery_bars(percent)):
        painter.fillRect(QRect(4,22 - bar * 5,8,4),color)
class BatteryWidget(QWidget):
    def __init__(self,parent=None):
        super().__init__(parent)
        self.state=None
        self.setFixedSize(16,30)
        self.timer=QTimer(self)
        self.timer.timeout.connect(self.refresh)
        self.timer.start(3000)
        self.refresh()
    def refresh(self):
        self.state=battery_read()
        self.setVisible(self.state is not None)
        if self.state is not None:
            self.setToolTip(battery_tooltip(self.state))
        self.update()
    def paintEvent(self,event):
        if self.state is None:
            return
        painter=QPainter(self)
        painter.fillRect(self.rect(),QColor("#000000"))
        if self.state.plugged:
            battery_paint_plug(painter,self.state.percent)
        else:
            battery_paint_cell(painter,self.state.percent)