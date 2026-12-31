import base64
import copy
import hashlib
import math
import os
import re
import tempfile
import stat
import zipfile
import zlib
import xml.etree.ElementTree as ET
from pathlib import Path
from PyQt6.QtCore import QPointF,QRectF,Qt
from PyQt6.QtGui import QColor,QFont,QPainter
from PyQt6.QtWidgets import (QCheckBox,QComboBox,QDialog,QDialogButtonBox,
    QDoubleSpinBox,QFormLayout,QLabel,QSpinBox,QVBoxLayout)
import coubicals_display_document as document
import coubicals_display_canvas as canvas
from i18n import i18n_app
tr=i18n_app("office/display")
POSITIONS=("top-left", "top-center", "top-right",
             "bottom-left", "bottom-center", "bottom-right")
POSITION_LABELS=("Top left", "Top center", "Top right",
                   "Bottom left", "Bottom center", "Bottom right")
def default_settings():
    return dict(numbering=False,offset=0,position="bottom-right",
                margins=[.5,.5,.5,.5])
def checked_settings(values):
    settings=default_settings()
    try:
        settings["numbering"]=values.get("numbering",False) in (True,1,"1","true")
        settings["offset"]=max(0,min(99999,int(values.get("offset",0))))
        position=values.get("position","bottom-right")
        if position in POSITIONS:
            settings["position"]=position
        margins=list(map(float,values.get("margins",settings["margins"])))
        if len(margins)==4 and all(math.isfinite(x) for x in margins):
            settings["margins"]=[max(.5,min(100.,x)) for x in margins]
    except (ValueError,TypeError,OverflowError):
        pass
    return settings
def slide_number(settings,index,count):
    if not settings["numbering"] or index==0 or not 0<=index<count:
        return ""
    offset=settings["offset"]
    return f"{index+offset} / {count-1+offset}"
PACKAGE_VERSION= "5"
PACKAGE_LEGACY_VERSION= "4"
PACKAGE_CONTENT= "content.xml"
PACKAGE_EXTRA= "extra/"
PACKAGE_OVERHEAD=64 * 1024 * 1024
PACKAGE_TEXT_NAME=re.compile(r"text-[0-9a-f]{64}\.txt")
PACKAGE_TEXT_LIMIT=64 * 1024 * 1024
def package_asset_name(name):
    if not isinstance(name,str) or not name.startswith(PACKAGE_EXTRA):
        raise ValueError("Invalid presentation image")
    filename=name[len(PACKAGE_EXTRA):]
    if not document.DISPLAY_ASSET_NAME.fullmatch(filename):
        raise ValueError("Invalid presentation image")
    return filename
def package_text_name(name):
    if not isinstance(name,str) or not name.startswith(PACKAGE_EXTRA):
        raise ValueError("Invalid presentation")
    filename=name[len(PACKAGE_EXTRA):]
    if not PACKAGE_TEXT_NAME.fullmatch(filename):
        raise ValueError("Invalid presentation")
    return filename
def package_text_member(name):
    return name.startswith(PACKAGE_EXTRA) and bool(
        PACKAGE_TEXT_NAME.fullmatch(name[len(PACKAGE_EXTRA):]))
def package_xml(data):
    if len(data)>document.DISPLAY_MAX_BYTES:
        raise ValueError("Presentation is too large")
    text=data.decode("utf-8-sig")
    if "<!DOCTYPE" in text.upper() or "<!ENTITY" in text.upper():
        raise ValueError("Invalid presentation")
    return ET.fromstring(text)
class PackageAssets:
    """Content-addressed PNGs and UTF-8 texts, never extracted."""
    def __init__(self,archive=None):
        self.archive=archive
        self.pending={}
        self.loaded={}
        self.total=0
        self.text_pending={}
        self.text_loaded={}
        self.text_total=0
    def count_bytes(self,raw):
        self.total+=len(raw)
        if self.total>document.DISPLAY_ASSETS_LIMIT:
            raise ValueError("Presentation images are too large")
    def collect(self,data):
        raw=document.image_bytes(data)
        name=PACKAGE_EXTRA+"image-"+hashlib.sha256(raw).hexdigest()+".png"
        if name not in self.pending:
            self.count_bytes(raw)
            self.pending[name]=raw
        return name
    def read(self,name):
        filename=package_asset_name(name)
        if name not in self.loaded:
            try:
                raw=self.archive.read(name)
            except KeyError as error:
                raise ValueError("Missing presentation image") from error
            raw=document.validate_png(raw)
            if hashlib.sha256(raw).hexdigest()!=filename[6:-4]:
                raise ValueError("Invalid image")
            self.count_bytes(raw)
            self.loaded[name]=base64.b64encode(raw).decode("ascii")
        return self.loaded[name]
    def count_text(self,raw):
        self.text_total+=len(raw)
        if self.text_total>PACKAGE_TEXT_LIMIT:
            raise ValueError("Presentation is too large")
    def collect_text(self,value):
        if len(value)>document.DISPLAY_MAX_BODY:
            raise ValueError("Invalid presentation")
        raw=value.encode("utf-8")
        name=PACKAGE_EXTRA+"text-"+hashlib.sha256(raw).hexdigest()+".txt"
        if name not in self.text_pending:
            self.count_text(raw)
            self.text_pending[name]=raw
        return name
    def read_text(self,name):
        filename=package_text_name(name)
        if name not in self.text_loaded:
            try:
                raw=self.archive.read(name)
            except KeyError as error:
                raise ValueError("Invalid presentation") from error
            if (len(raw)>4*document.DISPLAY_MAX_BODY
                    or hashlib.sha256(raw).hexdigest()!=filename[5:-4]):
                raise ValueError("Invalid presentation")
            value=raw.decode("utf-8")
            if len(value)>document.DISPLAY_MAX_BODY:
                raise ValueError("Invalid presentation")
            self.count_text(raw)
            self.text_loaded[name]=value
        return self.text_loaded[name]
    def write(self,archive):
        archive.writestr(PACKAGE_EXTRA,b"",compress_type=zipfile.ZIP_STORED)
        for name,raw in sorted(self.pending.items()):
            archive.writestr(name,raw,compress_type=zipfile.ZIP_STORED)
        for name,raw in sorted(self.text_pending.items()):
            archive.writestr(name,raw,compress_type=zipfile.ZIP_DEFLATED)
def package_externalize_text(root,assets):
    for slide in root.findall("slide"):
        for item in slide.findall("object"):
            node=item.find("text")
            if node is None:
                continue
            value=node.text or ""
            if value or item.get("kind")=="text":
                node.set("src",assets.collect_text(value))
                node.text=None
            else:
                item.remove(node)
def package_restore_text(nodes,assets):
    for slide in nodes:
        objects=slide.findall("object")
        if len(objects)>document.MAX_OBJECTS:
            raise ValueError("Too many objects")
        for item in objects:
            texts=item.findall("text")
            if len(texts)>1:
                raise ValueError("Invalid presentation")
            if not texts:
                if item.get("kind")=="text":
                    raise ValueError("Invalid presentation")
                continue
            node=texts[0]
            if (set(node.attrib)!={"src"} or len(node)
                    or node.text not in (None,"")):
                raise ValueError("Invalid presentation")
            node.text=assets.read_text(node.attrib.pop("src"))
def package_check(archive):
    infos=archive.infolist()
    if len(infos)>2*document.DISPLAY_MAX_SLIDES*document.MAX_OBJECTS+2:
        raise ValueError("Too many presentation assets")
    seen=set()
    image_size=0
    text_size=0
    for info in infos:
        name=info.filename
        mode=stat.S_IFMT(info.external_attr>>16)
        if (name!=info.orig_filename or name in seen or info.flag_bits&1
                or info.compress_type not in (zipfile.ZIP_STORED,zipfile.ZIP_DEFLATED)):
            raise ValueError("Invalid presentation archive")
        seen.add(name)
        if name==PACKAGE_EXTRA:
            if not info.is_dir() or info.file_size or mode not in (0,stat.S_IFDIR):
                raise ValueError("Invalid presentation archive")
        elif name==PACKAGE_CONTENT:
            if mode not in (0,stat.S_IFREG) or info.file_size>document.DISPLAY_MAX_BYTES:
                raise ValueError("Invalid presentation content")
        elif package_text_member(name):
            if mode not in (0,stat.S_IFREG) or info.file_size>4*document.DISPLAY_MAX_BODY:
                raise ValueError("Invalid presentation")
            text_size+=info.file_size
            if text_size>PACKAGE_TEXT_LIMIT:
                raise ValueError("Presentation is too large")
        else:
            package_asset_name(name)
            if mode not in (0,stat.S_IFREG) or not 33<=info.file_size<=document.DISPLAY_IMAGE_LIMIT:
                raise ValueError("Invalid presentation image")
            image_size+=info.file_size
            if image_size>document.DISPLAY_ASSETS_LIMIT:
                raise ValueError("Presentation images are too large")
    if PACKAGE_CONTENT not in seen:
        raise ValueError("Missing presentation content")
def package_load(cls,path):
    path=Path(path).resolve()
    limit=document.DISPLAY_MAX_BYTES+document.DISPLAY_ASSETS_LIMIT+PACKAGE_TEXT_LIMIT+PACKAGE_OVERHEAD
    if path.stat().st_size>limit:
        raise ValueError("Presentation is too large")
    try:
        with zipfile.ZipFile(path,"r") as archive:
            package_check(archive)
            root=package_xml(archive.read(PACKAGE_CONTENT))
            version=root.get("version")
            if root.tag not in document.DISPLAY_READ_FORMATS or version not in (PACKAGE_LEGACY_VERSION,PACKAGE_VERSION):
                raise ValueError("Invalid presentation")
            nodes=root.findall("slide")
            if not 1<=len(nodes)<=document.DISPLAY_MAX_SLIDES:
                raise ValueError("Invalid presentation")
            assets=PackageAssets(archive)
            if version==PACKAGE_VERSION:
                package_restore_text(nodes,assets)
            elif any(package_text_member(name) for name in archive.namelist()):
                raise ValueError("Invalid presentation")
            model=cls()
            model.slides=[document.Slide.from_xml(node,assets) for node in nodes]
            model.path=path
            model.saved=copy.deepcopy(model.slides)
            return model,root
    except (zipfile.BadZipFile,zipfile.LargeZipFile,RuntimeError,NotImplementedError,
            EOFError,zlib.error) as error:
        raise ValueError("Invalid presentation archive") from error
class NumberedDocument(document.DisplayDocument):
    """Single-file presentation package with legacy import and layout metadata."""
    def __init__(self):
        super().__init__()
        self.settings=default_settings()
        self.saved_settings=copy.deepcopy(self.settings)
    @property
    def dirty(self):
        return super().dirty or self.settings!=self.saved_settings
    def snapshot(self):
        return copy.deepcopy((self.slides,self.settings))
    def checkpoint(self):
        self.undo_stack.append(self.snapshot())
        del self.undo_stack[:-30]
        self.redo_stack.clear()
    def undo(self):
        if self.undo_stack:
            self.redo_stack.append(self.snapshot())
            self.slides,self.settings=self.undo_stack.pop()
    def redo(self):
        if self.redo_stack:
            self.undo_stack.append(self.snapshot())
            self.slides,self.settings=self.redo_stack.pop()
    @classmethod
    def load(cls,path):
        path=Path(path).resolve()
        with path.open("rb") as stream:
            prefix=stream.read(4)
        if prefix.startswith(b"PK"):
            model,root=package_load(cls,path)
        else:
            model=super().load(path)
            with model.path.open("rb") as stream:
                raw=stream.read(document.DISPLAY_MAX_BYTES+1)
            if len(raw)>document.DISPLAY_MAX_BYTES:
                raise ValueError("Presentation is too large")
            root=None if raw.decode("utf-8-sig").lstrip().startswith("{") else package_xml(raw)
        if root is not None:
            node=root.find("layout")
            if node is not None:
                model.settings=checked_settings(dict(node.attrib,
                    margins=[node.get(k,"0.5") for k in ("left","top","right","bottom")]))
        model.saved_settings=copy.deepcopy(model.settings)
        return model
    def save(self,path):
        path=Path(path)
        if path.suffix.casefold()!=document.DISPLAY_SUFFIX:
            path=path.with_suffix(document.DISPLAY_SUFFIX)
        assets=PackageAssets()
        root=ET.Element(document.DISPLAY_FORMAT,version=PACKAGE_VERSION)
        settings=checked_settings(self.settings)
        attrs={"numbering":str(int(settings["numbering"])),
               "offset":str(settings["offset"]),"position":settings["position"]}
        attrs.update({k:str(v) for k,v in zip(("left","top","right","bottom"),settings["margins"])})
        ET.SubElement(root,"layout",attrs)
        if not 1<=len(self.slides)<=document.DISPLAY_MAX_SLIDES:
            raise ValueError("Invalid presentation")
        for slide in self.slides:
            if len(slide.objects)>document.MAX_OBJECTS:
                raise ValueError("Too many objects")
            slide.to_xml(root,assets)
        package_externalize_text(root,assets)
        data=ET.tostring(root,encoding="utf-8",xml_declaration=True)
        package_xml(data)
        fd,temp=tempfile.mkstemp(prefix=".display-",dir=path.parent)
        try:
            with os.fdopen(fd,"w+b") as stream:
                with zipfile.ZipFile(stream,"w",compression=zipfile.ZIP_DEFLATED) as archive:
                    archive.writestr(PACKAGE_CONTENT,data)
                    assets.write(archive)
                stream.flush()
                os.fsync(stream.fileno())
            if path.exists():
                os.chmod(temp,path.stat().st_mode & 0o777)
            os.replace(temp,path)
        finally:
            if os.path.exists(temp):
                os.unlink(temp)
        self.path=path.resolve()
        self.saved=copy.deepcopy(self.slides)
        self.settings=settings
        self.saved_settings=copy.deepcopy(settings)
        return self.path
class NumberingDialog(QDialog):
    def __init__(self,parent,settings):
        super().__init__(parent)
        self.setWindowTitle(tr("Slide numbering and print margins"))
        layout=QVBoxLayout(self)
        form=QFormLayout()
        layout.addLayout(form)
        self.enabled=QCheckBox(tr("Show slide number / total"))
        self.enabled.setChecked(settings["numbering"])
        form.addRow(self.enabled)
        self.offset=QSpinBox()
        self.offset.setRange(0,99999)
        self.offset.setValue(settings["offset"])
        form.addRow(tr("Numbering offset"),self.offset)
        note=QLabel(tr("The first slide has no number. Numbering starts on the second slide."))
        note.setWordWrap(True)
        form.addRow(note)
        self.position=QComboBox()
        for key,label in zip(POSITIONS,POSITION_LABELS):
            self.position.addItem(tr(label),key)
        self.position.setCurrentIndex(max(0,self.position.findData(settings["position"])))
        form.addRow(tr("Number position"),self.position)
        self.margins=[]
        for key,value in zip(("Left margin","Top margin","Right margin","Bottom margin"),settings["margins"]):
            control=QDoubleSpinBox()
            control.setRange(.5,100.)
            control.setDecimals(2)
            control.setSingleStep(.5)
            control.setSuffix(" mm")
            control.setValue(value)
            self.margins.append(control)
            form.addRow(tr(key),control)
        buttons=QDialogButtonBox(QDialogButtonBox.StandardButton.Ok|QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)
    def values(self):
        return checked_settings(dict(numbering=self.enabled.isChecked(),offset=self.offset.value(),
            position=self.position.currentData(),margins=[control.value() for control in self.margins]))
def print_bounds(width,height,margins):
    left,top,right,bottom=margins
    def fit(a,b,span):
        if a + b <= span - 1:
            return a,b
        scale=max(0.,span - 2) / max(.001,a + b - 1)
        return .5 + (a - .5) * scale,.5 + (b - .5) * scale
    left,right=fit(left,right,width * 25.4 / 96)
    top,bottom=fit(top,bottom,height * 25.4 / 96)
    px=96 / 25.4
    return left * px,top * px,width - right * px,height - bottom * px
def draw_number(painter,slide,area,number,position,margins=None):
    if not number:
        return
    scale=min(area.width()/slide.width,area.height()/slide.height)
    if scale<=0:
        return
    x=area.x()+(area.width()-slide.width*scale)/2
    y=area.y()+(area.height()-slide.height*scale)/2
    painter.save()
    try:
        painter.translate(x,y)
        painter.scale(scale,scale)
        painter.setClipRect(QRectF(0,0,slide.width,slide.height),Qt.ClipOperation.IntersectClip)
        font=QFont("Sans Serif")
        font.setPixelSize(max(8,round(slide.height*.032)))
        painter.setFont(font)
        painter.setPen(QColor("#303030"))
        margin=max(4.,slide.height*.024)
        l,t,r,b=print_bounds(slide.width,slide.height,margins or default_settings()["margins"])
        l,t=max(margin,l+2),max(margin,t+2)
        r,b=min(slide.width-margin,r-2),min(slide.height-margin,b-2)
        if r<=l or b<=t:
            return
        rect=QRectF(l,t,r-l,b-t)
        v,h=position.split("-")
        flags={"top":Qt.AlignmentFlag.AlignTop,"bottom":Qt.AlignmentFlag.AlignBottom}[v]
        flags|={"left":Qt.AlignmentFlag.AlignLeft,"center":Qt.AlignmentFlag.AlignHCenter,
                "right":Qt.AlignmentFlag.AlignRight}[h]
        painter.drawText(rect,flags,number)
    finally:
        painter.restore()
def paint_numbered(painter,slide,area,number="",position="bottom-right",margins=None,print_clip=False):
    if print_clip:
        scale=min(area.width()/slide.width,area.height()/slide.height)
        if scale<=0:return
        x=area.x()+(area.width()-slide.width*scale)/2
        y=area.y()+(area.height()-slide.height*scale)/2
        painter.save()
        try:
            painter.translate(x,y)
            painter.scale(scale,scale)
            rect=QRectF(0,0,slide.width,slide.height)
            painter.setClipRect(rect,Qt.ClipOperation.IntersectClip)
            painter.fillRect(rect,QColor("#ffffff"))
            painter.setRenderHint(QPainter.RenderHint.Antialiasing)
            painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
            for obj in slide.objects:
                canvas.paint_object(painter,slide,obj)
        finally:
            painter.restore()
    else:
        canvas.display_paint(painter,slide,area)
    draw_number(painter,slide,area,number,position,margins)
def inside_snap(slide,point,tolerance,toward=None):
    for obj in reversed(slide.objects):
        if obj.connector or not canvas.mapped_path(obj).contains(point):
            continue
        inverse,valid=canvas.transform(obj).inverted()
        if not valid:
            continue
        target=inverse.map(toward if toward is not None else point)
        dx,dy=target.x()-obj.x-obj.w/2,target.y()-obj.y-obj.h/2
        angle=math.atan2(dy,dx)
        return obj.id,angle,canvas.border_point(obj,angle)
    return canvas.snap(slide,point,tolerance)
class SlideCanvas(canvas.SlideCanvas):
    def __init__(self,*args,**kwargs):
        super().__init__(*args,**kwargs)
        self.number=""
        self.number_position="bottom-right"
        self.print_margins=default_settings()["margins"]
    def paintEvent(self,event):
        super().paintEvent(event)
        if self.slide is None or not self.number:
            return
        scale,x,y=self.geometry_map()
        painter=QPainter(self)
        try:
            draw_number(painter,self.slide,QRectF(x,y,self.slide.width*scale,self.slide.height*scale),
                        self.number,self.number_position,self.print_margins)
        finally:
            painter.end()
    def create(self,p,q):
        obj=document.Element(kind=self.tool,**self.defaults)
        if not obj.connector:
            return super().create(p,q)
        tolerance=12/self.geometry_map()[0]
        obj.start,obj.start_angle,a=inside_snap(self.slide,p,tolerance,q)
        obj.end,obj.end_angle,b=inside_snap(self.slide,q,tolerance,p)
        obj.x,obj.y=a.x(),a.y()
        obj.w,obj.h=b.x()-a.x(),b.y()-a.y()
        return obj
    def mouseMoveEvent(self,event):
        if not self.drag or self.drag[0]!="endpoint":
            return super().mouseMoveEvent(event)
        p=self.point(event.position())
        _,start,(obj,which)=self.drag
        if not self.drag_committed:
            if math.hypot(p.x()-start.x(),p.y()-start.y())<1:
                return
            self.checkpoint.emit()
            self.drag_committed=True
        a,b=canvas.endpoints(self.slide,obj)
        ref,angle,p=inside_snap(self.slide,p,12/self.geometry_map()[0],b if which==0 else a)
        if which==0:
            obj.start,obj.start_angle=ref,angle
            a=p
        else:
            obj.end,obj.end_angle=ref,angle
            b=p
        obj.x,obj.y=a.x(),a.y()
        obj.w,obj.h=b.x()-a.x(),b.y()-a.y()
        self.update()
