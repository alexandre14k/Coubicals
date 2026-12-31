import os
import re
from pathlib import Path
from PyQt6 import sip
from PyQt6.QtCore import QEvent,QObject,QPropertyAnimation
from PyQt6.QtCore import Qt,QTimer,pyqtSignal
from PyQt6.QtWidgets import (
    QComboBox,
    QFormLayout,
    QFrame,
    QGraphicsOpacityEffect,
    QLabel,
    QPushButton,
    QSpinBox,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)
from core import core_instance
from i18n import I18nModel,i18n_subscribe
from session import session_load,session_save
class NotificationsI18n(I18nModel):
    translations={
        "Notifications":("Notifications", "Benachrichtigungen", "Notifiche", "Notificaciones"),
        "Silent mode":("Mode silencieux", "Ruhemodus", "Modalità silenziosa", "Modo silencioso"),
        "Popup position":("Position des notifications", "Benachrichtigungsposition", "Posizione notifiche", "Posición de notificaciones"),
        "Top left":("En haut à gauche", "Oben links", "In alto a sinistra", "Arriba a la izquierda"),
        "Top center":("En haut au centre", "Oben mittig", "In alto al centro", "Arriba en el centro"),
        "Top right":("En haut à droite", "Oben rechts", "In alto a destra", "Arriba a la derecha"),
        "Bottom left":("En bas à gauche", "Unten links", "In basso a sinistra", "Abajo a la izquierda"),
        "Bottom center":("En bas au centre", "Unten mittig", "In basso al centro", "Abajo en el centro"),
        "Bottom right":("En bas à droite", "Unten rechts", "In basso a destra", "Abajo a la derecha"),
        "Top offset":("Décalage supérieur", "Oberer Abstand", "Distanza superiore", "Desplazamiento superior"),
        "Bottom offset":("Décalage inférieur", "Unterer Abstand", "Distanza inferiore", "Desplazamiento inferior"),
        "Default":("Par défaut", "Standard", "Predefinito", "Predeterminado"),
        "Test":("Tester", "Testen", "Prova", "Probar"),
        "Test notification":("Notification de test", "Testbenachrichtigung", "Notifica di prova", "Notificación de prueba"),
        "This is a preview of your notification settings.":("Ceci est un aperçu des paramètres de notification.", "Dies ist eine Vorschau Ihrer Benachrichtigungseinstellungen.", "Questa è un'anteprima delle impostazioni delle notifiche.", "Esta es una vista previa de la configuración de notificaciones."),
    }
tr=NotificationsI18n()
POSITIONS=(
    ("top-left", "Top left"),("top-center", "Top center"),("top-right", "Top right"),
    ("bottom-left", "Bottom left"),("bottom-center", "Bottom center"),("bottom-right", "Bottom right"),
)
DEFAULT_POSITION= "top-right"
DEFAULT_OFFSET=8
MAX_OFFSET=2000
POPUP_WIDTH=300
SIDE_PADDING=8
POPUP_GAP=6
def notification_offset(value):
    try:
        return max(0,min(MAX_OFFSET,int(value)))
    except (ValueError,TypeError,OverflowError):
        return DEFAULT_OFFSET
def notification_options(values):
    position=values.get("notifications_position",DEFAULT_POSITION)
    if position not in dict(POSITIONS):
        position=DEFAULT_POSITION
    return (position,
            notification_offset(values.get("notifications_top_offset",DEFAULT_OFFSET)),
            notification_offset(values.get("notifications_bottom_offset",DEFAULT_OFFSET)))
def notifications_enabled():
    return session_load().get('notifications_enabled', 'true').lower() not in ('false', '0', 'off')
def notifications_set_enabled(enabled):
    from session import session_set
    session_set('notifications_enabled', 'true' if enabled else 'false')
    center=notifications_instance()
    if center is not None and not sip.isdeleted(center):
        center.enabled=bool(enabled)
        if not enabled:
            for frame in list(center.frames):
                center.dismiss(frame,False)
        center.changed.emit()
def notifications_options():
    return notification_options(session_load())
class NotificationSettingsSignal(QObject):
    changed=pyqtSignal()
def notifications_settings_signal():
    if not hasattr(notifications_settings_signal,"current"):
        notifications_settings_signal.current=NotificationSettingsSignal()
    return notifications_settings_signal.current
def notifications_set_options(position,top,bottom):
    values=session_load()
    values.update(notifications_position=position,
                  notifications_top_offset=str(top),
                  notifications_bottom_offset=str(bottom))
    position,top,bottom=notification_options(values)
    values.update(notifications_position=position,
                  notifications_top_offset=str(top),
                  notifications_bottom_offset=str(bottom))
    session_save(values)
    center=notifications_instance()
    if center is not None and not sip.isdeleted(center):
        center.configure(position,top,bottom)
    notifications_settings_signal().changed.emit()
def notification_width(workspace_width):
    return min(POPUP_WIDTH,max(0,workspace_width-2*SIDE_PADDING)
               if workspace_width>2*SIDE_PADDING else max(0,workspace_width))
def notification_layout(width,height,heights,position,top,bottom):
    result=[None]*len(heights)
    popup_width=notification_width(width)
    if popup_width<=0 or height<=0 or not heights:
        return result
    at_bottom=position.startswith("bottom")
    horizontal=position.rsplit("-",1)[-1]
    inset=min(SIDE_PADDING,max(0,(width-popup_width)//2))
    x=(inset if horizontal=="left" else (width-popup_width)//2
       if horizontal=="center" else width-popup_width-inset)
    size=[max(1,min(height,int(h))) for h in heights]
    requested=bottom if at_bottom else top
    offset=max(0,min(requested,height-size[-1]))
    room=height-offset
    used=0
    selected=[]
    for i in reversed(range(len(size))):
        extra=size[i]+(POPUP_GAP if selected else 0)
        if used+extra>room:
            break
        selected.append(i)
        used+=extra
    cursor=height-offset if at_bottom else offset
    for i in reversed(selected):
        h=size[i]
        y=cursor-h if at_bottom else cursor
        result[i]=(x,y,popup_width,h)
        cursor=y-POPUP_GAP if at_bottom else y+h+POPUP_GAP
    return result
class NotificationsSettings(QWidget):
    def __init__(self,tabs):
        super().__init__(tabs)
        self.tabs=tabs
        layout=QFormLayout(self)
        self.position=QComboBox(self)
        for value,label in POSITIONS:
            self.position.addItem(tr(label),value)
        self.top=QSpinBox(self)
        self.bottom=QSpinBox(self)
        for spin in (self.top,self.bottom):
            spin.setRange(0,MAX_OFFSET)
            spin.setSuffix(" px")
            spin.setKeyboardTracking(False)
        self.labels=[]
        for key,widget in (("Popup position",self.position),
                           ("Top offset",self.top),("Bottom offset",self.bottom)):
            label=QLabel(tr(key),self)
            label.setBuddy(widget)
            layout.addRow(label,widget)
            self.labels.append((key,label))
        self.reset_button=QPushButton(tr("Default"),self)
        layout.addRow(self.reset_button)
        self.test_button=QPushButton(tr("Test"),self)
        layout.addRow(self.test_button)
        self.position.currentIndexChanged.connect(self.store)
        self.top.valueChanged.connect(self.store)
        self.bottom.valueChanged.connect(self.store)
        self.reset_button.clicked.connect(self.reset)
        self.test_button.clicked.connect(self.test)
        notifications_settings_signal().changed.connect(self.refresh)
        i18n_subscribe(self.retranslate)
        self.refresh()
    def refresh(self):
        if sip.isdeleted(self):
            return
        position,top,bottom=notifications_options()
        widgets=(self.position,self.top,self.bottom)
        previous=[w.blockSignals(True) for w in widgets]
        try:
            self.position.setCurrentIndex(self.position.findData(position))
            self.top.setValue(top)
            self.bottom.setValue(bottom)
        finally:
            for widget,blocked in zip(widgets,previous):
                widget.blockSignals(blocked)
    def store(self,*ignored):
        notifications_set_options(self.position.currentData(),self.top.value(),self.bottom.value())
    def reset(self,*ignored):
        notifications_set_options(DEFAULT_POSITION,DEFAULT_OFFSET,DEFAULT_OFFSET)
    def test(self,*ignored):
        self.top.interpretText()
        self.bottom.interpretText()
        center=notifications_instance()
        if center is not None and not sip.isdeleted(center):
            center.show_test()
    def retranslate(self):
        if sip.isdeleted(self):
            return
        for key,label in self.labels:
            label.setText(tr(key))
        blocked=self.position.blockSignals(True)
        try:
            for row,(_,key) in enumerate(POSITIONS):
                self.position.setItemText(row,tr(key))
        finally:
            self.position.blockSignals(blocked)
        self.reset_button.setText(tr("Default"))
        self.test_button.setText(tr("Test"))
        if not sip.isdeleted(self.tabs):
            index=self.tabs.indexOf(self)
            if index>=0:
                self.tabs.setTabText(index,tr("Notifications"))
def notifications_settings_attach(window):
    if window is None:
        return
    tabs=getattr(window,"tabs",None)
    if not isinstance(tabs,QTabWidget):
        tabs=window.findChild(QTabWidget)
    if tabs is None or tabs.property("coubicalsNotificationsSettings"):
        return
    page=NotificationsSettings(tabs)
    tabs.addTab(page,tr("Notifications"))
    tabs.setProperty("coubicalsNotificationsSettings",True)
def notifications_roots():
    project=Path(__file__).resolve().parents[2]
    home=Path.home()
    roots={str(project),str(home),str(home.resolve())}
    return sorted(roots,key=len,reverse=True)
def notifications_strip_roots(text):
    for root in notifications_roots():
        text=text.replace(root + os.sep, "")
        pattern=re.escape(root) + r"(?![\w.-])"
        text=re.sub(pattern,lambda found:Path(root).name,text)
    return text
def notifications_tail(found):
    return re.split(r"[\\/]",found.group(1).rstrip("\\/"))[-1]
def notifications_relative(text):
    text=notifications_strip_roots(text.replace("\\\\", "\\"))
    start= r"(?:[A-Za-z]:[\\/]|/)"
    quoted = rf"(?<=['\"])({start}[^'\"]+)(?=['\"])"
    bare = rf"(?<![^\s(])({start}[^\s'\":,)]+)"
    text=re.sub(quoted,notifications_tail,text)
    return re.sub(bare,notifications_tail,text)
def notifications_open_text(title,message):
    try:
        from menu import menu_launch
        window=menu_launch("utility/texteditor")
        opener=getattr(window, "open_text",None)
        if not callable(opener):
            return False
        return opener(title, f"{title}\n\n{message}") is not None
    except Exception:
        from log import log_logger
        log_logger().exception("Notification inspection failed")
        return False
class NotificationsFrame(QFrame):
    done=pyqtSignal(object,bool)
    def __init__(self,parent,title,message):
        super().__init__(parent)
        self.title=title
        self.message=message
        self.setObjectName("notification")
        self.setStyleSheet(
            "#notification { background: #242424;"
            " border: 1px solid #555555; border-radius: 4px; }"
            "#notification QLabel { color: #fcfcfc; }"
        )
        self.setFixedWidth(POPUP_WIDTH)
        layout=QVBoxLayout(self)
        heading=self.add_label(layout,title)
        font=heading.font()
        font.setBold(True)
        heading.setFont(font)
        self.add_label(layout,message)
        self.build_fade()
    def add_label(self,layout,text):
        label=QLabel(text)
        label.setTextFormat(Qt.TextFormat.PlainText)
        label.setWordWrap(True)
        layout.addWidget(label)
        return label
    def build_fade(self):
        effect=QGraphicsOpacityEffect(self)
        self.setGraphicsEffect(effect)
        self.fade=QPropertyAnimation(effect, b"opacity",self)
        self.fade.setDuration(2000)
        self.fade.setStartValue(1.0)
        self.fade.setEndValue(0.0)
        self.fade.finished.connect(
            lambda:self.done.emit(self,False)
        )
        self.delay=QTimer(self)
        self.delay.setSingleShot(True)
        self.delay.timeout.connect(self.fade.start)
        self.delay.start(3000)
    def mousePressEvent(self,event):
        if event.button() == Qt.MouseButton.LeftButton:
            self.done.emit(self,True)
            event.accept()
        else:
            super().mousePressEvent(event)
class NotificationsCenter(QObject):
    changed=pyqtSignal()
    def __init__(self,area):
        super().__init__(area)
        self.area=area
        self.frames=[]
        self.unread=[]
        self.enabled=notifications_enabled()
        self.position,self.top_offset,self.bottom_offset=notifications_options()
        area.installEventFilter(self)
    def show_test(self):
        for frame in list(self.frames):
            if getattr(frame,"preview",False):
                self.dismiss(frame,False)
        self.show_message(("info",tr("Test notification"),
                           tr("This is a preview of your notification settings.")),
                          preview=True)
    def show_message(self,payload,preview=False):
        level,title,message=payload
        title=notifications_relative(title)
        message=notifications_relative(message)
        if not self.enabled and not preview:
            self.keep(title,message)
            return
        frame=NotificationsFrame(self.area,title,message)
        frame.preview=bool(preview)
        frame.done.connect(self.dismiss)
        self.frames.append(frame)
        if not preview:
            while len(self.frames)>5:
                victim=next((item for item in self.frames if getattr(item,"preview",False)),
                            self.frames[0])
                self.dismiss(victim,False)
        frame.show()
        self.arrange()
    def dismiss(self,frame,clicked):
        if frame not in self.frames:
            return
        self.frames.remove(frame)
        frame.delay.stop()
        frame.fade.stop()
        frame.hide()
        title,message=frame.title,frame.message
        frame.deleteLater()
        if not getattr(frame,"preview",False) and (not clicked or not notifications_open_text(title,message)):
            self.keep(title,message)
        self.arrange()
    def keep(self,title,message):
        self.unread.append((title,message))
        del self.unread[:-20]
        self.changed.emit()
    def inspect(self,entry):
        if not any(item is entry for item in self.unread):
            return False
        if not notifications_open_text(*entry):
            return False
        for index,item in enumerate(self.unread):
            if item is entry:
                del self.unread[index]
                self.changed.emit()
                break
        return True
    def consume(self,index=None):
        if index is None:
            self.unread.clear()
            self.changed.emit()
        elif 0 <= index < len(self.unread):
            return self.inspect(self.unread[index])
    def configure(self,position,top,bottom):
        self.position,self.top_offset,self.bottom_offset=position,top,bottom
        self.arrange()
    def arrange(self):
        width,height=self.area.width(),self.area.height()
        popup_width=notification_width(width)
        heights=[]
        for frame in self.frames:
            if popup_width>0 and frame.width()!=popup_width:
                frame.setFixedWidth(popup_width)
            natural=frame.layout().totalHeightForWidth(popup_width)
            if natural<=0:
                natural=frame.sizeHint().height()
            heights.append(max(1,natural))
        placements=notification_layout(width,height,heights,self.position,
                                       self.top_offset,self.bottom_offset)
        for frame,placement in zip(self.frames,placements):
            if placement is None:
                frame.hide()
                continue
            x,y,w,h=placement
            frame.resize(w,h)
            frame.move(x,y)
            frame.show()
            frame.raise_()
    def eventFilter(self,watched,event):
        if event.type() == QEvent.Type.Resize:
            self.arrange()
        return False
def notifications_instance():
    return getattr(notifications_instance, "current",None)
def notifications_setup(window):
    center=NotificationsCenter(window.workspace)
    notifications_instance.current=center
    core_instance().register("notification",center.show_message)
    return center
