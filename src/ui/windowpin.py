from PyQt6 import sip
from PyQt6.QtCore import QEvent,QObject
from PyQt6.QtWidgets import QAbstractButton,QMenu,QWidget
from i18n import I18nModel
class WindowPinI18n(I18nModel):
    translations={
        "Always on top":("Toujours au-dessus", "Immer im Vordergrund",
                          "Sempre in primo piano", "Siempre visible"),
        "Pack":("Enrouler", "Einrollen", "Arrotola", "Enrollar"),
        "Unpack":("Dérouler", "Ausrollen", "Srotola", "Desenrollar"),
    }
def windowpin_moves(frames):
    anchor=None
    moves=[]
    for frame in frames:
        if frame.property("coubicalsAlwaysOnTop"):
            if anchor is None:
                anchor=frame
        elif anchor is not None:
            moves.append(frame)
    return anchor,moves
class WindowPinFilter(QObject):
    def __init__(self,application,host):
        super().__init__(host)
        from windows import WindowsFrame,WindowsTitleBar
        self.frame_type=WindowsFrame
        self.title_type=WindowsTitleBar
        self.application=application
        self.host=host
        self.restacking=False
        self.menu=None
        application.installEventFilter(self)
    def managed(self,frame):
        return (isinstance(frame,self.frame_type) and not sip.isdeleted(frame)
                and frame.parentWidget() is not None
                and frame.window() is self.host)
    def title_frame(self,widget):
        while isinstance(widget,QWidget):
            if isinstance(widget,QAbstractButton):
                return None
            if isinstance(widget,self.title_type):
                return widget.frame if self.managed(widget.frame) else None
            widget=widget.parentWidget()
        return None
    def restack(self,frame):
        if self.restacking or not self.managed(frame):
            return
        self.restacking=True
        try:
            siblings=[child for child in frame.parentWidget().children()
                        if self.managed(child) and not child.isHidden()]
            anchor,moves=windowpin_moves(siblings)
            if anchor is not None:
                for normal in moves:
                    normal.stackUnder(anchor)
        finally:
            self.restacking=False
    def set_pinned(self,frame,enabled):
        if not self.managed(frame):
            return
        frame.setProperty("coubicalsAlwaysOnTop",bool(enabled))
        self.restack(frame)
    def toggle_pack(self,frame):
        if not self.managed(frame):
            return
        setter=getattr(frame, "set_shaded",None)
        if callable(setter):
            setter(not bool(getattr(frame, "shaded",False)))
    def show_menu(self,frame,point):
        if self.menu is not None and not sip.isdeleted(self.menu):
            self.menu.close()
        menu=QMenu(frame)
        self.menu=menu
        action=menu.addAction(WindowPinI18n()("Always on top"))
        action.setCheckable(True)
        action.setChecked(bool(frame.property("coubicalsAlwaysOnTop")))
        action.toggled.connect(lambda enabled:self.set_pinned(frame,enabled))
        label= "Unpack" if getattr(frame, "shaded",False) else "Pack"
        pack=menu.addAction(WindowPinI18n()(label))
        pack.setEnabled(callable(getattr(frame, "set_shaded",None)))
        pack.triggered.connect(lambda checked=False:self.toggle_pack(frame))
        menu.aboutToHide.connect(menu.deleteLater)
        menu.popup(point)
    def eventFilter(self,watched,event):
        kind=event.type()
        if kind == QEvent.Type.ContextMenu:
            frame=self.title_frame(watched)
            if frame is not None:
                self.show_menu(frame,event.globalPos())
                event.accept()
                return True
        elif kind in (QEvent.Type.Show,QEvent.Type.ZOrderChange):
            if self.managed(watched):
                self.restack(watched)
        return False
    def stop(self):
        self.application.removeEventFilter(self)
        if self.menu is not None and not sip.isdeleted(self.menu):
            self.menu.close()
