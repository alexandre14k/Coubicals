import os
import re
import sys
import shutil
import subprocess
from PyQt6.QtCore import Qt,QTimer
from PyQt6.QtWidgets import (
    QApplication,QFrame,QLabel,QMenu,QPushButton,QSlider,QVBoxLayout,QWidgetAction,
)
from i18n import i18n_text
from log import log_warning
def sound_clamp(value):
    return min(max(round(value),0),100)
def sound_wheel_steps(remainder,delta,unit):
    total=remainder + delta
    steps=(abs(total) // unit) * (1 if total >= 0 else -1)
    return steps,total - steps * unit
def sound_command(*args):
    env=os.environ.copy()
    env["LC_ALL"]= "C"
    try:
        result=subprocess.run(
            args,capture_output=True,text=True,
            timeout=1,check=True,env=env,
        )
        return result.stdout.strip()
    except (OSError,subprocess.SubprocessError):
        return None
def sound_get_pipewire():
    output=sound_command(
        "wpctl", "get-volume", "@DEFAULT_AUDIO_SINK@",
    )
    if output is None:
        return None
    match=re.search(r"Volume:\s*([\d.]+)",output)
    return sound_clamp(float(match[1]) * 100) if match else None
def sound_set_pipewire(value):
    return sound_command(
        "wpctl", "set-volume",
        "@DEFAULT_AUDIO_SINK@", f"{value}%",
    ) is not None
def sound_get_pulse():
    output=sound_command(
        "pactl", "get-sink-volume", "@DEFAULT_SINK@",
    )
    if output is None:
        return None
    values=[int(x) for x in re.findall(r"(\d+)%",output)]
    return sound_clamp(sum(values) / len(values)) if values else None
def sound_set_pulse(value):
    return sound_command(
        "pactl", "set-sink-volume", "@DEFAULT_SINK@", f"{value}%",
    ) is not None
def sound_get_alsa():
    output=sound_command("amixer", "sget", "Master")
    if output is None:
        return None
    values=[int(x) for x in re.findall(r"\[(\d+)%\]",output)]
    return sound_clamp(sum(values) / len(values)) if values else None
def sound_set_alsa(value):
    return sound_command(
        "amixer", "sset", "Master", f"{value}%",
    ) is not None
def sound_get_macos():
    output=sound_command(
        "osascript", "-e",
        "output volume of (get volume settings)",
    )
    try:
        return sound_clamp(int(output))
    except (TypeError,ValueError):
        return None
def sound_set_macos(value):
    return sound_command(
        "osascript", "-e", f"set volume output volume {value}",
    ) is not None
def sound_windows_endpoint():
    from pycaw.pycaw import AudioUtilities
    device=AudioUtilities.GetSpeakers()
    if device is None:
        return None
    if hasattr(device, "EndpointVolume"):
        return device.EndpointVolume
    from ctypes import POINTER,cast
    from comtypes import CLSCTX_ALL
    from pycaw.pycaw import IAudioEndpointVolume
    interface=device.Activate(
        IAudioEndpointVolume._iid_,CLSCTX_ALL,None,
    )
    return cast(interface,POINTER(IAudioEndpointVolume))
def sound_get_windows():
    try:
        endpoint=sound_windows_endpoint()
        if endpoint is not None:
            return sound_clamp(
                endpoint.GetMasterVolumeLevelScalar() * 100
            )
    except Exception:
        pass
    return None
def sound_set_windows(value):
    try:
        endpoint=sound_windows_endpoint()
        if endpoint is not None:
            endpoint.SetMasterVolumeLevelScalar(value / 100,None)
            return True
    except Exception:
        pass
    return False
def sound_backends():
    if sys.platform == "win32":
        return [(sound_get_windows,sound_set_windows)]
    if sys.platform == "darwin":
        return [(sound_get_macos,sound_set_macos)]
    if sys.platform.startswith("linux"):
        return [
            (getter,setter)
            for executable,getter,setter in [
                ("wpctl",sound_get_pipewire,sound_set_pipewire),
                ("pactl",sound_get_pulse,sound_set_pulse),
                ("amixer",sound_get_alsa,sound_set_alsa),
            ]
            if shutil.which(executable)
        ]
    return []
def sound_read():
    for getter,setter in sound_backends():
        value=getter()
        if value is not None:
            return setter,value
    return None,None
def sound_level():
    _,value=sound_read()
    return value
def sound_set_level(value):
    setter,_=sound_read()
    return setter(sound_clamp(value)) if setter else False
class SoundButton(QPushButton):
    def __init__(self,parent=None):
        super().__init__("♪",parent)
        self.setter=None
        self.wheel_angle=0
        self.wheel_pixels=0
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.slider=QSlider(Qt.Orientation.Vertical)
        self.slider.setRange(0,100)
        self.slider.setMinimumHeight(140)
        self.delay=QTimer(self)
        self.delay.setSingleShot(True)
        self.delay.setInterval(100)
        self.delay.timeout.connect(self.store)
        self.slider.valueChanged.connect(self.value_changed)
        self.panel=self.build_panel()
        self.feedback=self.build_feedback()
        self.feedback_timer=QTimer(self)
        self.feedback_timer.setSingleShot(True)
        self.feedback_timer.setInterval(1400)
        self.feedback_timer.timeout.connect(self.feedback.hide)
        self.clicked.connect(self.open_panel)
        self.timer=QTimer(self)
        self.timer.setInterval(1500)
        self.timer.timeout.connect(self.poll)
        self.timer.start()
        self.refresh()
    def build_panel(self):
        panel=QMenu(self)
        action=QWidgetAction(panel)
        action.setDefaultWidget(self.slider)
        panel.addAction(action)
        return panel
    def build_feedback(self):
        flags=(Qt.WindowType.ToolTip | Qt.WindowType.FramelessWindowHint
                 | Qt.WindowType.WindowDoesNotAcceptFocus
                 | Qt.WindowType.WindowTransparentForInput)
        popup=QFrame(self,flags)
        popup.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating,True)
        popup.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents,True)
        popup.setObjectName("volumeFeedback")
        popup.setStyleSheet(
            "QFrame#volumeFeedback { background: palette(window);"
            " border: 1px solid palette(shadow); border-radius: 4px; }"
        )
        layout=QVBoxLayout(popup)
        layout.setContentsMargins(8,8,8,8)
        self.feedback_slider=QSlider(Qt.Orientation.Vertical,popup)
        self.feedback_slider.setRange(0,100)
        self.feedback_slider.setMinimumHeight(140)
        self.feedback_slider.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        layout.addWidget(self.feedback_slider,0,Qt.AlignmentFlag.AlignHCenter)
        self.feedback_label=QLabel("0%",popup)
        self.feedback_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(self.feedback_label)
        popup.hide()
        return popup
    def show_feedback(self):
        if self.panel.isVisible():
            return
        self.feedback.adjustSize()
        from panel import panel_popup_position
        self.feedback.move(panel_popup_position(self,self.feedback.size(),right=True,gap=4))
        self.feedback.show()
        self.feedback_timer.start()
    def update_tooltip(self,value):
        title=i18n_text("Volume")
        message=(
            i18n_text("Unavailable") if value is None
            else f"{value}%"
        )
        self.setToolTip(f"{title}: {message}")
        self.slider.setToolTip(message)
        self.feedback_label.setText(message)
        if value is not None:
            self.feedback_slider.setValue(value)
    def refresh(self):
        self.setter,value=sound_read()
        self.slider.setEnabled(value is not None)
        if value is not None:
            previous=self.slider.blockSignals(True)
            self.slider.setValue(value)
            self.slider.blockSignals(previous)
        self.update_tooltip(value)
    def poll(self):
        if self.delay.isActive() or self.slider.isSliderDown():
            return
        self.refresh()
    def value_changed(self,value):
        self.update_tooltip(value)
        self.delay.start()
    def store(self):
        if self.setter is None:
            return
        if not self.setter(self.slider.value()):
            log_warning("sound", "system volume cannot be changed")
        self.refresh()
    def wheelEvent(self,event):
        if event.phase() == Qt.ScrollPhase.ScrollBegin:
            self.wheel_angle=self.wheel_pixels=0
        angle=event.angleDelta().y()
        pixels=event.pixelDelta().y()
        if angle:
            steps,self.wheel_angle=sound_wheel_steps(
                self.wheel_angle,angle,120,
            )
        elif pixels:
            steps,self.wheel_pixels=sound_wheel_steps(
                self.wheel_pixels,pixels,40,
            )
        else:
            event.ignore()
            return
        if steps:
            if self.setter is None and not self.delay.isActive():
                self.refresh()
            if self.setter is not None and self.slider.isEnabled():
                self.slider.setValue(
                    sound_clamp(self.slider.value() + steps * 5)
                )
                self.show_feedback()
        event.accept()
    def open_panel(self,checked=False):
        self.feedback_timer.stop()
        self.feedback.hide()
        if not self.delay.isActive():
            self.refresh()
        from panel import panel_popup_position
        self.panel.popup(panel_popup_position(self,self.panel.sizeHint(),right=True))
