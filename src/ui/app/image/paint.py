from dialogprint import CoubicalsPrintPreviewDialog
from dialogs import dialogs_color,dialogs_exec,dialogs_information,dialogs_question,dialogs_text,dialogs_warning
import json
import math
import os
import tempfile
import zipfile
from dataclasses import dataclass
from pathlib import Path
from PyQt6.QtCore import QByteArray,QBuffer,QIODevice,QPoint,QRect,QRectF,QSize,Qt
from PyQt6.QtGui import (
    QColor,QImage,QImageReader,QImageWriter,QKeySequence,QPainter,QPen,
)
from PyQt6.QtPrintSupport import QPrinter
from PyQt6.QtWidgets import (
    QApplication,QButtonGroup,QCheckBox,QColorDialog,QComboBox,
    QDialog,QDialogButtonBox,QFormLayout,QGridLayout,
    QGroupBox,QHBoxLayout,QInputDialog,QLabel,QListWidget,
    QListWidgetItem,QMessageBox,QPushButton,QScrollArea,QSpinBox,
    QSplitter,QVBoxLayout,QWidget,
)
from ui.dialogpaths import dialogs_qt_pick
from files import files_register
from i18n import i18n_app
from windows import WindowsFrame,windows_manager
i18n_text=i18n_app('image/paint')
PAINT_MAX_SIDE=4096
PAINT_MAX_PIXELS=32 * 1024 * 1024
PAINT_MAX_LAYERS=32
PAINT_HISTORY_BYTES=128 * 1024 * 1024
PAINT_FORMAT=QImage.Format.Format_RGBA8888
PAINT_PROJECT= ".cpaint"
PAINT_FILTERS=(
    "Coubicals paint (*.cpaint);;PNG (*.png);;JPEG (*.jpg *.jpeg);;"
    "Bitmap (*.bmp);;WebP (*.webp)"
)
PAINT_IMAGE_FILTERS=(
    "PNG (*.png);;JPEG (*.jpg *.jpeg);;Bitmap (*.bmp);;WebP (*.webp)"
)
PAINT_COLORS=(
    "#000000", "#ffffff", "#808080", "#c0c0c0", "#800000", "#ff0000",
    "#806000", "#ff8000", "#808000", "#ffff00", "#008000", "#00cc00",
    "#008080", "#00c0ff", "#000080", "#0040ff", "#800080", "#ff40c0",
    "#805030", "#d0a070", "#f0d0a0", "#ffe4e1", "#606060", "#e0e0e0",
)
def paint_size_valid(size,layers=1):
    return (
        1 <= size.width() <= PAINT_MAX_SIDE
        and 1 <= size.height() <= PAINT_MAX_SIDE
        and 1 <= layers <= PAINT_MAX_LAYERS
        and size.width() * size.height() * layers <= PAINT_MAX_PIXELS
    )
def paint_image(size,color=Qt.GlobalColor.transparent):
    image=QImage(size,PAINT_FORMAT)
    if image.isNull():
        raise MemoryError("Cannot allocate the canvas")
    image.fill(color)
    return image
@dataclass
class PaintLayer:
    name:str
    image:QImage
    visible:bool=True
    x:int=0
    y:int=0
    def snapshot(self):
        return PaintLayer(self.name,QImage(self.image),self.visible,self.x,self.y)
def paint_composite(size,layers,background=Qt.GlobalColor.transparent):
    result=paint_image(size,background)
    painter=QPainter(result)
    try:
        for layer in layers:
            if layer.visible:
                painter.drawImage(layer.x,layer.y,layer.image)
    finally:
        painter.end()
    return result
def paint_content_bounds(image):
    image=image.convertToFormat(PAINT_FORMAT)
    width,height=image.width(),image.height()
    pointer=image.constBits()
    pointer.setsize(image.sizeInBytes())
    pixels=memoryview(pointer).cast("B")
    stride=image.bytesPerLine()
    left,top,right,bottom=width,height,-1,-1
    for y in range(height):
        row=bytes(pixels[y * stride + 3:y * stride + width * 4:4])
        first=row.lstrip(b"\0")
        if first:
            left=min(left,width - len(first))
            right=max(right,len(row.rstrip(b"\0")) - 1)
            top=min(top,y)
            bottom=y
    if right < 0:
        return image.rect()
    return QRect(left,top,right - left + 1,bottom - top + 1)
def paint_flood(image,point,color):
    if not image.rect().contains(point):
        return False
    rgba=bytes(color.getRgb())
    width,height=image.width(),image.height()
    stride=image.bytesPerLine()
    pointer=image.bits()
    pointer.setsize(image.sizeInBytes())
    pixels=memoryview(pointer).cast("B")
    def offset(x,y):
        return y * stride + x * 4
    start=offset(point.x(),point.y())
    target=bytes(pixels[start:start + 4])
    if target == rgba:
        return False
    def matches(x,y):
        i=offset(x,y)
        return pixels[i:i + 4] == target
    stack=[(point.x(),point.y())]
    while stack:
        x,y=stack.pop()
        if not matches(x,y):
            continue
        left=right=x
        while left > 0 and matches(left - 1,y):
            left -= 1
        while right + 1 < width and matches(right + 1,y):
            right += 1
        first=offset(left,y)
        count=right - left + 1
        pixels[first:first + count * 4]=rgba * count
        for row in (y - 1,y + 1):
            if not 0 <= row < height:
                continue
            column=left
            while column <= right:
                if matches(column,row):
                    stack.append((column,row))
                    while column <= right and matches(column,row):
                        column += 1
                else:
                    column += 1
    return True
def paint_read_image(path):
    reader=QImageReader(str(path))
    reader.setAutoTransform(True)
    if not paint_size_valid(reader.size()):
        raise ValueError("Unsupported image or canvas size exceeds the limit")
    image=reader.read()
    if image.isNull() or not paint_size_valid(image.size()):
        raise ValueError(reader.errorString() or "Cannot load image")
    return image.convertToFormat(PAINT_FORMAT)
def paint_png(image):
    data=QByteArray()
    buffer=QBuffer(data)
    if not buffer.open(QIODevice.OpenModeFlag.WriteOnly):
        raise OSError("Cannot allocate image buffer")
    try:
        if not image.save(buffer, "PNG"):
            raise OSError("Cannot encode layer")
    finally:
        buffer.close()
    return bytes(data)
def paint_write_project(path,size,layers):
    manifest={
        "version":1,
        "width":size.width(),
        "height":size.height(),
        "layers":[
            {"name":layer.name, "visible":layer.visible, "x":layer.x, "y":layer.y}
            for layer in layers
        ],
    }
    with zipfile.ZipFile(path, "w",zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("manifest.json",json.dumps(manifest,ensure_ascii=False))
        for index,layer in enumerate(layers):
            archive.writestr(f"layers/{index}.png", paint_png(layer.image))
def paint_read_project(path):
    with zipfile.ZipFile(path) as archive:
        info=archive.getinfo("manifest.json")
        if info.file_size > 64 * 1024:
            raise ValueError("Invalid paint project manifest")
        metadata=json.loads(archive.read(info).decode("utf-8"))
        if not isinstance(metadata,dict) or metadata.get("version") != 1:
            raise ValueError("Unsupported paint project version")
        width,height=metadata["width"],metadata["height"]
        items=metadata["layers"]
        if (type(width) is not int or type(height) is not int
                or not isinstance(items,list)):
            raise ValueError("Invalid paint project dimensions")
        if not 1 <= width <= PAINT_MAX_SIDE or not 1 <= height <= PAINT_MAX_SIDE:
            raise ValueError("Invalid paint project dimensions")
        size=QSize(width,height)
        if not paint_size_valid(size,len(items)):
            raise ValueError("Paint project exceeds canvas or layer limits")
        layers=[]
        for index,item in enumerate(items):
            if not isinstance(item,dict):
                raise ValueError("Invalid layer metadata")
            name=item.get("name")
            visible=item.get("visible",True)
            if not isinstance(name,str) or type(visible) is not bool:
                raise ValueError("Invalid layer metadata")
            x,y=item.get("x",0),item.get("y",0)
            if any(type(n) is not int or abs(n) > 32768 for n in (x,y)):
                raise ValueError("Invalid layer position")
            info = archive.getinfo(f"layers/{index}.png")
            if info.file_size > size.width() * size.height() * 5 + 1024 * 1024:
                raise ValueError("Layer data exceeds the limit")
            raw=QByteArray(archive.read(info))
            buffer=QBuffer(raw)
            buffer.open(QIODevice.OpenModeFlag.ReadOnly)
            reader=QImageReader(buffer, b"png")
            if reader.size() != size:
                raise ValueError("Layer dimensions do not match the canvas")
            image=reader.read()
            if image.isNull() or image.size() != size:
                raise ValueError("Cannot decode paint layer")
            layers.append(PaintLayer(name[:128],image.convertToFormat(PAINT_FORMAT),
                                     visible,x,y))
        return size,layers
def paint_replace(path,writer):
    path=Path(path)
    fd,temporary=tempfile.mkstemp(prefix=".paint-",suffix=path.suffix,
                                     dir=path.parent)
    os.close(fd)
    try:
        writer(Path(temporary))
        if path.exists():
            os.chmod(temporary,path.stat().st_mode & 0o777)
        os.replace(temporary,path)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)
class PaintSizeDialog(QDialog):
    def __init__(self,parent,size,resize=False):
        super().__init__(parent)
        self.setWindowTitle(i18n_text("Canvas" if resize else "New canvas"))
        layout=QFormLayout(self)
        self.width_input=QSpinBox()
        self.height_input=QSpinBox()
        for widget,value in ((self.width_input,size.width()),
                              (self.height_input,size.height())):
            widget.setRange(1,PAINT_MAX_SIDE)
            widget.setValue(value)
            widget.setSuffix(" px")
        layout.addRow(i18n_text("Width"),self.width_input)
        layout.addRow(i18n_text("Height"),self.height_input)
        self.scale=QCheckBox(i18n_text("Scale existing artwork"))
        self.transparent=QCheckBox(i18n_text("Transparent background"))
        layout.addRow(self.scale if resize else self.transparent)
        buttons=QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addRow(buttons)
    def canvas_size(self):
        return QSize(self.width_input.value(),self.height_input.value())
class PaintCanvas(QWidget):
    def __init__(self,owner):
        super().__init__()
        self.owner=owner
        self.zoom=1.0
        self.hover=None
        self.start=None
        self.last=None
        self.end=None
        self.color=QColor()
        self.button=Qt.MouseButton.NoButton
        self.setMouseTracking(True)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setCursor(Qt.CursorShape.CrossCursor)
        self.refresh_size()
    def refresh_size(self):
        size=self.owner.canvas_size
        self.setFixedSize(max(1,math.ceil(size.width() * self.zoom)),
                          max(1,math.ceil(size.height() * self.zoom)))
        self.update()
    def image_point(self,event,bounded=True):
        position=event.position()
        size=self.owner.canvas_size
        if not bounded:
            return QPoint(round(position.x() / self.zoom),round(position.y() / self.zoom))
        return QPoint(
            min(size.width() - 1,max(0,int(position.x() / self.zoom))),
            min(size.height() - 1,max(0,int(position.y() / self.zoom))),
        )
    def draw_brush_outline(self,painter):
        point=self.hover
        owner=self.owner
        if point is None or owner.tool not in ("pencil", "brush", "eraser"):
            return
        if not QRect(QPoint(0,0),owner.canvas_size).contains(point):
            return
        r=g=b=255.0
        for layer in owner.layers:
            local=point - QPoint(layer.x,layer.y)
            if layer.visible and layer.image.rect().contains(local):
                color=layer.image.pixelColor(local)
                alpha=color.alphaF()
                r=r * (1 - alpha) + color.red() * alpha
                g=g * (1 - alpha) + color.green() * alpha
                b=b * (1 - alpha) + color.blue() * alpha
        contrast= "#111111" if 0.299 * r + 0.587 * g + 0.114 * b > 140 else "#ffffff"
        pen=QPen(QColor(contrast),1)
        pen.setCosmetic(True)
        painter.setPen(pen)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing,True)
        size=1 if owner.tool == "pencil" else owner.brush_size.value()
        center_x,center_y=point.x() + 0.5,point.y() + 0.5
        rect=QRectF(center_x - size / 2,center_y - size / 2,size,size)
        if owner.tool == "pencil" or owner.brush_shape.currentData() == "square":
            painter.drawRect(rect)
        else:
            painter.drawEllipse(rect)
    def paintEvent(self,event):
        painter=QPainter(self)
        try:
            painter.fillRect(self.rect(),Qt.GlobalColor.white)
            painter.scale(self.zoom,self.zoom)
            painter.setClipRect(QRect(QPoint(0,0),self.owner.canvas_size))
            for index,layer in enumerate(self.owner.layers):
                if layer.visible:
                    offset=QPoint(layer.x,layer.y)
                    if (index == self.owner.active and self.owner.tool == "move"
                            and self.start is not None):
                        offset += self.end - self.start
                    painter.drawImage(offset,layer.image)
            if self.start is not None and self.owner.tool in ("line", "rectangle", "ellipse"):
                self.owner.paint_shape(painter,self.start,self.end,self.color)
            selection=self.owner.selection
            if self.start is not None and self.owner.tool == "select":
                selection=QRect(self.start,self.end).normalized()
            if selection is not None and not selection.isEmpty():
                pen=QPen(QColor("#ffffff"))
                pen.setCosmetic(True)
                painter.setPen(pen)
                painter.drawRect(selection)
                pen.setColor(QColor("#202020"))
                pen.setStyle(Qt.PenStyle.DashLine)
                painter.setPen(pen)
                painter.drawRect(selection)
            self.draw_brush_outline(painter)
        finally:
            painter.end()
    def enterEvent(self,event):
        self.hover=self.image_point(event)
        self.update()
        super().enterEvent(event)
    def leaveEvent(self,event):
        self.hover=None
        self.update()
        super().leaveEvent(event)
    def mousePressEvent(self,event):
        if event.button() not in (Qt.MouseButton.LeftButton,Qt.MouseButton.RightButton):
            return
        self.setFocus()
        owner=self.owner
        point=self.image_point(event)
        self.hover=point
        self.color=QColor(owner.foreground if event.button() == Qt.MouseButton.LeftButton
                            else owner.background)
        if owner.tool == "picker":
            owner.pick_color(point,event.button())
            return
        if owner.tool == "fill":
            owner.fill(point,self.color)
            return
        if owner.tool != "select" and not owner.ensure_layer():
            return
        self.button=event.button()
        self.start=self.last=self.end=point
        if owner.tool in ("pencil", "brush", "eraser"):
            owner.checkpoint()
            owner.paint_stroke(point,point,self.color)
        elif owner.tool == "select":
            owner.selection=None
        self.update()
    def mouseMoveEvent(self,event):
        point=self.image_point(event)
        self.hover=point
        self.owner.update_status(point)
        if self.start is None or not event.buttons() & self.button:
            self.update()
            return
        self.end=self.image_point(event,bounded=self.owner.tool != "move")
        if self.owner.tool in ("pencil", "brush", "eraser"):
            self.owner.paint_stroke(self.last,point,self.color)
            self.last=point
        self.update()
    def mouseReleaseEvent(self,event):
        if self.start is None or event.button() != self.button:
            return
        owner=self.owner
        self.end=self.image_point(event,bounded=owner.tool != "move")
        if owner.tool == "move":
            delta=self.end - self.start
            owner.translate_layer(delta.x(),delta.y())
        elif owner.tool in ("line", "rectangle", "ellipse"):
            owner.checkpoint()
            painter=QPainter(owner.layers[owner.active].image)
            try:
                layer=owner.layers[owner.active]
                painter.translate(-layer.x,-layer.y)
                owner.paint_shape(painter,self.start,self.end,self.color)
            finally:
                painter.end()
        elif owner.tool == "select":
            owner.selection=QRect(self.start,self.end).normalized()
        elif owner.tool in ("pencil", "brush", "eraser") and self.last != self.end:
            owner.paint_stroke(self.last,self.end,self.color)
        self.start=self.last=self.end=None
        self.button=Qt.MouseButton.NoButton
        self.update()
    def wheelEvent(self,event):
        if event.modifiers() & Qt.KeyboardModifier.ControlModifier:
            delta=event.angleDelta().y()
            if delta:
                self.owner.zoom_step(1 if delta > 0 else -1)
            event.accept()
        else:
            event.ignore()
class PaintWindow(WindowsFrame):
    icon_name= "open"
    def __init__(self):
        super().__init__(i18n_text("Image editor"))
        self.file_path=None
        self.canvas_size=QSize(800,600)
        self.layers=[PaintLayer(i18n_text("Background"),
                                  paint_image(self.canvas_size,Qt.GlobalColor.white))]
        self.active=0
        self.foreground=QColor("#000000")
        self.background=QColor("#ffffff")
        self.tool= "brush"
        self.selection=None
        self.undo_stack=[]
        self.redo_stack=[]
        self.sequence=self.revision=self.saved_revision=0
        self.canvas=PaintCanvas(self)
        self.area=QScrollArea()
        self.area.setWidget(self.canvas)
        self.area.setWidgetResizable(False)
        self.area.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.area.setStyleSheet("QScrollArea { background: palette(mid); }")
        sidebar_scroll=QScrollArea()
        sidebar_scroll.setWidgetResizable(True)
        sidebar_scroll.setWidget(self.build_sidebar())
        sidebar_scroll.setMinimumWidth(330)
        self.splitter=QSplitter(Qt.Orientation.Horizontal)
        self.splitter.setChildrenCollapsible(False)
        self.splitter.setHandleWidth(5)
        self.splitter.addWidget(sidebar_scroll)
        self.splitter.addWidget(self.area)
        self.splitter.setStretchFactor(0,0)
        self.splitter.setStretchFactor(1,1)
        self.splitter.setSizes([330,570])
        self.set_work(self.splitter)
        self.resize(900,650)
        self.build_actions()
        self.refresh_layers()
        self.update_status()
        self.update_title()
    def tool_button(self,group,text,key):
        button=QPushButton(i18n_text(text))
        button.setCheckable(True)
        group.addButton(button)
        button.clicked.connect(lambda checked=False:self.change_tool(key))
        if key == self.tool:
            button.setChecked(True)
        return button
    def build_sidebar(self):
        sidebar=QWidget()
        layout=QVBoxLayout(sidebar)
        layout.setContentsMargins(5,5,5,5)
        layout.setSpacing(6)
        tools=QGroupBox(i18n_text("Tools"))
        grid=QGridLayout(tools)
        self.tool_group=QButtonGroup(self)
        self.tool_group.setExclusive(True)
        self.tool_buttons={}
        for index,(text,key) in enumerate((
            ("Pencil", "pencil"),("Brush", "brush"),("Eraser", "eraser"),
            ("Fill", "fill"),("Line", "line"),("Rectangle", "rectangle"),
            ("Ellipse", "ellipse"),("Picker", "picker"),("Select", "select"),
            ("Move layer", "move"),
        )):
            button=self.tool_button(self.tool_group,text,key)
            self.tool_buttons[key]=button
            grid.addWidget(button,index // 2,index % 2)
        layout.addWidget(tools)
        brushes=QGroupBox(i18n_text("Brush"))
        form=QFormLayout(brushes)
        self.brush_size=QSpinBox()
        self.brush_size.setRange(1,128)
        self.brush_size.setValue(5)
        self.brush_size.setSuffix(" px")
        self.brush_size.valueChanged.connect(lambda value:self.canvas.update())
        self.brush_shape=QComboBox()
        self.brush_shape.addItem(i18n_text("Round"), "round")
        self.brush_shape.addItem(i18n_text("Square"), "square")
        self.brush_shape.currentIndexChanged.connect(lambda index:self.canvas.update())
        self.fill_shape=QCheckBox(i18n_text("Filled shapes"))
        form.addRow(i18n_text("Size"),self.brush_size)
        form.addRow(i18n_text("Shape"),self.brush_shape)
        form.addRow(self.fill_shape)
        layout.addWidget(brushes)
        colors=QGroupBox(i18n_text("Colors"))
        palette=QGridLayout(colors)
        palette.setHorizontalSpacing(3)
        palette.setVerticalSpacing(3)
        self.primary_button=QPushButton(i18n_text("Foreground"))
        self.secondary_button=QPushButton(i18n_text("Background"))
        self.primary_button.clicked.connect(lambda:self.color_dialog(True))
        self.secondary_button.clicked.connect(lambda:self.color_dialog(False))
        palette.addWidget(self.primary_button,0,0,1,6)
        palette.addWidget(self.secondary_button,1,0,1,6)
        swap=QPushButton(i18n_text("Swap"))
        swap.clicked.connect(self.swap_colors)
        palette.addWidget(swap,2,0,1,6)
        for index,color in enumerate(PAINT_COLORS):
            button=QPushButton()
            button.setMinimumSize(18,19)
            button.setStyleSheet(f"background: {color}; border: 1px solid palette(shadow);")
            button.setToolTip(color)
            button.clicked.connect(lambda checked=False,value=color:self.set_color(QColor(value)))
            button.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
            button.customContextMenuRequested.connect(
                lambda point,value=color:self.set_color(QColor(value),False)
            )
            palette.addWidget(button,3 + index // 6,index % 6)
        layout.addWidget(colors)
        self.refresh_colors()
        layers=QGroupBox(i18n_text("Layers"))
        box=QVBoxLayout(layers)
        self.layer_list=QListWidget()
        self.layer_list.setMinimumHeight(105)
        self.layer_list.currentRowChanged.connect(self.layer_selected)
        self.layer_list.itemChanged.connect(self.layer_visibility)
        self.layer_list.itemDoubleClicked.connect(lambda item:self.rename_layer())
        box.addWidget(self.layer_list,1)
        row=QGridLayout()
        for index,(text,callback) in enumerate((
            ("Add",self.add_layer),("Remove",self.remove_layer),
            ("Up",lambda:self.move_layer(1)),("Down",lambda:self.move_layer(-1)),
            ("Rename",self.rename_layer),("Duplicate",self.duplicate_layer),
        )):
            button=QPushButton(i18n_text(text))
            button.clicked.connect(lambda checked=False,run=callback:run())
            row.addWidget(button,index // 2,index % 2)
        box.addLayout(row)
        layout.addWidget(layers,1)
        return sidebar
    def build_actions(self):
        for menu,name,callback in (
            ("File", "New",self.new_file),("File", "Open",self.open_file),
            ("File", "Save",self.save),("File", "Save as",self.save_as),
            ("File", "Export image",self.export_image),
            ("File", "Print preview",self.print_image),("File", "Print",self.print_image),
            ("File", "Close",self.close_window),("File", "Exit",self.close_window),
            ("Edit", "Undo",self.undo),("Edit", "Redo",self.redo),
            ("Edit", "Copy",self.copy),("Edit", "Cut",self.cut),
            ("Edit", "Paste",self.paste),("Edit", "Select all",self.select_all),
            ("Edit", "Canvas",self.resize_canvas),
            ("Edit", "Move layer",lambda:self.change_tool("move")),
            ("View", "Zoom ++",lambda:self.zoom_step(1)),
            ("View", "Zoom --",lambda:self.zoom_step(-1)),
            ("View", "Zoom reset",lambda:self.set_zoom(1.0)),
            ("View", "Fit canvas",self.fit_canvas),
        ):
            action=self.add_action(menu,name,callback)
            if name == "Canvas":
                action.setShortcut(QKeySequence("Ctrl+Shift+C"))
        alignment=self.menus["Edit"].addMenu(i18n_text("Align layer"))
        for label,direction in (("Left", "left"),("Horizontal center", "hcenter"),
                                 ("Right", "right"),("Top", "top"),
                                 ("Vertical center", "vcenter"),("Bottom", "bottom")):
            alignment.addAction(i18n_text(label),lambda checked=False,d=direction:self.align_layer(d))
    def change_tool(self,key):
        self.tool=key
        self.tool_buttons[key].setChecked(True)
        self.canvas.setCursor(Qt.CursorShape.SizeAllCursor if key == "move" else Qt.CursorShape.CrossCursor)
        self.canvas.update()
    def set_color(self,color,primary=True):
        if primary:
            self.foreground=QColor(color)
        else:
            self.background=QColor(color)
        self.refresh_colors()
    def color_dialog(self,primary):
        color=dialogs_color(self.foreground if primary else self.background,
                                      self,i18n_text("Choose color"))
        if color.isValid():
            self.set_color(color,primary)
    def swap_colors(self):
        self.foreground,self.background=self.background,self.foreground
        self.refresh_colors()
    def refresh_colors(self):
        for button,color in ((self.primary_button,self.foreground),
                              (self.secondary_button,self.background)):
            text= "#000000" if color.lightness() > 140 else "#ffffff"
            button.setStyleSheet(
                f"background: {color.name()}; color: {text}; padding: 3px;"
            )
    def pick_color(self,point,button):
        image=paint_composite(self.canvas_size,self.layers,Qt.GlobalColor.white)
        self.set_color(image.pixelColor(point),button == Qt.MouseButton.LeftButton)
    def refresh_layers(self):
        blocked=self.layer_list.blockSignals(True)
        self.layer_list.clear()
        for layer in reversed(self.layers):
            item=QListWidgetItem(layer.name)
            item.setFlags(item.flags() | Qt.ItemFlag.ItemIsUserCheckable)
            item.setCheckState(Qt.CheckState.Checked if layer.visible
                               else Qt.CheckState.Unchecked)
            self.layer_list.addItem(item)
        self.layer_list.setCurrentRow(len(self.layers) - 1 - self.active)
        self.layer_list.blockSignals(blocked)
        self.canvas.update()
    def layer_selected(self,row):
        if 0 <= row < len(self.layers):
            self.active=len(self.layers) - 1 - row
            self.update_status()
    def layer_visibility(self,item):
        index=len(self.layers) - 1 - self.layer_list.row(item)
        if 0 <= index < len(self.layers):
            visible=item.checkState() == Qt.CheckState.Checked
            if self.layers[index].visible != visible:
                self.checkpoint()
                self.layers[index].visible=visible
                self.canvas.update()
    def ensure_layer(self):
        if self.layers[self.active].visible:
            return True
        self.error(i18n_text("The selected layer is hidden"))
        return False
    def can_add_layer(self):
        if paint_size_valid(self.canvas_size,len(self.layers) + 1):
            return True
        self.error(i18n_text("Canvas or layer limit reached"))
        return False
    def add_layer(self):
        if not self.can_add_layer():
            return
        image=paint_image(self.canvas_size)
        self.checkpoint()
        self.active += 1
        self.layers.insert(self.active,PaintLayer(
            f"{i18n_text('Layer')} {self.sequence}", image))
        self.refresh_layers()
    def duplicate_layer(self):
        if not self.can_add_layer():
            return
        layer=self.layers[self.active].snapshot()
        layer.name += " " + i18n_text("Copy")
        self.checkpoint()
        self.active += 1
        self.layers.insert(self.active,layer)
        self.refresh_layers()
    def remove_layer(self):
        if len(self.layers) <= 1:
            self.error(i18n_text("At least one layer is required"))
            return
        self.checkpoint()
        self.layers.pop(self.active)
        self.active=min(self.active,len(self.layers) - 1)
        self.refresh_layers()
    def move_layer(self,direction):
        target=self.active + direction
        if not 0 <= target < len(self.layers):
            return
        self.checkpoint()
        self.layers[self.active],self.layers[target]=self.layers[target],self.layers[self.active]
        self.active=target
        self.refresh_layers()
    def translate_layer(self,dx,dy):
        layer=self.layers[self.active]
        x=max(-32768,min(32768,layer.x + dx))
        y=max(-32768,min(32768,layer.y + dy))
        if (x,y) != (layer.x,layer.y):
            self.checkpoint()
            layer.x,layer.y=x,y
            self.canvas.update()
    def align_layer(self,direction):
        layer=self.layers[self.active]
        bounds=paint_content_bounds(layer.image)
        x,y=layer.x,layer.y
        width,height=self.canvas_size.width(),self.canvas_size.height()
        if direction == "left":
            x=-bounds.x()
        elif direction == "hcenter":
            x=(width - bounds.width()) // 2 - bounds.x()
        elif direction == "right":
            x=width - bounds.width() - bounds.x()
        elif direction == "top":
            y=-bounds.y()
        elif direction == "vcenter":
            y=(height - bounds.height()) // 2 - bounds.y()
        elif direction == "bottom":
            y=height - bounds.height() - bounds.y()
        self.translate_layer(x - layer.x,y - layer.y)
    def rename_layer(self):
        layer=self.layers[self.active]
        name,accepted=dialogs_text(self,i18n_text("Rename"),
                                             i18n_text("Layer name"),text=layer.name)
        if accepted and name.strip() and name.strip() != layer.name:
            self.checkpoint()
            layer.name=name.strip()[:128]
            self.refresh_layers()
    def snapshot(self):
        return (QSize(self.canvas_size),[layer.snapshot() for layer in self.layers],
                self.active,self.revision)
    def trim_history(self,stack):
        total=0
        keep=0
        for size,layers,active,revision in reversed(stack):
            total += size.width() * size.height() * 4 * len(layers)
            if keep >= 12 or (total > PAINT_HISTORY_BYTES and keep):
                break
            keep += 1
        if len(stack) > keep:
            del stack[:len(stack) - keep]
    def checkpoint(self):
        self.undo_stack.append(self.snapshot())
        self.trim_history(self.undo_stack)
        self.redo_stack.clear()
        self.sequence += 1
        self.revision=self.sequence
        self.update_title()
    def restore(self,snapshot):
        self.canvas_size,self.layers,self.active,self.revision=snapshot
        self.selection=None
        self.canvas.start=self.canvas.last=self.canvas.end=None
        self.canvas.refresh_size()
        self.refresh_layers()
        self.update_title()
        self.update_status()
    def undo(self):
        if self.undo_stack:
            self.redo_stack.append(self.snapshot())
            self.trim_history(self.redo_stack)
            self.restore(self.undo_stack.pop())
    def redo(self):
        if self.redo_stack:
            self.undo_stack.append(self.snapshot())
            self.trim_history(self.undo_stack)
            self.restore(self.redo_stack.pop())
    def paint_pen(self,color,width=None):
        pen=QPen(color,width or self.brush_size.value())
        if self.brush_shape.currentData() == "square":
            pen.setCapStyle(Qt.PenCapStyle.SquareCap)
            pen.setJoinStyle(Qt.PenJoinStyle.MiterJoin)
        else:
            pen.setCapStyle(Qt.PenCapStyle.RoundCap)
            pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
        return pen
    def paint_stroke(self,first,last,color):
        layer=self.layers[self.active]
        painter=QPainter(layer.image)
        try:
            painter.translate(-layer.x,-layer.y)
            painter.setRenderHint(QPainter.RenderHint.Antialiasing,self.tool != "pencil")
            pen=self.paint_pen(color,1 if self.tool == "pencil" else None)
            if self.tool == "eraser":
                painter.setCompositionMode(QPainter.CompositionMode.CompositionMode_Clear)
            painter.setPen(pen)
            if first == last:
                painter.drawPoint(first)
            else:
                painter.drawLine(first,last)
        finally:
            painter.end()
    def paint_shape(self,painter,first,last,color):
        painter.save()
        painter.setRenderHint(QPainter.RenderHint.Antialiasing,True)
        painter.setPen(self.paint_pen(color))
        if self.fill_shape.isChecked():
            painter.setBrush(color)
        else:
            painter.setBrush(Qt.BrushStyle.NoBrush)
        rect=QRect(first,last).normalized()
        if self.tool == "line":
            painter.drawLine(first,last)
        elif self.tool == "rectangle":
            painter.drawRect(rect)
        elif self.tool == "ellipse":
            painter.drawEllipse(rect)
        painter.restore()
    def fill(self,point,color):
        if not self.ensure_layer():
            return
        layer=self.layers[self.active]
        image=layer.image
        point -= QPoint(layer.x,layer.y)
        if not image.rect().contains(point) or image.pixelColor(point) == color:
            return
        self.checkpoint()
        QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
        try:
            paint_flood(image,point,color)
        finally:
            QApplication.restoreOverrideCursor()
        self.canvas.update()
    def selection_rect(self):
        whole=QRect(QPoint(0,0),self.canvas_size)
        return whole if self.selection is None else self.selection.intersected(whole)
    def select_all(self):
        self.change_tool("select")
        self.selection=QRect(QPoint(0,0),self.canvas_size)
        self.canvas.update()
    def copy(self):
        rect=self.selection_rect()
        if not rect.isEmpty():
            layer=self.layers[self.active]
            image=paint_image(rect.size())
            painter=QPainter(image)
            try:
                painter.drawImage(QPoint(layer.x,layer.y) - rect.topLeft(),layer.image)
            finally:
                painter.end()
            QApplication.clipboard().setImage(image)
    def cut(self):
        if not self.ensure_layer():
            return
        rect=self.selection_rect()
        if rect.isEmpty():
            return
        self.copy()
        self.checkpoint()
        layer=self.layers[self.active]
        painter=QPainter(layer.image)
        try:
            painter.translate(-layer.x,-layer.y)
            painter.setCompositionMode(QPainter.CompositionMode.CompositionMode_Clear)
            painter.fillRect(rect,Qt.GlobalColor.white)
        finally:
            painter.end()
        self.canvas.update()
    def paste(self):
        image=QApplication.clipboard().image()
        if image.isNull() or not self.can_add_layer():
            return
        position=self.selection.topLeft() if self.selection is not None else QPoint(0,0)
        layer=paint_image(self.canvas_size)
        painter=QPainter(layer)
        try:
            painter.drawImage(position,image)
        finally:
            painter.end()
        self.checkpoint()
        self.active += 1
        self.layers.insert(self.active,PaintLayer(i18n_text("Pasted layer"),layer))
        self.selection=None
        self.refresh_layers()
    def resize_canvas(self):
        dialog=PaintSizeDialog(self,self.canvas_size,resize=True)
        if dialogs_exec(dialog) != QDialog.DialogCode.Accepted:
            return
        size=dialog.canvas_size()
        if size == self.canvas_size:
            return
        if not paint_size_valid(size,len(self.layers)):
            self.error(i18n_text("Canvas or layer limit reached"))
            return
        layers=[]
        for layer in self.layers:
            if dialog.scale.isChecked():
                image=layer.image.scaled(
                    size,Qt.AspectRatioMode.IgnoreAspectRatio,
                    Qt.TransformationMode.SmoothTransformation,
                ).convertToFormat(PAINT_FORMAT)
            else:
                image=paint_image(size)
                painter=QPainter(image)
                try:
                    painter.drawImage(0,0,layer.image)
                finally:
                    painter.end()
            if image.isNull():
                self.error(i18n_text("Cannot allocate the canvas"))
                return
            x,y=layer.x,layer.y
            if dialog.scale.isChecked():
                x=max(-32768,min(32768,round(x * size.width() / self.canvas_size.width())))
                y=max(-32768,min(32768,round(y * size.height() / self.canvas_size.height())))
            layers.append(PaintLayer(layer.name,image,layer.visible,x,y))
        self.checkpoint()
        self.canvas_size,self.layers=size,layers
        self.selection=None
        self.canvas.refresh_size()
        self.refresh_layers()
        self.update_status()
    def reset_document(self,size,layers,path=None):
        self.file_path=Path(path) if path else None
        self.canvas_size,self.layers=size,layers
        self.active=len(layers) - 1
        self.selection=None
        self.undo_stack.clear()
        self.redo_stack.clear()
        self.sequence += 1
        self.revision=self.saved_revision=self.sequence
        self.canvas.zoom=1.0
        self.canvas.refresh_size()
        self.refresh_layers()
        self.update_status()
        self.update_title()
    def new_file(self):
        if not self.can_close():
            return
        dialog=PaintSizeDialog(self,QSize(800,600))
        if dialogs_exec(dialog) != QDialog.DialogCode.Accepted:
            return
        size=dialog.canvas_size()
        color=(Qt.GlobalColor.transparent if dialog.transparent.isChecked()
                 else Qt.GlobalColor.white)
        self.reset_document(size,[PaintLayer(i18n_text("Background"),
                                               paint_image(size,color))])
    def open_file(self):
        if not self.can_close():
            return
        path,_=dialogs_qt_pick(
            self,i18n_text("Open"),
            folder=self.file_path.parent if self.file_path else None,
            filters="Paint and images (*.cpaint *.png *.jpg *.jpeg *.bmp *.webp *.gif *.tif *.tiff);;All files (*)"
        )
        if path:
            self.load(path)
    def load(self,path):
        path=Path(path)
        try:
            if path.suffix.lower() == PAINT_PROJECT:
                size,layers=paint_read_project(path)
            else:
                image=paint_read_image(path)
                size,layers=image.size(),[PaintLayer(path.stem,image)]
        except (OSError,ValueError,KeyError,TypeError,RuntimeError,
                MemoryError,zipfile.BadZipFile) as error:
            self.error(str(error))
            return False
        self.reset_document(size,layers,path)
        return True
    def layered(self):
        return (len(self.layers) != 1 or not self.layers[0].visible
                or bool(self.layers[0].x or self.layers[0].y))
    def write(self,path):
        path=Path(path)
        try:
            if path.suffix.lower() == PAINT_PROJECT:
                paint_replace(path,lambda temp:paint_write_project(
                    temp,self.canvas_size,self.layers))
            else:
                suffix=path.suffix.lower()
                formats={".png": b"png", ".jpg": b"jpeg", ".jpeg": b"jpeg",
                           ".bmp": b"bmp", ".webp": b"webp"}
                if suffix not in formats:
                    raise ValueError("Choose PNG, JPEG, BMP, WebP or .cpaint")
                background=(Qt.GlobalColor.white if suffix in (".jpg", ".jpeg", ".bmp")
                              else Qt.GlobalColor.transparent)
                image=paint_composite(self.canvas_size,self.layers,background)
                def writer(temp):
                    output=QImageWriter(str(temp),formats[suffix])
                    if not output.write(image):
                        raise OSError(output.errorString())
                paint_replace(path,writer)
        except (OSError,ValueError,MemoryError,RuntimeError) as error:
            self.error(str(error))
            return False
        self.status_bar.showMessage(f"{i18n_text('Saved')}: {path.name}", 4000)
        return True
    def save_to(self,path):
        path=Path(path)
        if self.layered() and path.suffix.lower() != PAINT_PROJECT:
            self.error(i18n_text("Use .cpaint to save layers, or Export image to flatten them"))
            return False
        if not self.write(path):
            return False
        self.file_path=path
        self.saved_revision=self.revision
        self.update_title()
        return True
    def save(self):
        if (self.file_path is None
                or self.file_path.suffix.lower() not in (PAINT_PROJECT, ".png", ".jpg",
                                                         ".jpeg", ".bmp", ".webp")
                or (self.layered() and self.file_path.suffix.lower() != PAINT_PROJECT)):
            return self.save_as()
        return self.save_to(self.file_path)
    def choose_save_path(self,export=False):
        filters=PAINT_IMAGE_FILTERS if export else (
            "Coubicals paint (*.cpaint)" if self.layered() else PAINT_FILTERS
        )
        suggested=str(self.file_path.with_suffix(".png" if export else PAINT_PROJECT)
                        if self.file_path else Path("untitled.png" if export else "untitled.cpaint"))
        path,choice=dialogs_qt_pick(
            self,i18n_text("Export image" if export else "Save as"), "save",
            folder=self.file_path.parent if self.file_path else None,
            filters=filters,name=Path(suggested).name)
        if not path:
            return None
        result=Path(path)
        if not result.suffix:
            extension=choice.split("*.")[-1].split(")")[0].split()[0]
            result=result.with_suffix("." + extension)
        return result
    def save_as(self):
        path=self.choose_save_path()
        return self.save_to(path) if path else False
    def export_image(self):
        path=self.choose_save_path(export=True)
        if path:
            if path.suffix.lower() not in (".png", ".jpg", ".jpeg", ".bmp", ".webp"):
                self.error(i18n_text("Choose PNG, JPEG, BMP or WebP"))
            else:
                self.write(path)
    def can_close(self):
        if self.revision == self.saved_revision:
            return True
        buttons=QMessageBox.StandardButton
        result=dialogs_question(
            self,i18n_text("Image editor"),i18n_text("Save changes?"),
            buttons.Save | buttons.Discard | buttons.Cancel,buttons.Cancel)
        if result == buttons.Save:
            return self.save()
        return result == buttons.Discard
    def set_zoom(self,zoom):
        self.canvas.zoom=min(8.0,max(0.1,zoom))
        self.canvas.refresh_size()
        self.update_status()
    def zoom_step(self,direction):
        self.set_zoom(self.canvas.zoom * 1.25 ** direction)
    def fit_canvas(self):
        room=self.area.viewport().size()
        self.set_zoom(min(room.width() / self.canvas_size.width(),
                          room.height() / self.canvas_size.height(),1.0))
    def update_status(self,point=None):
        size=self.canvas_size
        text = f"{size.width()} × {size.height()} px   |   {self.canvas.zoom * 100:.0f}%"
        if point is not None:
            text += f"   |   X: {point.x()}  Y: {point.y()}"
        self.status_bar.showMessage(text)
    def update_title(self):
        name=self.file_path.name if self.file_path else i18n_text("Untitled")
        marker= "* " if self.revision != self.saved_revision else ""
        self.set_title(f"{marker}{name} — {i18n_text('Image editor')}")
    def print_image(self):
        image=paint_composite(self.canvas_size,self.layers,Qt.GlobalColor.white)
        printer=QPrinter(QPrinter.PrinterMode.HighResolution)
        preview=CoubicalsPrintPreviewDialog(printer,self)
        preview.setWindowTitle(i18n_text("Print preview"))
        preview.paintRequested.connect(lambda device:self.render_print(device,image))
        dialogs_exec(preview)
    def render_print(self,printer,image):
        page=printer.pageLayout().paintRectPixels(printer.resolution())
        size=image.size().scaled(page.size(),Qt.AspectRatioMode.KeepAspectRatio)
        x=(page.width() - size.width()) // 2
        y=(page.height() - size.height()) // 2
        if printer.fullPage():
            x += page.x()
            y += page.y()
        painter=QPainter(printer)
        if painter.isActive():
            try:
                painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
                painter.drawImage(QRect(QPoint(x,y),size),image)
            finally:
                painter.end()
    def error(self,message):
        dialogs_warning(self,i18n_text("Image editor"),str(message))
    def show_about(self):
        dialogs_information(self,i18n_text("Image editor"),
                                i18n_text("Layered bitmap drawing and image editing"))
def paint_launch(path=None):
    window=windows_manager().open(PaintWindow())
    if path:
        window.load(path)
    return window
files_register("paint",paint_launch)
