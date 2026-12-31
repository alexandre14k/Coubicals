from PyQt6 import sip
from PyQt6.QtCore import QPoint,QTimer,Qt,pyqtSignal
from PyQt6.QtGui import QColor,QPainter,QPen
from PyQt6.QtWidgets import QAbstractButton,QTabBar,QTabWidget,QToolButton
from i18n import i18n_text
from session import session_get
TAB_CLOSE_GAP=4
TAB_STYLE = """
QTabBar::tab {
    background: palette(button);
    color: palette(window-text);
    border: 1px solid palette(mid);
    margin-right: 2px;
    padding: 4px 8px;
}
QTabBar::tab:selected {
    background: palette(base);
    border-color: palette(shadow);
}
QTabBar::tab:hover:!selected {
    background: palette(window);
}
QTabBar::close-button {
    margin-right: 4px;
}
"""
def tabs_step_index(index,count,direction):
    if count <= 0:
        return -1
    return (max(index,0) + direction) % count
def tabs_is_close_button(button):
    if not isinstance(button,QAbstractButton):
        return False
    bar=button.parentWidget()
    if not isinstance(bar,QTabBar) or not bar.property("coubicalsEditorCloseSpacing"):
        return False
    return bar.tabsClosable() and any(
        bar.tabButton(index,side) is button
        for index in range(bar.count())
        for side in (QTabBar.ButtonPosition.RightSide,QTabBar.ButtonPosition.LeftSide)
    )
def tabs_paint_close(button):
    painter=QPainter(button)
    try:
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        color=QColor("#ffffff" if session_get("theme") == "dark" else "#000000")
        if not button.isEnabled():
            color.setAlpha(100)
        if button.underMouse() or button.isDown():
            background=QColor(color)
            background.setAlpha(35 if button.isDown() else 22)
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(background)
            painter.drawRoundedRect(button.rect().adjusted(1,1,-1,-1),3,3)
        pen=QPen(color)
        pen.setWidthF(1.5)
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        painter.setPen(pen)
        centre=button.rect().center()
        half=max(2,min(5,(min(button.width(),button.height()) - 4) // 2))
        painter.drawLine(centre + QPoint(-half,-half),centre + QPoint(half,half))
        painter.drawLine(centre + QPoint(-half,half),centre + QPoint(half,-half))
    finally:
        painter.end()
def tabs_space_close_buttons(bar):
    if sip.isdeleted(bar):
        return
    bar._coubicals_spacing_pending=False
    if not bar.tabsClosable():
        return
    target=int(bar.property("coubicalsCloseGap") or TAB_CLOSE_GAP)
    for index in range(bar.count()):
        tab=bar.tabRect(index)
        button=bar.tabButton(index,QTabBar.ButtonPosition.RightSide)
        if button is None or button.isHidden():
            continue
        rect=button.geometry()
        gap=tab.right() - rect.right()
        if gap != target and tab.width() >= button.width() + target:
            button.move(button.x() + gap - target,button.y())
def tabs_schedule_spacing(bar):
    if getattr(bar, "_coubicals_spacing_pending",False):
        return
    bar._coubicals_spacing_pending=True
    QTimer.singleShot(0,lambda:tabs_space_close_buttons(bar))
class CoubicalsTabBar(QTabBar):
    def __init__(self,parent=None):
        super().__init__(parent)
        self.setExpanding(False)
        self.setElideMode(Qt.TextElideMode.ElideRight)
        self.setUsesScrollButtons(True)
        self.setProperty("coubicalsCloseSpacing",True)
        self.setProperty("coubicalsEditorCloseSpacing",True)
        self.setProperty("coubicalsCloseGap",TAB_CLOSE_GAP)
        self.setStyleSheet(TAB_STYLE)
        self._wheel=0
    def step(self,direction):
        if self.count() > 1:
            self.setCurrentIndex(tabs_step_index(
                self.currentIndex(),self.count(),direction))
    def wheelEvent(self,event):
        delta=event.angleDelta().y() or event.angleDelta().x()
        if self.count() <= 1:
            self._wheel=0
            super().wheelEvent(event)
            return
        if not delta:
            super().wheelEvent(event)
            return
        self._wheel += delta
        steps=abs(self._wheel) // 120
        if steps:
            direction=1 if self._wheel > 0 else -1
            self._wheel -= direction * steps * 120
            self.step(-direction * steps)
        event.accept()
    def mouseReleaseEvent(self,event):
        if event.button() == Qt.MouseButton.MiddleButton:
            index=self.tabAt(event.position().toPoint())
            if index >= 0 and self.tabsClosable():
                self.tabCloseRequested.emit(index)
                event.accept()
                return
        super().mouseReleaseEvent(event)
class CoubicalsTabs(QTabWidget):
    """Use one configuration while leaving tab creation/closing to each app."""
    newRequested=pyqtSignal()
    bar_type=CoubicalsTabBar
    def __init__(self,parent=None,*,new_label=None):
        super().__init__(parent)
        self.setTabBar(self.bar_type())
        self.setTabsClosable(True)
        self.setMovable(True)
        self.setDocumentMode(False)
        self.new_button=None
        if new_label is not None:
            button=QToolButton(self)
            button.setText("+")
            button.setToolTip(i18n_text(new_label))
            button.setAccessibleName(i18n_text(new_label))
            button.clicked.connect(lambda checked=False:self.newRequested.emit())
            self.setCornerWidget(button,Qt.Corner.TopRightCorner)
            self.new_button=button
    def step(self,direction):
        self.tabBar().step(direction)
