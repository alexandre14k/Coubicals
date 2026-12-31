from PyQt6.QtCore import Qt,pyqtSignal
from PyQt6.QtGui import QImage,QPixmap
from PyQt6.QtWidgets import (
    QAbstractItemView,QHBoxLayout,QLabel,QListWidget,QListWidgetItem,QScrollArea,
    QSplitter,QVBoxLayout,QWidget,
)
from i18n import i18n_app
from iconstyle import pdf_icon
i18n_text=i18n_app('office/pdfviewer')
class PdfPageArea(QScrollArea):
    zoomRequested=pyqtSignal(int)
    pageRequested=pyqtSignal(int)
    def __init__(self):
        super().__init__()
        self._page_wheel=0
    def wheelEvent(self,event):
        if event.modifiers() & Qt.KeyboardModifier.ControlModifier:
            self._page_wheel=0
            delta=event.angleDelta().y() or event.pixelDelta().y()
            if delta:
                self.zoomRequested.emit(1 if delta > 0 else -1)
            event.accept()
            return
        if event.modifiers() & Qt.KeyboardModifier.ShiftModifier:
            self._page_wheel=0
            super().wheelEvent(event)
            return
        delta=event.angleDelta().y()
        if delta:
            self._page_wheel += delta
            steps=abs(self._page_wheel) // 120
            if steps:
                direction=1 if self._page_wheel > 0 else -1
                self._page_wheel -= direction * steps * 120
                self.pageRequested.emit(-direction * steps)
            event.accept()
        elif event.pixelDelta().y():
            self._page_wheel += event.pixelDelta().y()
            if abs(self._page_wheel) >= 120:
                direction=1 if self._page_wheel > 0 else -1
                self._page_wheel=0
                self.pageRequested.emit(-direction)
            event.accept()
        else:
            super().wheelEvent(event)
class PdfTab(QWidget):
    changed=pyqtSignal()
    error=pyqtSignal(str)
    def __init__(self,model):
        super().__init__()
        self.model=model
        self.zoom=1.0
        self.page_index=0
        self.setAcceptDrops(True)
        layout=QHBoxLayout(self)
        layout.setContentsMargins(2,2,2,2)
        splitter=QSplitter(Qt.Orientation.Horizontal)
        splitter.setChildrenCollapsible(False)
        side=QWidget()
        side_layout=QVBoxLayout(side)
        side_layout.setContentsMargins(0,0,0,0)
        side_layout.addWidget(QLabel(i18n_text("Pages")))
        self.pages=QListWidget()
        self.pages.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        self.pages.setMinimumWidth(95)
        side_layout.addWidget(self.pages)
        self.area=PdfPageArea()
        self.area.setWidgetResizable(False)
        self.area.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.image=QLabel()
        self.image.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.area.setWidget(self.image)
        splitter.addWidget(side)
        splitter.addWidget(self.area)
        splitter.setStretchFactor(1,1)
        splitter.setSizes([135,650])
        layout.addWidget(splitter)
        self.pages.currentRowChanged.connect(self.select_page)
        self.pages.itemSelectionChanged.connect(self.changed.emit)
        self.area.zoomRequested.connect(self.zoom_step)
        self.area.pageRequested.connect(self.cycle_page)
        self.reload_pages()
    def reload_pages(self,index=None):
        self.page_index=max(0,min(self.model.count - 1,
                                    self.page_index if index is None else index))
        blocked=self.pages.blockSignals(True)
        try:
            self.pages.clear()
            for page in range(self.model.count):
                self.pages.addItem(QListWidgetItem(pdf_icon(), f"{i18n_text('Page')} {page + 1}"))
            self.pages.setCurrentRow(self.page_index)
        finally:
            self.pages.blockSignals(blocked)
        self.render()
    def selected_pages(self):
        rows=[self.pages.row(item) for item in self.pages.selectedItems()]
        return sorted(set(rows)) or [self.page_index]
    def select_page(self,index):
        if 0 <= index < self.model.count:
            self.page_index=index
            self.render()
    def step_page(self,delta):
        self.pages.setCurrentRow(max(0,min(self.model.count - 1,self.page_index + delta)))
    def cycle_page(self,delta):
        if self.model.count:
            self.pages.setCurrentRow((self.page_index + delta) % self.model.count)
            self.area.verticalScrollBar().setValue(0)
            self.area.horizontalScrollBar().setValue(0)
    def set_zoom(self,scale):
        self.zoom=max(0.20,min(4.0,float(scale)))
        self.render()
    def zoom_step(self,delta):
        self.set_zoom(self.zoom * (1.25 ** delta))
    def fit_width(self):
        width,_=self.model.page_size(self.page_index)
        self.set_zoom(max(1,self.area.viewport().width() - 8) / max(1,width))
    def render(self):
        try:
            pixmap=self.model.render(self.page_index,self.zoom)
            image=QImage(pixmap.samples,pixmap.width,pixmap.height,
                           pixmap.stride,QImage.Format.Format_RGB888).copy()
            if image.isNull():
                raise ValueError("Cannot render PDF page")
            self.image.setPixmap(QPixmap.fromImage(image))
            self.image.resize(image.size())
        except Exception as error:
            self.image.clear()
            self.image.setText(i18n_text("Cannot render PDF page"))
            self.image.adjustSize()
            self.error.emit(str(error))
        self.changed.emit()
