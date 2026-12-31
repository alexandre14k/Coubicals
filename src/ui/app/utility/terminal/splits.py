from PyQt6.QtCore import Qt,QTimer
from PyQt6.QtWidgets import QSplitter,QVBoxLayout,QWidget
class TerminalTab(QWidget):
    def __init__(self,create_view,folder,parent=None):
        super().__init__(parent)
        self.create_view=create_view
        self.sessions=[]
        self.active=None
        self.closing=False
        self.pane_layout=QVBoxLayout(self)
        self.pane_layout.setContentsMargins(0,0,0,0)
        self.pane_layout.setSpacing(0)
        self.root=self.new_view(folder)
        self.pane_layout.addWidget(self.root)
        self.active=self.root
    def new_view(self,folder):
        view=self.create_view(folder)
        self.sessions.append(view)
        view.focused.connect(lambda:self.activate(view))
        QTimer.singleShot(0,view.start)
        return view
    def activate(self,view):
        if not self.closing and view in self.sessions:
            self.active=view
    def current(self):
        return self.active
    def focus_current(self):
        if self.active is not None and not self.closing:
            self.active.setFocus()
    def replace_node(self,old,new):
        parent=old.parentWidget()
        if isinstance(parent,QSplitter):
            index=parent.indexOf(old)
            sizes=parent.sizes()
            parent.replaceWidget(index,new)
            parent.setSizes(sizes)
        else:
            self.pane_layout.removeWidget(old)
            self.pane_layout.addWidget(new)
            self.root=new
        new.show()
    def split(self,orientation):
        if self.closing or self.active is None:
            return None
        old=self.active
        new=self.new_view(old.folder)
        size=old.size()
        splitter=QSplitter(orientation)
        splitter.setChildrenCollapsible(False)
        splitter.setHandleWidth(5)
        splitter.setStyleSheet(
            "QSplitter::handle { background: palette(mid); }"
            "QSplitter::handle:hover { background: palette(highlight); }"
        )
        self.replace_node(old,splitter)
        splitter.addWidget(old)
        splitter.addWidget(new)
        splitter.setStretchFactor(0,1)
        splitter.setStretchFactor(1,1)
        old.show()
        new.show()
        length=size.width() if orientation == Qt.Orientation.Horizontal else size.height()
        available=max(2,length - splitter.handleWidth())
        splitter.setSizes([available // 2,available - available // 2])
        self.activate(new)
        self.focus_current()
        return new
    def first_view(self,node):
        while isinstance(node,QSplitter):
            node=node.widget(0)
        return node
    def close_current(self):
        if self.closing or self.active is None or len(self.sessions) <= 1:
            return False
        view=self.active
        splitter=view.parentWidget()
        sibling=splitter.widget(1 - splitter.indexOf(view))
        next_view=self.first_view(sibling)
        view.close_session()
        self.sessions.remove(view)
        view.hide()
        sibling.setParent(None)
        self.replace_node(splitter,sibling)
        splitter.hide()
        splitter.deleteLater()
        self.activate(next_view)
        self.focus_current()
        return True
    def shutdown(self):
        if self.closing:
            return
        self.closing=True
        for view in self.sessions:
            view.close_session()
        self.active=None
