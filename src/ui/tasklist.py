from pathlib import Path
from PyQt6.QtCore import QSize,Qt,QTimer
from PyQt6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QPushButton,
    QScrollArea,
    QWidget,
)
from icons import icons_get
from windows import windows_manager
def tasklist_tooltip(window):
    path=getattr(window, "file_path",None)
    if path is None:
        return window.title
    path=Path(path)
    try:
        return str(path.relative_to(Path.home()))
    except ValueError:
        return str(path)
class Tasklist(QScrollArea):
    def __init__(self,manager,parent=None):
        super().__init__(parent)
        self.manager=manager
        self.buttons={}
        self.setFrameShape(QFrame.Shape.NoFrame)
        self.setFixedHeight(32)
        self.setWidgetResizable(True)
        hidden=Qt.ScrollBarPolicy.ScrollBarAlwaysOff
        self.setHorizontalScrollBarPolicy(hidden)
        self.setVerticalScrollBarPolicy(hidden)
        content=QWidget()
        self.row=QHBoxLayout(content)
        self.row.setContentsMargins(0,0,0,0)
        self.row.setSpacing(2)
        self.row.addStretch(1)
        self.setWidget(content)
        manager.changed.connect(self.sync)
        self.sync()
    def add_button(self,window):
        button=QPushButton()
        button.setCheckable(True)
        button.setFixedSize(40,30)
        button.setIconSize(QSize(22,22))
        button.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        button.clicked.connect(
            lambda checked=False:self.select(window)
        )
        self.row.insertWidget(self.row.count() - 1,button)
        self.buttons[window]=button
    def select(self,window):
        self.manager.toggle(window)
        self.sync()
    def drop_closed(self):
        for window in list(self.buttons):
            if window not in self.manager.windows:
                button=self.buttons.pop(window)
                button.hide()
                button.deleteLater()
    def sync(self):
        self.drop_closed()
        for window in self.manager.windows:
            if window not in self.buttons:
                self.add_button(window)
            button=self.buttons[window]
            name=getattr(window, "icon_name", "file")
            button.setIcon(icons_get(name))
            button.setToolTip(tasklist_tooltip(window))
            button.setChecked(window is self.manager.active)
        QTimer.singleShot(50,self.reveal_active)
    def reveal_active(self):
        button=self.buttons.get(self.manager.active)
        if button is not None:
            self.ensureWidgetVisible(button,0,0)
    def wheelEvent(self,event):
        delta=event.angleDelta()
        step=delta.y() or delta.x()
        bar=self.horizontalScrollBar()
        bar.setValue(bar.value() - step // 2)
        event.accept()
def tasklist_setup(taskbar):
    tasklist=Tasklist(windows_manager())
    taskbar.add_item("tasklist",tasklist)
    return tasklist