import sys
import time
from PyQt6 import sip
from PyQt6.QtCore import QAbstractNativeEventFilter,QObject,QSize,QTimer,Qt,pyqtSlot
from PyQt6.QtWidgets import (
    QApplication,QDialog,QHBoxLayout,QLabel,QPushButton,QStyle,
    QToolButton,QVBoxLayout,QWidget,
)
from dialogs import DialogsOverlay
from i18n import I18nModel
from log import log_info,log_logger
class StandbyI18n(I18nModel):
    translations={
        "System pause":("Pause système", "Systempause", "Pausa di sistema", "Pausa del sistema"),
        "Press Continue to resume Coubicals.":("Cliquez sur Continuer pour reprendre Coubicals.", "Zum Fortsetzen von Coubicals auf Weiter klicken.", "Premi Continua per riprendere Coubicals.", "Pulsa Continuar para reanudar Coubicals."),
        "Continue":("Continuer", "Weiter", "Continua", "Continuar"),
        "Session":("Session", "Sitzung", "Sessione", "Sesión"),
        "Exit":("Quitter", "Beenden", "Esci", "Salir"),
        "Back":("Retour", "Zurück", "Indietro", "Volver"),
        "Return to Coubicals\nwithout any changes":("Revenir à Coubicals\nsans rien modifier", "Zu Coubicals zurückkehren\nohne Änderungen", "Torna a Coubicals\nsenza alcuna modifica", "Volver a Coubicals\nsin realizar cambios"),
        "Pause":("Pause", "Pause", "Pausa", "Pausa"),
        "Close Coubicals and\nend this session":("Fermer Coubicals et\nterminer cette session", "Coubicals schließen und\ndiese Sitzung beenden", "Chiudi Coubicals e\ntermina questa sessione", "Cierra Coubicals y\ntermina esta sesión"),
        "Keep apps open\nuntil you continue":("Garder les applications ouvertes\njusqu'à la reprise", "Apps geöffnet lassen\nbis es weitergeht", "Mantieni le app aperte\nfino alla ripresa", "Mantén las aplicaciones abiertas\nhasta continuar"),
    }
def standby_gap(previous,current,native=False):
    wall=current[0] - previous[0]
    monotonic=current[1] - previous[1]
    return (wall > 4. and wall - monotonic > 3.) or (
        not native and monotonic > 15. and wall > 15.)
class StandbyOverlay(QDialog):
    def __init__(self,owner,resume):
        super().__init__(owner)
        self.boundary=DialogsOverlay(owner)
        self.boundary.system_pause_priority=True
        self.setWindowFlags(Qt.WindowType.Widget)
        self.setMinimumWidth(300)
        layout=QVBoxLayout(self)
        layout.setContentsMargins(24,20,24,20)
        layout.setSpacing(14)
        self.heading=QLabel()
        font=self.heading.font()
        font.setBold(True)
        self.heading.setFont(font)
        self.heading.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(self.heading)
        self.message=QLabel()
        self.message.setWordWrap(True)
        self.message.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(self.message)
        self.button=QPushButton()
        self.button.setDefault(True)
        self.button.clicked.connect(resume)
        layout.addWidget(self.button,0,Qt.AlignmentFlag.AlignCenter)
        self.translate()
    def translate(self):
        tr=StandbyI18n()
        self.setWindowTitle(tr("System pause"))
        self.heading.setText(tr("System pause"))
        self.message.setText(tr("Press Continue to resume Coubicals."))
        self.button.setText(tr("Continue"))
    def reject(self):
        pass
    def closeEvent(self,event):
        event.ignore()
    def present(self):
        self.translate()
        if self.boundary.panel is not self:
            self.boundary.attach(self)
        self.boundary.present()
        self.button.setFocus()
    def hide(self):
        super().hide()
        self.boundary.hide()
class SessionChoice(QDialog):
    def __init__(self,owner,exit_session,pause):
        super().__init__(owner)
        self.boundary=DialogsOverlay(owner)
        self.setWindowFlags(Qt.WindowType.Widget)
        self.finished.connect(self.finish_boundary)
        tr=StandbyI18n()
        self.setWindowTitle(tr("Session"))
        layout=QHBoxLayout(self)
        layout.setContentsMargins(24,20,24,20)
        layout.setSpacing(22)
        for label,description,icon,callback in (
                ("Exit", "Close Coubicals and\nend this session",
                 QStyle.StandardPixmap.SP_DialogCloseButton,exit_session),
                ("Pause", "Keep apps open\nuntil you continue",
                 QStyle.StandardPixmap.SP_MediaPause,pause),
                ("Back", "Return to Coubicals\nwithout any changes",
                 QStyle.StandardPixmap.SP_ArrowBack,None)):
            column=QVBoxLayout()
            column.setAlignment(Qt.AlignmentFlag.AlignHCenter)
            button=QToolButton()
            button.setText(tr(label))
            button.setIcon(self.style().standardIcon(icon))
            button.setIconSize(QSize(40,40))
            button.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextUnderIcon)
            button.setMinimumSize(142,90)
            button.clicked.connect(lambda checked=False,run=callback:self.choose(run))
            column.addWidget(button,0,Qt.AlignmentFlag.AlignHCenter)
            text=QLabel(tr(description))
            text.setAlignment(Qt.AlignmentFlag.AlignCenter)
            column.addWidget(text)
            layout.addLayout(column,1)
    def present(self):
        self.boundary.attach(self,self.windowTitle())
        self.boundary.present()
        self.setFocus()
    def finish_boundary(self,_result):
        self.boundary.hide()
        self.boundary.deleteLater()
    def choose(self,callback):
        if callback is None:
            self.reject()
            return
        self.accept()
        callback()
class StandbyWindowsFilter(QAbstractNativeEventFilter):
    def __init__(self,controller):
        super().__init__()
        self.controller=controller
    def nativeEventFilter(self,kind,message):
        if bytes(kind) in (b"windows_generic_MSG", b"windows_dispatcher_MSG"):
            import ctypes
            from ctypes import wintypes
            try:
                msg=wintypes.MSG.from_address(int(message))
                if msg.message == 0x0218:
                    if msg.wParam == 0x0004:
                        self.controller.prepare_for_sleep(True)
                    elif msg.wParam in (0x0007,0x0012):
                        self.controller.prepare_for_sleep(False)
            except Exception:
                log_logger().exception("standby: native message failed")
        return False,0
class StandbyController(QObject):
    def __init__(self,application,window):
        super().__init__(window)
        self.application=application
        self.window=window
        self.overlay=StandbyOverlay(window,self.continue_system)
        self.paused=False
        self.sleep_pending=False
        self.participants=[]
        self.native=False
        self.filter=None
        self.bus=None
        self.last=self.clock()
        self.continued_at=-float("inf")
        self.timer=QTimer(self)
        self.timer.setInterval(500)
        self.timer.timeout.connect(self.heartbeat)
        self.connect_power_events()
        self.timer.start()
    @staticmethod
    def clock():
        return time.time(),time.monotonic()
    def connect_power_events(self):
        if sys.platform == "win32":
            self.filter=StandbyWindowsFilter(self)
            self.application.installNativeEventFilter(self.filter)
            self.native=True
        elif sys.platform.startswith("linux"):
            try:
                from PyQt6.QtDBus import QDBusConnection
                bus=QDBusConnection.systemBus()
                if bus.isConnected():
                    self.native=bool(bus.connect(
                        "org.freedesktop.login1", "/org/freedesktop/login1",
                        "org.freedesktop.login1.Manager", "PrepareForSleep",
                        self.prepare_for_sleep))
                    if self.native:
                        self.bus=bus
            except (ImportError,RuntimeError,TypeError):
                self.native=False
    def heartbeat(self):
        now=self.clock()
        gap=standby_gap(self.last,now,self.native)
        self.last=now
        if gap:
            self.sleep_pending=False
            self.pause_system("clock gap")
        elif self.paused and not self.sleep_pending and not self.overlay.isVisible():
            self.overlay.present()
    @pyqtSlot(bool)
    def prepare_for_sleep(self,sleeping):
        self.last=self.clock()
        if sleeping:
            self.sleep_pending=True
            self.pause_system("system standby")
        else:
            was_pending=self.sleep_pending
            self.sleep_pending=False
            if (not was_pending and not self.paused and
                    time.monotonic() - self.continued_at < 2.):
                return
            self.pause_system("system wake")
    def pause_system(self,reason):
        if self.paused:
            if not self.sleep_pending:
                self.overlay.present()
            return
        self.paused=True
        popup=QApplication.activePopupWidget()
        if popup is not None:
            popup.close()
        self.overlay.present()
        animations=sys.modules.get("animations")
        ghost=getattr(animations, "animations_ghost",None)
        for finish in tuple(getattr(ghost, "active",())):
            try:
                finish()
            except Exception:
                log_logger().exception("standby: animation cleanup failed")
        self.participants=[]
        for widget in self.window.findChildren(QWidget):
            if sip.isdeleted(widget):
                continue
            suspend=getattr(widget, "system_suspend",None)
            resume=getattr(widget, "system_continue",None)
            if callable(suspend) and callable(resume):
                self.participants.append(widget)
                try:
                    suspend()
                except Exception:
                    log_logger().exception("standby: application pause failed")
        self.overlay.boundary.raise_()
        self.overlay.button.setFocus()
        log_info("standby",reason)
    def continue_system(self):
        if not self.paused:
            return
        self.paused=False
        self.sleep_pending=False
        self.last=self.clock()
        self.continued_at=self.last[1]
        self.overlay.hide()
        participants,self.participants=self.participants,[]
        for widget in participants:
            if not sip.isdeleted(widget):
                try:
                    widget.system_continue()
                except Exception:
                    log_logger().exception("standby: application resume failed")
        self.window.update()
        log_info("standby", "Coubicals resumed")
    def stop(self):
        self.timer.stop()
        if self.filter is not None:
            self.application.removeNativeEventFilter(self.filter)
            self.filter=None
        if self.bus is not None:
            try:
                self.bus.disconnect(
                    "org.freedesktop.login1", "/org/freedesktop/login1",
                    "org.freedesktop.login1.Manager", "PrepareForSleep",
                    self.prepare_for_sleep)
            except (RuntimeError,TypeError):
                pass
            self.bus=None
        self.overlay.hide()
