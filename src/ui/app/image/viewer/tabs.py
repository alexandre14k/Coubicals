from PyQt6.QtCore import Qt,pyqtSignal
from PyQt6.QtGui import QImage,QImageReader,QImageWriter
from PyQt6.QtWidgets import QScrollArea,QSplitter,QVBoxLayout
from document import document_read,document_replace
from texteditor_tabs import DocumentTab
from viewer_crop import ViewerCanvas
def viewer_writable(path):
    formats=QImageWriter.supportedImageFormats()
    names={bytes(item).decode().lower() for item in formats}
    return path.suffix.lower().lstrip(".") in names
def viewer_read(path):
    document_read(path,100 * 2**20)
    reader=QImageReader(str(path))
    reader.setAutoTransform(True)
    image=reader.read()
    if image.isNull():
        raise ValueError(f"{path.name}: {reader.errorString()}")
    return image
def viewer_write(image,path):
    if not image.save(str(path)):
        raise OSError(f"cannot save image: {path.name}")
def viewer_clamp(zoom):
    return min(max(zoom,0.05),16.0)
class ViewerArea(QScrollArea):
    stepped=pyqtSignal(int)
    def __init__(self):
        super().__init__()
        self.canvas=ViewerCanvas()
        self.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.setWidget(self.canvas)
    def wheelEvent(self,event):
        control=Qt.KeyboardModifier.ControlModifier
        if not event.modifiers() & control:
            super().wheelEvent(event)
            return
        delta=event.angleDelta().y()
        if delta:
            self.stepped.emit(1 if delta > 0 else -1)
        event.accept()
class ViewerTab(DocumentTab):
    def __init__(self,sidebar):
        super().__init__()
        self.image=QImage()
        self.zoom=1.0
        self.pending_fit=False
        self.area=ViewerArea()
        splitter=QSplitter(Qt.Orientation.Horizontal)
        splitter.addWidget(sidebar)
        splitter.addWidget(self.area)
        splitter.setStretchFactor(1,1)
        splitter.setSizes([150,490])
        layout=QVBoxLayout(self)
        layout.setContentsMargins(0,0,0,0)
        layout.addWidget(splitter)
    def fit_zoom(self):
        room=self.area.viewport().size()
        size=self.image.size()
        if size.isEmpty():
            return 1.0
        ratio=min(
            room.width() / size.width(),
            room.height() / size.height(),
        )
        return viewer_clamp(min(ratio,1.0))
    def set_zoom(self,zoom):
        self.pending_fit=False
        self.zoom=viewer_clamp(zoom)
        self.area.canvas.apply_zoom(self.zoom)
    def show_image(self,image):
        self.image=image
        self.zoom=self.fit_zoom()
        self.pending_fit=not image.isNull()
        self.area.canvas.show_image(self.image,self.zoom)
    def replace_image(self,image):
        self.pending_fit=False
        self.image=image
        self.area.canvas.show_image(self.image,self.zoom)
    def load(self,path):
        self.show_image(viewer_read(path))
    def store(self,path):
        if path == self.path and not self.modified:
            return
        if self.image.isNull():
            raise ValueError("no image")
        if not viewer_writable(path):
            raise ValueError(f"unsupported format: {path.name}")
        document_replace(path,lambda temp:viewer_write(self.image,temp))
