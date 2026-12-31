from dialogs import dialogs_color,dialogs_exec,dialogs_multiline,dialogs_question,dialogs_text,dialogs_warning
import base64
import copy
import importlib.util
import sys
import uuid
import xml.etree.ElementTree as ET
from pathlib import Path
from urllib.parse import urlsplit
from PyQt6 import sip
from PyQt6.QtCore import QByteArray,QBuffer,QEvent,QIODevice,QMimeData,QTimer,Qt,QUrl
from PyQt6.QtGui import (QColor,QDesktopServices,QFont,QIcon,QImage,QImageReader,
                         QKeySequence,QPainter,QPixmap)
from PyQt6.QtWidgets import (
    QApplication,QColorDialog,QComboBox,QFontComboBox,QHBoxLayout,QInputDialog,
    QLabel,QListWidget,QListWidgetItem,QMenu,QMessageBox,QPushButton,QSpinBox,
    QSplitter,QToolButton,QVBoxLayout,QWidget,
)
from ui.dialogpaths import dialogs_default_folder
from ui.tabs import CoubicalsTabs
from iconstyle import display_icon
from dialogs import DialogsFile
from files import files_register,files_is_display
from i18n import i18n_app,i18n_subscribe
from windows import WindowsFrame,windows_manager
i18n_text=i18n_app("office/display")
DISPLAY_CLIPBOARD_TYPE="application/x-coubicals-display-objects"
_display_clipboard=None
def display_helper(name):
    key="coubicals_display_"+name
    if key not in sys.modules:
        path=Path(__file__).parent/"display"/(name+".py")
        spec=importlib.util.spec_from_file_location(key,path)
        module=importlib.util.module_from_spec(spec)
        sys.modules[key]=module
        try:
            spec.loader.exec_module(module)
        except Exception:
            sys.modules.pop(key,None)
            raise
    return sys.modules[key]
LABELS={
    "square":"Square","rounded_square":"Rounded square","ellipse":"Ellipse",
    "triangle":"Triangle","star":"Star","rectangle":"Rectangle",
    "rounded_rectangle":"Rounded rectangle","disk":"Disk","line":"Line",
    "start_arrow":"Start arrow","end_arrow":"End arrow","double_arrow":"Double arrow",
    "text":"Text area","image":"Image",
}
GLYPHS={
    "square":"□","rounded_square":"▢","ellipse":"⬭","triangle":"△","star":"☆",
    "rectangle":"▭","rounded_rectangle":"▭","disk":"○","line":"─",
    "start_arrow":"←","end_arrow":"→","double_arrow":"↔",
}
class DisplayWindow(WindowsFrame):
    icon_name="desktop"
    _coubicals_i18n_route="office/display"
    def __init__(self):
        super().__init__(i18n_text("Display"))
        self.document=display_helper("document")
        self.canvas_module=display_helper("canvas")
        self.numbering=display_helper("numbering")
        self.alignment=display_helper("alignment")
        self.exporter=display_helper("export")
        self.file_path=None
        self.last_folder=dialogs_default_folder()
        self.present_index=-1
        self.overlay=None
        self.loading=False
        self.translated=[]
        self._closing_approved={}
        self.last_shape=None
        self.last_connector=None
        self.last_drawing_tool=None
        self.repeat_shape_action=None
        self.repeat_connector_action=None
        self.repeat_tool_action=None
        self.tabs=CoubicalsTabs(new_label="New tab")
        self.tabs.newRequested.connect(self.new_file)
        self.tabs.tabCloseRequested.connect(self.close_tab)
        self.tabs.currentChanged.connect(self.document_changed)
        self.setAcceptDrops(True)
        self.set_work(self.tabs)
        self.build_toolbar()
        self.build_actions()
        self.new_file()
        self.resize(940,680)
        i18n_subscribe(self.retranslate)
    def tab(self):
        return self.tabs.currentWidget()
    def pages(self):
        return [self.tabs.widget(i) for i in range(self.tabs.count())]
    def has_page(self,page):
        return page is not None and not sip.isdeleted(page) and self.tabs.indexOf(page)>=0
    @property
    def model(self):
        return self.tab().model
    @property
    def index(self):
        return self.tab().index
    @index.setter
    def index(self,value):
        self.tab().index=value
    @property
    def defaults(self):
        return self.tab().defaults
    @property
    def preview(self):
        return self.tab().preview
    @property
    def slides(self):
        return self.tab().slides
    @property
    def dimensions(self):
        return self.tab().dimensions
    def new_page(self,model=None):
        page=QWidget()
        page.model=model if model is not None else self.numbering.NumberedDocument()
        page.index=0
        page.defaults=dict(stroke="#303030",fill="#dbeafe",width=2.,font="Sans Serif",
                           size=24,text_color="#202020",bold=False,italic=False,
                           underline=False,align="center")
        layout=QVBoxLayout(page)
        layout.setContentsMargins(0,0,0,0)
        layout.addWidget(self.editor_widget(page))
        self.populate_slides(page,0)
        self.tabs.addTab(page,display_icon(),self.page_name(page))
        self.tabs.setCurrentWidget(page)
        self.update_tab_title(page)
        self.document_changed()
        return page
    def page_name(self,page):
        return page.model.path.name if page.model.path else i18n_text("Untitled")
    def update_tab_title(self,page):
        if not self.has_page(page):
            return
        index=self.tabs.indexOf(page)
        self.tabs.setTabText(index,("* " if page.model.dirty else "")+self.page_name(page))
        self.tabs.setTabToolTip(index,str(page.model.path) if page.model.path else self.page_name(page))
    def document_changed(self,*args):
        page=self.tab()
        if page is None:
            self.file_path=None
            self.set_title(i18n_text("Display"))
            self.status_bar.clearMessage()
            return
        if self.overlay is not None:
            self.end_slideshow()
        self.refresh_objects()
        self.select_object(page.preview.selection)
    def focus_page(self,page):
        if not self.has_page(page):
            return False
        self.tabs.setCurrentWidget(page)
        return True
    def page_changed(self,page):
        if not self.has_page(page):
            return
        self.update_tab_title(page)
        if page is self.tab():
            self.refresh_objects()
    def label(self,widget,key):
        widget.setToolTip(i18n_text(key))
        widget.setAccessibleName(i18n_text(key))
        self.translated.append((widget,key))
        return widget
    def glyph_icon(self,glyph):
        pixmap=QPixmap(22,22)
        pixmap.fill(Qt.GlobalColor.transparent)
        painter=QPainter(pixmap)
        try:
            painter.setPen(self.palette().windowText().color())
            font=QFont("Sans Serif")
            font.setPixelSize(17)
            painter.setFont(font)
            painter.drawText(pixmap.rect(),Qt.AlignmentFlag.AlignCenter,glyph)
        finally:
            painter.end()
        return QIcon(pixmap)
    def icon_button(self,widget,glyph):
        widget.setIcon(self.glyph_icon(glyph))
        widget.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonIconOnly)
        widget._display_glyph=glyph
        return widget
    def button(self,text,key,callback,parent=None):
        b=QToolButton(parent)
        if parent is None:
            self.icon_button(b,text)
        else:
            b.setText(text)
        b.setAutoRaise(True)
        self.label(b,key)
        b.clicked.connect(lambda checked=False:callback())
        return b
    def editor_widget(self,page):
        splitter=QSplitter(Qt.Orientation.Horizontal)
        sidebar=QWidget()
        left=QVBoxLayout(sidebar)
        left.setContentsMargins(3,3,3,3)
        row=QHBoxLayout()
        row.setSpacing(2)
        for symbol,key,callback in (
            ("+","Add slide",lambda:self.insert_slide(False)),
            ("++","Duplicate slide",lambda:self.insert_slide(True)),
            ("−","Delete slide",self.delete_slide),
            ("↑","Move up",lambda:self.move_slide(-1)),
            ("↓","Move down",lambda:self.move_slide(1)),
        ):
            row.addWidget(self.button(symbol,key,callback,sidebar))
        left.addLayout(row)
        page.slides=QListWidget()
        page.slides.setMinimumWidth(84)
        page.slides.currentRowChanged.connect(lambda index:self.select_slide(index) if self.tab() is page else None)
        page.slides.itemDoubleClicked.connect(lambda item:self.rename_slide(item) if self.tab() is page else None)
        left.addWidget(page.slides,1)
        sidebar.setMinimumWidth(120)
        splitter.addWidget(sidebar)
        middle=QWidget()
        layout=QVBoxLayout(middle)
        layout.setContentsMargins(0,0,0,0)
        page.preview=self.alignment.SlideCanvas()
        page.preview.defaults=page.defaults.copy()
        page.preview.checkpoint.connect(page.model.checkpoint)
        page.preview.changed.connect(lambda:self.page_changed(page))
        page.preview.tool_used.connect(self.remember_drawing_tool)
        page.preview.selected.connect(lambda id:self.select_object(id) if self.tab() is page else None)
        page.preview.edit_text.connect(lambda id:self.edit_text(id) if self.tab() is page else None)
        layout.addWidget(page.preview,1)
        page.dimensions=self.alignment.CanvasSizeLabel()
        page.dimensions.size_selected.connect(lambda w,h:self.configure_canvas_size(page,(w,h)))
        layout.addWidget(page.dimensions,0,Qt.AlignmentFlag.AlignRight)
        splitter.addWidget(middle)
        splitter.setChildrenCollapsible(False)
        splitter.setStretchFactor(1,1)
        splitter.setSizes([140,800])
        return splitter
    def menu_button(self,key,symbol,kinds):
        b=QToolButton()
        self.icon_button(b,symbol)
        b.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        self.label(b,key)
        menu=QMenu(b)
        self.repeat_shape_action=self.add_repeat_entry(menu,"Use last shape",False)
        for kind in kinds:
            action=menu.addAction(self.glyph_icon(GLYPHS.get(kind,"")),i18n_text(LABELS[kind]))
            action._display_glyph=GLYPHS.get(kind,"")
            action.triggered.connect(lambda checked=False,k=kind:self.choose_tool(k))
            self.translated.append((action,LABELS[kind]))
        b.setMenu(menu)
        self.tool_bar.addWidget(b)
    def connector_menu(self):
        button=QToolButton()
        self.icon_button(button,"↔")
        button.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        self.label(button,"Connectors")
        menu=QMenu(button)
        self.repeat_connector_action=self.add_repeat_entry(menu,"Use last connector",True)
        for group,prefix in self.document.CONNECTOR_GROUPS:
            section=menu.addMenu(i18n_text(group))
            self.translated.append((section.menuAction(),group))
            for end in self.document.CONNECTOR_ENDS:
                kind=prefix+end
                glyph=GLYPHS[end]
                action=section.addAction(self.glyph_icon(glyph),i18n_text(LABELS[end]))
                action._display_glyph=glyph
                action.triggered.connect(lambda checked=False,k=kind:self.choose_tool(k))
                self.translated.append((action,LABELS[end]))
        button.setMenu(menu)
        self.tool_bar.addWidget(button)
    def add_repeat_entry(self,menu,label,connector):
        action=menu.addAction(i18n_text(label))
        action.setVisible(False)
        action.triggered.connect(lambda checked=False:self.repeat_drawing_tool(
            "connector" if connector else "shape"))
        self.translated.append((action,label))
        return action
    def remember_drawing_tool(self,kind):
        if kind in self.document.SHAPES:
            self.last_shape=kind
            action=self.repeat_shape_action
            glyph=GLYPHS[kind]
        elif any(kind==prefix+end for _,prefix in self.document.CONNECTOR_GROUPS
                 for end in self.document.CONNECTOR_ENDS):
            self.last_connector=kind
            action=self.repeat_connector_action
            _,end=self.document.connector_parts(kind)
            glyph=GLYPHS[end]
        else:
            return
        self.last_drawing_tool=kind
        if action is not None:
            action._display_glyph=glyph
            action.setIcon(self.glyph_icon(glyph))
            action.setVisible(True)
        if self.repeat_tool_action is not None:
            self.repeat_tool_action.setEnabled(True)
    def repeat_drawing_tool(self,category=None):
        kind=(self.last_shape if category=="shape" else
              self.last_connector if category=="connector" else self.last_drawing_tool)
        if kind and self.tab() is not None and self.overlay is None:
            self.choose_tool(kind)
    def object_label(self,obj):
        if obj.connector:
            group,end=self.document.connector_parts(obj.kind)
            return i18n_text(group)+" — "+i18n_text(LABELS[end])
        return i18n_text(LABELS.get(obj.kind,obj.kind))
    def build_toolbar(self):
        bar=self.tool_bar
        bar.addWidget(self.button("↖","Select",lambda:self.choose_tool("select")))
        self.menu_button("Shapes","□",self.document.SHAPES)
        self.connector_menu()
        bar.addWidget(self.button("T","Text area",lambda:self.choose_tool("text")))
        bar.addWidget(self.button("▧","Add image",self.open_image))
        bar.addWidget(self.button("↗","Hyperlink",self.set_hyperlink))
        bar.addWidget(self.button("×","Delete object",self.delete_object))
        bar.addSeparator()
        self.line_width=QSpinBox()
        self.line_width.setRange(0,40)
        self.line_width.setSuffix(" px")
        self.label(self.line_width,"Line width")
        self.line_width.valueChanged.connect(lambda value:self.style_change("width",float(value)))
        bar.addWidget(self.line_width)
        self.color_buttons={}
        for symbol,key,field in (("◧","Border color","stroke"),("■","Fill color","fill"),
                                  ("A","Text color","text_color")):
            b=self.button(symbol,key,lambda f=field:self.pick_color(f))
            self.color_buttons[field]=b
            bar.addWidget(b)
        bar.addWidget(self.button("⊘","No fill",lambda:self.style_change("fill","none")))
        bar.addSeparator()
        self.font_box=QFontComboBox()
        self.font_box.setMaximumWidth(145)
        self.label(self.font_box,"Font family")
        self.font_box.currentFontChanged.connect(lambda f:self.style_change("font",f.family()))
        bar.addWidget(self.font_box)
        self.fontsize=QSpinBox()
        self.fontsize.setRange(6,200)
        self.label(self.fontsize,"Font size")
        self.fontsize.valueChanged.connect(lambda v:self.style_change("size",v))
        bar.addWidget(self.fontsize)
        self.style_buttons={}
        for symbol,key,field in (("B","Bold","bold"),("I","Italic","italic"),("U","Underline","underline")):
            b=QToolButton()
            self.icon_button(b,symbol)
            b.setCheckable(True)
            self.label(b,key)
            b.toggled.connect(lambda checked,f=field:self.style_change(f,checked))
            self.style_buttons[field]=b
            bar.addWidget(b)
        self.align=QComboBox()
        self.label(self.align,"Alignment")
        for key in ("left","center","right"):
            self.align.addItem(i18n_text("Align "+key),key)
        self.align.setCurrentIndex(1)
        self.align.currentIndexChanged.connect(lambda _:self.style_change("align",self.align.currentData()))
        bar.addWidget(self.align)
        bar.addSeparator()
        for symbol,key,callback in (
            ("↶","Undo",self.undo),("↷","Redo",self.redo),
            ("⟲","Rotate left",lambda:self.rotate(-1)),("⟳","Rotate right",lambda:self.rotate(1)),
        ):
            bar.addWidget(self.button(symbol,key,callback))
        bar.addWidget(self.button("#","Slide numbering and print margins",self.configure_numbering))
        self.objects=QComboBox()
        self.objects.setMinimumWidth(116)
        self.label(self.objects,"Slide objects")
        self.objects.currentIndexChanged.connect(lambda _:self.choose_object(self.objects.currentData()))
        bar.addWidget(self.objects)
    def build_actions(self):
        for menu,label,callback,key in (
            ("File","New",self.new_file,"Ctrl+N"),("File","Open",self.open_file,"Ctrl+O"),
            ("File","Save",self.save,"Ctrl+S"),("File","Save as",self.save_as,"Ctrl+Shift+S"),
            ("File","Export as PDF",self.export_pdf,None),("File","Export as PNG",self.export_png,None),
            ("File","Export all slides as PNG",self.export_all_png,None),
            ("File","Print preview",self.print_preview,None),("File","Print",self.print_file,"Ctrl+P"),
            ("File","Close tab",self.close_current,"Ctrl+W"),("File","Exit",self.close_window,None),("Edit","Undo",self.undo,"Ctrl+Z"),
            ("Edit","Redo",self.redo,"Ctrl+Y"),("Edit","Copy",self.copy_objects,"Ctrl+C"),
            ("Edit","Cut",self.cut_objects,"Ctrl+X"),("Edit","Paste",self.paste,"Ctrl+V"),
            ("Edit","Add image",self.open_image,None),("Edit","Duplicate object",self.duplicate_object,"Ctrl+D"),
            ("Edit","Delete object",self.delete_object,"Delete"),
            ("Edit","Add slide",lambda:self.insert_slide(False),None),
            ("Edit","Duplicate slide",lambda:self.insert_slide(True),None),
            ("Edit","Delete slide",self.delete_slide,None),
            ("View","Start slideshow",self.start_slideshow,"F5"),
            ("View","Next tab",lambda:self.tabs.step(1),"Ctrl+Tab"),
            ("View","Previous tab",lambda:self.tabs.step(-1),"Ctrl+Shift+Tab"),
        ):
            action=self.add_action(menu,label,callback)
            self.translated.append((action,label))
            if key:
                action.setShortcut(QKeySequence(key))
            if key in ("Ctrl+D","Ctrl+C","Ctrl+X","Ctrl+V"):
                action.setShortcutContext(Qt.ShortcutContext.WidgetWithChildrenShortcut)
        action=self.add_action("Edit","Repeat last drawing tool",self.repeat_drawing_tool)
        self.translated.append((action,"Repeat last drawing tool"))
        action.setShortcut(QKeySequence("Ctrl+R"))
        action.setShortcutContext(Qt.ShortcutContext.WidgetWithChildrenShortcut)
        action.setEnabled(bool(self.last_drawing_tool))
        self.repeat_tool_action=action
        self.build_insert_menu()
    def build_insert_menu(self):
        menu=QMenu(i18n_text("Insert"),self.menu_bar)
        view_label=i18n_text("View").replace("&","")
        before=next((action for action in self.menu_bar.actions()
                     if action.text().replace("&","")==view_label),None)
        if before is None:
            self.menu_bar.addMenu(menu)
        else:
            self.menu_bar.insertMenu(before,menu)
        self.translated.append((menu.menuAction(),"Insert"))
        action=menu.addAction(i18n_text("Text area"))
        action.triggered.connect(lambda checked=False:self.choose_tool("text"))
        self.translated.append((action,"Text area"))
        shape=menu.addMenu(i18n_text("Shape"))
        self.translated.append((shape.menuAction(),"Shape"))
        for kind in self.document.SHAPES:
            self.insert_tool_action(shape,kind,kind)
        connector=menu.addMenu(i18n_text("Connector"))
        self.translated.append((connector.menuAction(),"Connector"))
        for group,prefix in self.document.CONNECTOR_GROUPS:
            section=connector.addMenu(i18n_text(group))
            self.translated.append((section.menuAction(),group))
            for end in self.document.CONNECTOR_ENDS:
                self.insert_tool_action(section,prefix+end,end)
        action=menu.addAction(i18n_text("Page number"))
        action.triggered.connect(lambda checked=False:self.configure_numbering())
        self.translated.append((action,"Page number"))
    def insert_tool_action(self,menu,kind,label_kind):
        glyph=GLYPHS[label_kind]
        label=LABELS[label_kind]
        action=menu.addAction(self.glyph_icon(glyph),i18n_text(label))
        action._display_glyph=glyph
        action.triggered.connect(lambda checked=False,k=kind:self.choose_tool(k))
        self.translated.append((action,label))
    def changeEvent(self,event):
        super().changeEvent(event)
        if event.type()==QEvent.Type.PaletteChange:
            for widget,key in getattr(self,"translated",()):
                if sip.isdeleted(widget):
                    continue
                glyph=getattr(widget,"_display_glyph",None)
                if glyph is not None:
                    widget.setIcon(self.glyph_icon(glyph))
    def retranslate(self):
        if sip.isdeleted(self):
            return
        for widget,key in self.translated:
            if sip.isdeleted(widget):
                continue
            if isinstance(widget,QToolButton) or isinstance(widget,QComboBox) or isinstance(widget,QSpinBox):
                widget.setToolTip(i18n_text(key))
                widget.setAccessibleName(i18n_text(key))
            elif hasattr(widget,"setText"):
                widget.setText(i18n_text(key))
        blocked=self.align.blockSignals(True)
        try:
            for i,key in enumerate(("left","center","right")):
                self.align.setItemText(i,i18n_text("Align "+key))
        finally:
            self.align.blockSignals(blocked)
        if self.tabs.new_button is not None:
            self.tabs.new_button.setToolTip(i18n_text("New tab"))
            self.tabs.new_button.setAccessibleName(i18n_text("New tab"))
        for page in self.pages():
            self.refresh_slide_labels(page)
            self.update_tab_title(page)
        if self.tab() is not None:
            self.refresh_objects()
        if self.overlay is not None:
            self.show_present_slide()
    def refresh_slide_labels(self,page=None):
        page=self.tab() if page is None else page
        if page is None:
            return
        blocked=page.slides.blockSignals(True)
        try:
            for row,slide in enumerate(page.model.slides):
                item=page.slides.item(row)
                if item is not None:
                    item.setText(str(row+1))
                    item.setToolTip(slide.label or i18n_text("Untitled"))
        finally:
            page.slides.blockSignals(blocked)
    def slide(self):
        return self.model.slides[self.index]
    def choose_tool(self,kind):
        self.preview.choose("")
        self.preview.tool=kind
        self.preview.defaults=self.defaults.copy()
        self.preview.setFocus()
    def populate_slides(self,page,index):
        index=max(0,min(index,len(page.model.slides)-1))
        page.index=index
        blocked=page.slides.blockSignals(True)
        try:
            page.slides.clear()
            for row,slide in enumerate(page.model.slides):
                item=QListWidgetItem(str(row+1))
                item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
                item.setToolTip(slide.label or i18n_text("Untitled"))
                page.slides.addItem(item)
            page.slides.setCurrentRow(index)
        finally:
            page.slides.blockSignals(blocked)
        page.preview.set_slide(page.model.slides[index])
        page.preview.tool="select"
        self.update_number(page)
    def refresh_slides(self,index):
        page=self.tab()
        self.populate_slides(page,index)
        self.select_object("")
        self.refresh_objects()
    def select_slide(self,index):
        if not 0<=index<len(self.model.slides):
            return
        self.index=index
        self.preview.set_slide(self.slide())
        self.choose_tool("select")
        self.refresh_objects()
    def rename_slide(self,item):
        page=self.tab()
        index=page.slides.row(item)
        slide=page.model.slides[index]
        label,ok=dialogs_text(self,i18n_text("Slide label"),i18n_text("Slide label"),text=slide.label)
        if ok and self.has_page(page) and any(x is slide for x in page.model.slides) and label[:200]!=slide.label:
            page.model.checkpoint()
            slide.label=label[:200]
            self.refresh_slide_labels(page)
            self.page_changed(page)
    def refresh_objects(self):
        if self.tab() is None:
            return
        self.objects.blockSignals(True)
        try:
            self.objects.clear()
            self.objects.addItem(i18n_text("Select an object"),"")
            for n,obj in enumerate(self.slide().objects,1):
                self.objects.addItem(f"{n}. {self.object_label(obj)}",obj.id)
            self.objects.setCurrentIndex(max(0,self.objects.findData(self.preview.selection)))
        finally:
            self.objects.blockSignals(False)
        self.refresh_title()
        self.preview.update()
    def choose_object(self,id):
        if self.tab() is None:
            return
        self.preview.tool="select"
        self.preview.choose(id or "")
    def select_object(self,id):
        if not hasattr(self,"objects"):
            return
        self.objects.blockSignals(True)
        self.objects.setCurrentIndex(max(0,self.objects.findData(id)))
        self.objects.blockSignals(False)
        obj=self.preview.object()
        style={k:getattr(obj,k) if obj else v for k,v in self.defaults.items()}
        self.loading=True
        try:
            from PyQt6.QtGui import QFont
            self.line_width.setValue(round(style["width"]))
            self.font_box.setCurrentFont(QFont(style["font"]))
            self.fontsize.setValue(style["size"])
            self.align.setCurrentIndex(max(0,self.align.findData(style["align"])))
            for key,b in self.style_buttons.items():
                b.setChecked(style[key])
            for key,b in self.color_buttons.items():
                val=style[key]
                b.setStyleSheet("" if val=="none" else f"border-bottom: 3px solid {val};")
        finally:
            self.loading=False
    def style_change(self,key,value):
        if self.loading or value is None or self.tab() is None:
            return
        self.defaults[key]=value
        self.preview.defaults=self.defaults.copy()
        obj=self.preview.object()
        if obj and getattr(obj,key)!=value:
            self.model.checkpoint()
            setattr(obj,key,value)
        self.select_object(self.preview.selection)
        self.refresh_title()
        self.preview.update()
    def pick_color(self,key):
        page=self.tab()
        obj=self.preview.object()
        current=getattr(obj,key) if obj else self.defaults[key]
        color=dialogs_color(QColor(current if current!="none" else "#ffffff"),self,i18n_text("Colors"))
        if color.isValid() and self.focus_page(page):
            if page.preview.object() is obj:
                self.style_change(key,color.name())
    def edit_text(self,id):
        page=self.tab()
        slide=self.slide()
        obj=next((x for x in slide.objects if x.id==id),None)
        if not obj:
            return
        text,ok=dialogs_multiline(self,i18n_text("Text area"),i18n_text("Text"),obj.text)
        if (ok and self.has_page(page) and any(x is slide for x in page.model.slides)
                and any(x is obj for x in slide.objects) and text[:6000]!=obj.text):
            page.model.checkpoint()
            obj.text=text[:6000]
            self.page_changed(page)
    def set_hyperlink(self):
        page=self.tab()
        slide=self.slide()
        obj=self.preview.object()
        if not obj or obj.connector:
            self.error("Select an object")
            return
        text,ok=dialogs_text(self,i18n_text("Hyperlink"),i18n_text("Hyperlink"),text=obj.link)
        if (ok and self.has_page(page) and any(x is slide for x in page.model.slides)
                and any(x is obj for x in slide.objects)):
            text=text.strip()
            try:
                parts=urlsplit(text)
            except ValueError:
                self.error("Invalid hyperlink")
                return
            if text and (parts.scheme not in ("http","https","mailto") or
                         (parts.scheme!="mailto" and not parts.netloc)):
                self.error("Invalid hyperlink")
                return
            if len(text)>4096:
                self.error("Invalid hyperlink")
                return
            page.model.checkpoint()
            obj.link=text
            self.page_changed(page)
    def follow_link(self,link):
        try:
            scheme=urlsplit(link).scheme
        except ValueError:
            return
        if scheme not in ("http","https","mailto"):
            return
        self.end_slideshow()
        if scheme=="mailto":
            QDesktopServices.openUrl(QUrl(link))
        else:
            from menu import menu_launch
            menu_launch("internet/browser",link)
    def clipboard_ready(self):
        return (self.tab() is not None and self.overlay is None and
                not any(getattr(self.preview,name,None) is not None
                        for name in ("group_drag","resize_drag","marquee","drag")))
    def selection_snapshot(self):
        originals=self.preview.selected_objects()
        ids={obj.id for obj in originals}
        copies=[copy.deepcopy(obj) for obj in originals]
        for original,duplicate in zip(originals,copies):
            if original.connector:
                a,b=self.canvas_module.endpoints(self.slide(),original)
                duplicate.x,duplicate.y=a.x(),a.y()
                duplicate.w,duplicate.h=b.x()-a.x(),b.y()-a.y()
                if original.start not in ids:duplicate.start=""
                if original.end not in ids:duplicate.end=""
        return copies
    def copy_objects(self):
        global _display_clipboard
        if not self.clipboard_ready():
            return False
        objects=self.selection_snapshot()
        if not objects:
            return False
        token=uuid.uuid4().hex.encode("ascii")
        mime=QMimeData()
        mime.setData(DISPLAY_CLIPBOARD_TYPE,QByteArray(token))
        if len(objects)==1 and getattr(objects[0],"kind","")=="text":
            mime.setText(objects[0].text)
        _display_clipboard=(token,objects,self.preview.selection)
        QApplication.clipboard().setMimeData(mime)
        return True
    def cut_objects(self):
        if self.copy_objects():
            self.delete_object()
    def duplicate_object(self):
        if self.clipboard_ready():
            self.insert_object_copies(self.selection_snapshot(),self.preview.selection)
    def insert_object_copies(self,originals,primary):
        if not originals or not self.clipboard_ready():
            return
        preview=self.preview
        slide=self.slide()
        if len(slide.objects)+len(originals)>self.document.MAX_OBJECTS:
            self.error("Too many objects")
            return
        copies=[copy.deepcopy(obj) for obj in originals]
        ids={obj.id:self.document.new_id() for obj in originals}
        origins=[]
        for original,duplicate in zip(originals,copies):
            duplicate.id=ids[original.id]
            if original.connector:
                duplicate.start=ids.get(original.start,"")
                duplicate.end=ids.get(original.end,"")
            origins.append((duplicate.x,duplicate.y))
        trial=copy.copy(slide)
        trial.objects=[*slide.objects,*copies]
        connectors=[obj for obj in copies if obj.connector]
        offsets=[(20,20),(20,-20),(-20,20),(-20,-20)]
        for distance in (40,80,160,240):
            offsets.extend(((0,distance),(0,-distance),(distance,0),(-distance,0),
                            (distance,distance),(-distance,-distance)))
        def move(dx,dy):
            for obj,(x,y) in zip(copies,origins):
                obj.x=x+dx
                obj.y=y+dy
        def fits(dx,dy):
            return all(0<=min(x,x+obj.w)+dx and
                       max(x,x+obj.w)+dx<=slide.width and
                       0<=min(y,y+obj.h)+dy and
                       max(y,y+obj.h)+dy<=slide.height
                       for obj,(x,y) in zip(copies,origins))
        inside=[offset for offset in offsets if fits(*offset)]
        candidates=inside or offsets
        fallback=candidates[0]
        move(*fallback)
        if connectors and len(connectors)<=4 and len(trial.objects)<=40:
            for dx,dy in candidates:
                move(dx,dy)
                if all(not self.canvas_module.connector_path(trial,obj).isEmpty()
                       for obj in connectors):
                    break
            else:
                move(*fallback)
        self.model.checkpoint()
        slide.objects.extend(copies)
        preview.tool="select"
        self.refresh_objects()
        preview.set_selection(set(ids.values()),ids.get(primary))
        preview.setFocus()
    def delete_object(self):
        selected={obj.id for obj in self.preview.selected_objects()}
        if not selected:
            return
        self.model.checkpoint()
        for item in self.slide().objects:
            if item.connector and item.id not in selected:
                if item.start in selected or item.end in selected:
                    a,b=self.canvas_module.endpoints(self.slide(),item)
                    item.x,item.y=a.x(),a.y()
                    item.w,item.h=b.x()-a.x(),b.y()-a.y()
                    if item.start in selected:
                        item.start=""
                    if item.end in selected:
                        item.end=""
        self.slide().objects[:]=[obj for obj in self.slide().objects if obj.id not in selected]
        self.preview.choose("")
        self.refresh_objects()
    def add_image(self,image):
        if image.isNull():
            self.error("Invalid image")
            return
        if len(self.slide().objects)>=self.document.MAX_OBJECTS:
            self.error("Too many objects")
            return
        if max(image.width(),image.height())>4096:
            image=image.scaled(4096,4096,Qt.AspectRatioMode.KeepAspectRatio,
                               Qt.TransformationMode.SmoothTransformation)
        raw=QByteArray()
        buffer=QBuffer(raw)
        buffer.open(QIODevice.OpenModeFlag.WriteOnly)
        if not image.save(buffer,"PNG") or raw.size()>16*1024*1024:
            self.error("Invalid image")
            return
        buffer.close()
        slide=self.slide()
        factor=min(1.,slide.width*.65/image.width(),slide.height*.65/image.height())
        w,h=image.width()*factor,image.height()*factor
        obj=self.document.Element(kind="image",x=(slide.width-w)/2,y=(slide.height-h)/2,
                                  w=w,h=h,width=0,png=base64.b64encode(bytes(raw)).decode("ascii"))
        self.model.checkpoint()
        slide.objects.append(obj)
        self.preview.choose(obj.id)
        self.refresh_objects()
    def paste(self):
        if not self.clipboard_ready():
            return
        clipboard=QApplication.clipboard()
        mime=clipboard.mimeData()
        if mime is None:
            return
        if mime.hasFormat(DISPLAY_CLIPBOARD_TYPE):
            if (_display_clipboard is not None and
                    bytes(mime.data(DISPLAY_CLIPBOARD_TYPE))==_display_clipboard[0]):
                self.insert_object_copies(_display_clipboard[1],_display_clipboard[2])
                return
        if mime.hasImage():
            self.add_image(clipboard.image())
        elif mime.hasText():
            text=mime.text()[:6000]
            if not text:
                return
            slide=self.slide()
            if len(slide.objects)>=self.document.MAX_OBJECTS:
                self.error("Too many objects")
                return
            w,h=min(420.,slide.width*.75),min(120.,slide.height*.4)
            obj=self.document.Element(kind="text",text=text,x=(slide.width-w)/2,
                                      y=(slide.height-h)/2,w=w,h=h,**self.defaults)
            self.model.checkpoint()
            slide.objects.append(obj)
            self.preview.choose(obj.id)
            self.refresh_objects()
    def open_image(self):
        page=self.tab()
        slide=self.slide()
        def insert(path):
            if not path or not self.has_page(page):
                return
            index=next((i for i,item in enumerate(page.model.slides) if item is slide),None)
            if index is None:
                return
            self.focus_page(page)
            if page.index!=index:
                page.slides.setCurrentRow(index)
            self.insert_image_path(path)
        DialogsFile(self,i18n_text("Add image"),"open",["*.png","*.jpg","*.jpeg","*.webp","*.bmp"],
                    self.last_folder).launch(insert)
    def insert_image_path(self,path):
        reader=QImageReader(str(path))
        reader.setAutoTransform(True)
        size=reader.size()
        if size.isValid() and max(size.width(),size.height())>4096:
            size.scale(4096,4096,Qt.AspectRatioMode.KeepAspectRatio)
            reader.setScaledSize(size)
        self.add_image(reader.read())
    def insert_slide(self,duplicate):
        try:
            self.refresh_slides(self.model.insert(self.index,duplicate))
        except ValueError as error:
            self.error(error)
    def delete_slide(self):
        try:
            self.refresh_slides(self.model.delete(self.index))
        except ValueError as error:
            self.error(error)
    def move_slide(self,direction):
        self.refresh_slides(self.model.move(self.index,direction))
    def undo(self):
        self.model.undo()
        self.refresh_slides(self.index)
    def redo(self):
        self.model.redo()
        self.refresh_slides(self.index)
    def rotate(self,direction):
        self.model.rotate(self.index,direction)
        self.select_slide(self.index)
    def configure_canvas_size(self,page,size=None):
        if not self.has_page(page) or self.tab() is not page:
            return
        slide=page.model.slides[page.index]
        if size is None:
            dialog=self.alignment.ResolutionDialog(self,slide.width,slide.height)
            if dialogs_exec(dialog)!=dialog.DialogCode.Accepted or not self.has_page(page):
                return
            size=dialog.value()
        if not any(item is slide for item in page.model.slides):
            return
        width,height=size
        if (width,height)==(slide.width,slide.height):
            return
        page.model.checkpoint()
        self.alignment.resize_slide(slide,width,height)
        page.preview.update()
        self.page_changed(page)
    def configure_numbering(self):
        page=self.tab()
        if page is None:
            return
        dialog=self.numbering.NumberingDialog(self,page.model.settings)
        for control in dialog.margins:
            control.valueChanged.connect(lambda _=None:page.preview.set_print_margins(dialog.values()["margins"]) if self.has_page(page) else None)
        accepted=dialogs_exec(dialog)==dialog.DialogCode.Accepted
        if self.has_page(page):
            self.update_number(page)
        if accepted and self.has_page(page):
            values=dialog.values()
            if values!=page.model.settings:
                page.model.checkpoint()
                page.model.settings=values
                self.update_number(page)
                self.page_changed(page)
    def update_number(self,page):
        page.preview.number=self.numbering.slide_number(page.model.settings,page.index,len(page.model.slides))
        page.preview.number_position=page.model.settings["position"]
        page.preview.set_print_margins(page.model.settings["margins"])
        slide=page.model.slides[page.index]
        page.dimensions.set_size(slide.width,slide.height)
        page.preview.update()
    def refresh_title(self):
        if self.tab() is None:
            return
        self.update_tab_title(self.tab())
        self.update_number(self.tab())
        self.file_path=self.model.path
        name=self.file_path.name if self.file_path else i18n_text("Untitled")
        self.set_title(f"{'* ' if self.model.dirty else ''}{name} — {i18n_text('Display')}")
        self.status_bar.showMessage(f"{i18n_text('Slide')} {self.index+1}/{len(self.model.slides)}")
    def error(self,error):
        message=error.strerror if isinstance(error,OSError) else str(error)
        dialogs_warning(self,i18n_text("Display"),i18n_text(message or "Invalid presentation"))
    def ask_save(self,page):
        buttons=QMessageBox.StandardButton
        return dialogs_question(self,i18n_text("Save changes?"),self.page_name(page),
                                    buttons.Save|buttons.Discard|buttons.Cancel,buttons.Cancel)
    def new_file(self):
        return self.new_page()
    def reset_document(self):
        return self.new_file()
    def open_file(self):
        DialogsFile(self,i18n_text("Open"),"open",["*.disp","*.cdisplay","*.xml"],
                    self.last_folder).launch(lambda path:path and self.load(path))
    def page_for_path(self,path):
        canonical=Path(path).resolve()
        return next((page for page in self.pages() if page.model.path==canonical),None)
    def load(self,path):
        try:
            path=Path(path).resolve()
            existing=self.page_for_path(path)
            if existing is not None:
                self.focus_page(existing)
                return True
            model=self.numbering.NumberedDocument.load(path)
        except (ValueError,OSError,ET.ParseError,TypeError) as error:
            self.error(error)
            return False
        page=self.tab()
        placeholder=page if (self.tabs.count()==1 and page.model.path is None
                             and not page.model.dirty and not page.model.undo_stack
                             and not page.model.redo_stack) else None
        self.last_folder=model.path.parent
        self.new_page(model)
        if placeholder is not None:
            self.remove_page(placeholder)
        return True
    def dragEnterEvent(self,event):
        if event.mimeData().hasUrls() and event.possibleActions() & Qt.DropAction.CopyAction:
            paths=[Path(url.toLocalFile()) for url in event.mimeData().urls() if url.isLocalFile()]
            if any(path.is_file() and files_is_display(path) for path in paths):
                event.setDropAction(Qt.DropAction.CopyAction)
                event.accept()
                return
        event.ignore()
    dragMoveEvent=dragEnterEvent
    def dropEvent(self,event):
        if not event.mimeData().hasUrls() or not event.possibleActions() & Qt.DropAction.CopyAction:
            event.ignore()
            return
        paths=[Path(url.toLocalFile()) for url in event.mimeData().urls() if url.isLocalFile()]
        valid=[path for path in paths if path.is_file() and files_is_display(path)]
        if not valid:
            event.ignore()
            return
        event.setDropAction(Qt.DropAction.CopyAction)
        event.accept()
        for path in valid:
            self.load(path)
    def save(self,after=None,page=None):
        if not callable(after):
            after=None
        page=self.tab() if page is None else page
        if not self.has_page(page):
            return False
        path=page.model.path
        if path is None or path.suffix.casefold()!=self.document.DISPLAY_SUFFIX:
            self.save_as(after=after,page=page)
            return False
        return self.save_to(path,after=after,page=page)
    def save_as(self,after=None,page=None):
        if not callable(after):
            after=None
        page=self.tab() if page is None else page
        if not self.has_page(page):
            return
        folder=page.model.path.parent if page.model.path else self.last_folder
        DialogsFile(self,i18n_text("Save as"),"save",["*.disp"],folder).launch(
            lambda path:path and self.save_to(path,after=after,page=page))
    def confirm_target(self,path,suffix):
        path=Path(path)
        target=path if path.suffix.casefold()==suffix else path.with_suffix(suffix)
        if target!=path and target.exists():
            if dialogs_question(self,i18n_text("Save as"),i18n_text("Replace existing presentation?"))!=QMessageBox.StandardButton.Yes:
                return None
        return target
    def save_to(self,path,after=None,page=None):
        page=self.tab() if page is None else page
        if not self.has_page(page):
            return False
        path=Path(path)
        if path.suffix.casefold()!=self.document.DISPLAY_SUFFIX:
            path=self.confirm_target(path,self.document.DISPLAY_SUFFIX)
            if path is None:
                return False
        try:
            other=self.page_for_path(path)
            if other is not None and other is not page:
                self.error("Presentation is already open")
                return False
            result=page.model.save(path)
        except (ValueError,OSError,ET.ParseError) as error:
            self.error(error)
            return False
        self.last_folder=result.parent
        self.page_changed(page)
        if callable(after):
            after()
        return True
    def remove_page(self,page):
        if not self.has_page(page):
            return
        if page is self.tab() and self.overlay is not None:
            self.end_slideshow()
        self.translated=[(widget,key) for widget,key in self.translated
                         if not sip.isdeleted(widget) and not
                         (isinstance(widget,QWidget) and page.isAncestorOf(widget))]
        self.tabs.removeTab(self.tabs.indexOf(page))
        page.deleteLater()
        if not self.tabs.count():
            self.new_file()
        else:
            self.document_changed()
    def close_current(self):
        self.close_tab(self.tabs.currentIndex())
    def close_tab(self,index):
        page=self.tabs.widget(index)
        if not self.has_page(page):
            return
        if page.model.dirty:
            choice=self.ask_save(page)
            if choice==QMessageBox.StandardButton.Save:
                self.save(after=lambda:self.remove_page(page),page=page)
                return
            if choice!=QMessageBox.StandardButton.Discard:
                return
        self.remove_page(page)
    def can_close(self):
        self.end_slideshow()
        approved=self._closing_approved
        self._closing_approved={}
        for page in self.pages():
            if not page.model.dirty or approved.get(page)==page.model.snapshot():
                continue
            choice=self.ask_save(page)
            if choice==QMessageBox.StandardButton.Discard:
                approved[page]=page.model.snapshot()
                continue
            if choice!=QMessageBox.StandardButton.Save:
                return False
            if page.model.path is not None and page.model.path.suffix.casefold()==self.document.DISPLAY_SUFFIX:
                if not self.save_to(page.model.path,page=page):
                    return False
            else:
                def resume():
                    self._closing_approved=approved
                    QTimer.singleShot(0,self.close_window)
                self.save_as(after=resume,page=page)
                return False
        return True
    def export_pdf(self):
        slides=copy.deepcopy(self.model.slides)
        settings=copy.deepcopy(self.model.settings)
        self.export_dialog(".pdf","Export as PDF",lambda path:self.exporter.pdf(slides,path,settings))
    def export_png(self):
        slide=copy.deepcopy(self.slide())
        settings=copy.deepcopy(self.model.settings)
        number=self.numbering.slide_number(settings,self.index,len(self.model.slides))
        self.export_dialog(".png","Export as PNG",lambda path:self.exporter.png(slide,path,number,settings["position"],settings["margins"]))
    def export_dialog(self,suffix,title,callback):
        DialogsFile(self,i18n_text(title),"save",["*"+suffix],self.last_folder).launch(
            lambda path:path and self.export_to(path,suffix,callback))
    def export_to(self,path,suffix,callback):
        target=self.confirm_target(path,suffix)
        if target:
            try:
                callback(target)
                self.last_folder=target.parent
            except (OSError,ValueError,RuntimeError) as error:
                self.error(error)
    def export_all_png(self):
        slides=copy.deepcopy(self.model.slides)
        settings=copy.deepcopy(self.model.settings)
        DialogsFile(self,i18n_text("Export all slides as PNG"),"save",["*.png"],self.last_folder).launch(
            lambda path:path and self.write_pngs(Path(path),slides,settings))
    def write_pngs(self,path,slides=None,settings=None):
        slides=self.model.slides if slides is None else slides
        settings=self.model.settings if settings is None else settings
        targets=[path.with_name(f"{path.stem}-{i+1:03}.png") for i in range(len(slides))]
        if any(p.exists() for p in targets):
            if dialogs_question(self,i18n_text("Export all slides as PNG"),i18n_text("Export files already exist"))!=QMessageBox.StandardButton.Yes:
                return
        try:
            for index,(slide,target) in enumerate(zip(slides,targets)):
                self.exporter.png(slide,target,self.numbering.slide_number(settings,index,len(slides)),settings["position"],settings["margins"])
        except (OSError,ValueError,RuntimeError) as error:
            self.error(error)
    def print_preview(self):
        try:
            self.exporter.print_preview(self,copy.deepcopy(self.model.slides),i18n_text("Print preview"),copy.deepcopy(self.model.settings))
        except (ValueError,OSError,RuntimeError) as error:
            self.error(error)
    def print_file(self):
        try:
            self.exporter.print_dialog(self,copy.deepcopy(self.model.slides),copy.deepcopy(self.model.settings))
        except (ValueError,OSError,RuntimeError) as error:
            self.error(error)
    def start_slideshow(self):
        if self.overlay is not None:
            return
        host=self.window()
        parent=host.centralWidget() if hasattr(host,"centralWidget") else host
        if parent is None:
            return
        self.present_index=-1
        self.overlay=self.numbering.SlideCanvas(parent,editable=False)
        self.overlay.stepped.connect(self.step_present)
        self.overlay.escaped.connect(self.end_slideshow)
        self.overlay.hyperlink.connect(self.follow_link)
        parent.installEventFilter(self)
        self.overlay.setGeometry(parent.rect())
        self.show_present_slide()
        self.overlay.show()
        self.overlay.raise_()
        self.overlay.setFocus()
    def eventFilter(self,watched,event):
        overlay=getattr(self,"overlay",None)
        if overlay is not None and watched is overlay.parentWidget() and event.type()==QEvent.Type.Resize:
            overlay.setGeometry(watched.rect())
            overlay.raise_()
        return super().eventFilter(watched,event)
    def show_present_slide(self):
        if self.overlay is None:
            return
        if self.present_index<0:
            self.overlay.set_message(i18n_text("Ready"))
        elif self.present_index>=len(self.model.slides):
            self.overlay.set_message(i18n_text("Done"))
        else:
            self.overlay.number=self.numbering.slide_number(self.model.settings,self.present_index,len(self.model.slides))
            self.overlay.number_position=self.model.settings["position"]
            self.overlay.print_margins=self.model.settings["margins"]
            self.overlay.set_slide(self.model.slides[self.present_index])
    def step_present(self,direction):
        self.present_index=max(-1,min(len(self.model.slides),self.present_index+direction))
        self.show_present_slide()
    def end_slideshow(self):
        if self.overlay is not None:
            self.overlay.parentWidget().removeEventFilter(self)
            self.overlay.hide()
            self.overlay.deleteLater()
            self.overlay=None
            self.preview.setFocus()
    def show_about(self):
        from appabout import appabout_show
        appabout_show(self,"office/display")
def display_launch(path=None):
    manager=windows_manager()
    if manager is None:
        return None
    for window in list(manager.windows):
        if isinstance(window,DisplayWindow) and not sip.isdeleted(window):
            manager.activate(window)
            if path:
                window.load(path)
            return window
    window=manager.open(DisplayWindow())
    if path:
        window.load(path)
    return window
files_register("display",display_launch)
