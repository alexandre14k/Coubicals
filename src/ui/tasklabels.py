from pathlib import Path
from PyQt6 import sip
from PyQt6.QtCore import Qt,QSize,QTimer
from PyQt6.QtGui import QIcon,QPixmap,QPainter,QColor,QFont
from PyQt6.QtWidgets import QComboBox,QSizePolicy
from i18n import i18n_text,I18nModel
class TaskI18n(I18nModel):
    translations={
        "Desktop":("Bureau","Desktop","Desktop","Escritorio"),
    }
tr=TaskI18n()
THEMES={
    "desktop":("user-desktop","▣"),
    "ide":("applications-development","</>"),
    "numbers":("applications-games","▦"),
    "texteditor":("accessories-text-editor","≡"),
    "viewer":("image-viewer","▧"),
    "player":("multimedia-player","▶"),
    "hexeditor":("accessories-text-editor","0x"),
    "archive":("package-x-generic","▤"),
    "calculator":("accessories-calculator","±"),
    "terminal":("utilities-terminal",">_"),
    "paint":("applications-graphics","✎"),
    "screenshot":("applets-screenshooter","▣"),
    "browser":("web-browser","◎"),
    "pdfviewer":("application-pdf","PDF"),
    "display":("x-office-presentation","▰"),
    "settings":("preferences-system","⚙"),
}
def app_icon(name):
    from menu import menu_blue_icon
    name=name.rsplit("/",1)[-1]
    if name=="filemanager":
        return menu_blue_icon("folder")
    theme,glyph=THEMES.get(name,("application-x-executable","▣"))
    if name in ("archive","display","pdfviewer"):
        import iconstyle
        helper=getattr(iconstyle,{"archive":"archive_icon","display":"display_icon","pdfviewer":"pdf_icon"}[name],None)
        if callable(helper):
            return helper()
    icon=QIcon.fromTheme(theme)
    if not icon.isNull():return icon
    pix=QPixmap(48,48)
    pix.fill(Qt.GlobalColor.transparent)
    painter=QPainter(pix)
    try:
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor("#326da2"))
        painter.drawRoundedRect(2,2,44,44,6,6)
        painter.setPen(QColor("#ffffff"))
        font=QFont("Sans Serif")
        font.setPixelSize(18 if len(glyph)>1 else 28)
        font.setBold(True)
        painter.setFont(font)
        painter.drawText(pix.rect(),Qt.AlignmentFlag.AlignCenter,glyph)
    finally:
        painter.end()
    return QIcon(pix)
def window_app(window):
    route=getattr(window,"_coubicals_i18n_route","")
    name=route.rsplit("/",1)[-1] if route else ""
    if not name:
        name=window.__class__.__name__.removesuffix("Window").casefold()
    return name
def window_label(window,compact):
    from menu import APP_LABELS
    name=window_app(window)
    label=i18n_text(APP_LABELS.get(name,(name.capitalize(),""))[0])
    if not compact:return str(getattr(window,"title",label))
    path=getattr(window,"file_path",None)
    if not path:
        current=getattr(window,"current_page",None)
        if callable(current):
            page=current()
            path=getattr(page,"path",None)
    if path:
        try: return f"{label} : {Path(path).name}"
        except (TypeError,ValueError):pass
    return label
class TaskLabels(QComboBox):
    """Keep the original taskbar construction API, using a single selector."""
    def __init__(self,parent=None,compact=True):
        super().__init__(parent)
        self.compact=True
        self.setSizePolicy(QSizePolicy.Policy.Expanding,QSizePolicy.Policy.Fixed)
        self.setMinimumWidth(0)
        self.setIconSize(QSize(20,20))
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        self.setMinimumContentsLength(0)
        self.view().setTextElideMode(Qt.TextElideMode.ElideRight)
        self.current_manager=None
        self.windows=None
        self.showing_desktop=False
        self.activated.connect(self.select_window)
        self.timer=QTimer(self)
        self.timer.timeout.connect(self.refresh)
        self.timer.start(250)
        self.refresh()
    def refresh(self):
        if self.showing_desktop:
            return
        from windows import windows_manager
        manager=windows_manager()
        if manager is not None and sip.isdeleted(manager):
            manager=None
        if manager is not self.current_manager:
            previous=self.current_manager
            if previous is not None and not sip.isdeleted(previous):
                try:
                    previous.changed.disconnect(self.refresh)
                except (TypeError,RuntimeError):
                    pass
            self.current_manager=manager
            if manager is not None:
                manager.changed.connect(self.refresh)
        if self.view().isVisible():
            return
        windows=[] if manager is None else [
            window for window in manager.windows if not sip.isdeleted(window)]
        blocked=self.blockSignals(True)
        try:
            if windows!=self.windows:
                self.clear()
                self.windows=windows
                self.addItem(app_icon("desktop"),tr("Desktop"))
                for window in windows:
                    self.addItem(app_icon(window_app(window)),window_label(window,True))
            desktop=tr("Desktop")
            self.setItemText(0,desktop)
            self.setItemData(0,desktop,Qt.ItemDataRole.ToolTipRole)
            for index,window in enumerate(windows,1):
                title=window_label(window,True)
                if self.itemText(index)!=title:
                    self.setItemText(index,title)
                if self.itemData(index,Qt.ItemDataRole.ToolTipRole)!=title:
                    self.setItemData(index,title,Qt.ItemDataRole.ToolTipRole)
            active=manager.active if manager is not None else None
            index=next((i for i,window in enumerate(windows,1) if window is active and not window.isHidden()),0)
            self.setCurrentIndex(index)
            self.setToolTip(self.itemText(index))
            self.setEnabled(True)
        finally:
            self.blockSignals(blocked)
    def select_window(self,index):
        manager=self.current_manager
        if manager is not None and not sip.isdeleted(manager):
            if index==0:
                self.showing_desktop=True
                try:
                    active=manager.active
                    windows=list(manager.windows)
                    for window in sorted(windows,key=lambda w:w is active):
                        if (not sip.isdeleted(window) and window in manager.windows
                                and not window.isHidden()):
                            manager.minimize(window)
                finally:
                    self.showing_desktop=False
            elif self.windows is not None and 1<=index<=len(self.windows):
                window=self.windows[index-1]
                if not sip.isdeleted(window) and window in manager.windows:
                    manager.activate(window)
        self.refresh()
    def showPopup(self):
        self.refresh()
        if self.count():
            width=max(self.width(),max(self.fontMetrics().horizontalAdvance(self.itemText(i))
                                       for i in range(self.count()))+64)
            screen=self.screen()
            if screen is not None:
                width=min(width,max(1,screen.availableGeometry().width()-16))
            self.view().setMinimumWidth(width)
            super().showPopup()
    def hidePopup(self):
        super().hidePopup()
        QTimer.singleShot(0,self.refresh)
    def wheelEvent(self,event):
        event.ignore()
