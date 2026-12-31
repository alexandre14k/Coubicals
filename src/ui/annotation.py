import math
from PyQt6.QtCore import QEvent,QObject,QPointF,Qt,QTimer
from PyQt6.QtGui import QColor,QKeySequence,QPainter,QPainterPath,QPen
from PyQt6.QtWidgets import QApplication,QLabel,QWidget
from shortcuts import shortcuts_defaults,shortcuts_sequence
from i18n import i18n_text
ANNOTATION_COLORS=(
    ("Yellow", "#ffff00"),("Orange", "#ffa500"),
    ("Red", "#ff0000"),("Lime", "#00ff00"),
    ("Light blue", "#87cefa"),("Magenta", "#ff00ff"),
    ("Black", "#000000"),("White", "#ffffff"),
)
ANNOTATION_WIDTH=8
PALETTE_RADIUS=62
SWATCH_RADIUS=20
class DesktopAnnotations(QWidget):
    def __init__(self,desktop):
        super().__init__(desktop)
        self.desktop=desktop
        self.enabled=False
        self.strokes=[]
        self.current=None
        self.color=ANNOTATION_COLORS[0][1]
        self.palette_center=None
        self.setMouseTracking(True)
        self.setAutoFillBackground(False)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents,True)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.hide()
    def set_enabled(self,enabled):
        self.enabled=bool(enabled)
        self.current=None
        self.palette_center=None
        self.setToolTip("")
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents,not self.enabled)
        self.setGeometry(self.desktop.rect())
        if self.enabled:
            self.setCursor(Qt.CursorShape.CrossCursor)
            self.show()
            self.raise_()
            self.setFocus()
            self.desktop.shortcut_overlay.raise_label()
        else:
            self.unsetCursor()
            self.setVisible(bool(self.strokes))
            self.desktop.setFocus()
        self.update()
    def clear(self):
        self.strokes.clear()
        self.current=None
        self.palette_center=None
        self.setToolTip("")
        if not self.enabled:
            self.hide()
        self.desktop.update()
        self.update()
    def mousePressEvent(self,event):
        if self.enabled and event.button() == Qt.MouseButton.LeftButton:
            point=QPointF(event.position())
            if self.palette_center is not None:
                choice=self.swatch_at(point)
                if choice is not None:
                    self.color=ANNOTATION_COLORS[choice][1]
                self.close_palette()
                event.accept()
                return
            path=QPainterPath(point)
            self.current=(point,path,self.color)
            self.strokes.append(self.current)
            self.update()
            event.accept()
        else:
            event.ignore()
    def mouseMoveEvent(self,event):
        if self.enabled and self.palette_center is not None:
            choice=self.swatch_at(event.position())
            self.setToolTip(i18n_text(ANNOTATION_COLORS[choice][0]) if choice is not None else "")
            event.accept()
            return
        if self.current is not None and event.buttons() & Qt.MouseButton.LeftButton:
            self.current[1].lineTo(event.position())
            self.update()
            event.accept()
        else:
            event.ignore()
    def mouseReleaseEvent(self,event):
        if self.current is not None and event.button() == Qt.MouseButton.LeftButton:
            self.current[1].lineTo(event.position())
            self.current=None
            self.update()
            event.accept()
        else:
            event.ignore()
    def keyPressEvent(self,event):
        if event.key() == Qt.Key.Key_Escape:
            if self.palette_center is not None:
                self.close_palette()
            else:
                self.set_enabled(False)
            event.accept()
        else:
            event.ignore()
    def close_palette(self):
        self.palette_center=None
        self.setToolTip("")
        self.update()
    def open_palette(self,point):
        margin=PALETTE_RADIUS + SWATCH_RADIUS + 5
        x=min(max(point.x(),margin),self.width() - margin) if self.width() >= 2 * margin else self.width() / 2
        y=min(max(point.y(),margin),self.height() - margin) if self.height() >= 2 * margin else self.height() / 2
        self.palette_center=QPointF(x,y)
        self.setToolTip("")
        self.update()
    def swatches(self):
        if self.palette_center is None:
            return []
        return [
            self.palette_center + QPointF(PALETTE_RADIUS * math.cos(angle),
                                          PALETTE_RADIUS * math.sin(angle))
            for angle in (-math.pi / 2 + i * math.tau / len(ANNOTATION_COLORS)
                          for i in range(len(ANNOTATION_COLORS)))
        ]
    def swatch_at(self,point):
        for index,center in enumerate(self.swatches()):
            delta=point - center
            if math.hypot(delta.x(),delta.y()) <= SWATCH_RADIUS:
                return index
        return None
    def contextMenuEvent(self,event):
        self.current=None
        if self.enabled:
            if self.palette_center is None:
                self.open_palette(event.pos())
            else:
                self.close_palette()
        else:
            self.desktop.popup_context(event.globalPos(),self.desktop.mapFromGlobal(event.globalPos()))
        event.accept()
    def paint_palette(self,painter):
        center=self.palette_center
        if center is None:
            return
        painter.setBrush(QColor(35,35,35,225))
        painter.setPen(QPen(QColor("#858585"),1))
        radius=PALETTE_RADIUS + SWATCH_RADIUS + 4
        painter.drawEllipse(center,radius,radius)
        for (_,color),swatch in zip(ANNOTATION_COLORS,self.swatches()):
            painter.setBrush(QColor(color))
            painter.setPen(QPen(QColor("#999999"),1))
            painter.drawEllipse(swatch,SWATCH_RADIUS,SWATCH_RADIUS)
            if color == self.color:
                painter.setBrush(Qt.BrushStyle.NoBrush)
                painter.setPen(QPen(QColor("#ffffff"),2))
                painter.drawEllipse(swatch,SWATCH_RADIUS + 3,SWATCH_RADIUS + 3)
        painter.setPen(QPen(QColor("#aaaaaa"),1))
        painter.setBrush(QColor(self.color))
        painter.drawEllipse(center,10,10)
    def paintEvent(self,event):
        painter=QPainter(self)
        try:
            painter.setRenderHint(QPainter.RenderHint.Antialiasing)
            for point,path,color in self.strokes:
                pen=QPen(QColor(color),ANNOTATION_WIDTH)
                pen.setCapStyle(Qt.PenCapStyle.RoundCap)
                pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
                painter.setPen(pen)
                if path.elementCount() <= 1:
                    painter.drawPoint(point)
                else:
                    painter.drawPath(path)
            self.paint_palette(painter)
        finally:
            painter.end()
def shortcut_visible(sequence):
    if sequence.isEmpty():
        return False
    for i in range(sequence.count()):
        combination=sequence[i]
        key=combination.key()
        modifiers=combination.keyboardModifiers()
        if key in (Qt.Key.Key_Control,Qt.Key.Key_Alt,Qt.Key.Key_Meta,
                   Qt.Key.Key_Shift,Qt.Key.Key_unknown):
            return False
        command=(Qt.KeyboardModifier.ControlModifier
                   | Qt.KeyboardModifier.AltModifier
                   | Qt.KeyboardModifier.MetaModifier)
        if modifiers & command:
            continue
        if Qt.Key.Key_F1.value <= key.value <= Qt.Key.Key_F35.value:
            continue
        if key.value < Qt.Key.Key_Escape.value:
            return False
        if not any(sequence == shortcuts_sequence(name)
                   for name in shortcuts_defaults()):
            return False
    return True
class DesktopShortcutOverlay(QObject):
    def __init__(self,desktop):
        super().__init__(desktop)
        self.desktop=desktop
        self.enabled=False
        self.label=QLabel(desktop)
        self.label.setTextFormat(Qt.TextFormat.PlainText)
        self.label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.label.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents,True)
        self.label.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.label.setStyleSheet(
            "QLabel { color: white; background: rgba(15, 15, 15, 220);"
            " border-radius: 6px; padding: 6px 15px; font-size: 15pt;"
            " font-weight: bold; }"
        )
        self.label.hide()
        self.timer=QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.timeout.connect(self.label.hide)
    def set_enabled(self,enabled):
        enabled=bool(enabled)
        if enabled == self.enabled:
            return
        self.enabled=enabled
        app=QApplication.instance()
        if enabled:
            app.installEventFilter(self)
        else:
            app.removeEventFilter(self)
            self.timer.stop()
            self.label.hide()
    def belongs_to_coubicals(self,owner):
        root=self.desktop.window()
        while owner is not None:
            if owner is root or owner is self.desktop:
                return True
            owner=owner.parent()
        return False
    def eventFilter(self,watched,event):
        kind=event.type()
        if kind not in (QEvent.Type.KeyPress,QEvent.Type.Shortcut):
            return False
        if not self.enabled or not self.belongs_to_coubicals(watched):
            return False
        if kind == QEvent.Type.KeyPress:
            if event.isAutoRepeat():
                return False
            modifiers=event.modifiers()
            if (modifiers & Qt.KeyboardModifier.GroupSwitchModifier or
                    (modifiers & Qt.KeyboardModifier.ControlModifier
                     and modifiers & Qt.KeyboardModifier.AltModifier
                     and event.text().isprintable())):
                return False
            sequence=QKeySequence(event.keyCombination())
        else:
            sequence=event.key()
        if shortcut_visible(sequence):
            self.show_sequence(sequence)
        return False
    def show_sequence(self,sequence):
        text=sequence.toString(QKeySequence.SequenceFormat.NativeText)
        if not text:
            return
        self.label.setText(text)
        self.label.adjustSize()
        self.position()
        self.label.show()
        self.label.raise_()
        self.timer.start(1600)
    def position(self):
        size=self.label.size()
        self.label.move(max(0,(self.desktop.width() - size.width()) // 2),
                        max(0,self.desktop.height() - size.height() - 24))
    def raise_label(self):
        if self.label.isVisible():
            self.position()
            self.label.raise_()
