import base64
import copy
import hashlib
import json
import math
import os
import re
import stat
import tempfile
import uuid
import xml.etree.ElementTree as ET
from dataclasses import dataclass,field,asdict
from pathlib import Path
DISPLAY_SUFFIX= ".disp"
DISPLAY_FORMAT= "coubicals-display"
DISPLAY_READ_FORMATS=(DISPLAY_FORMAT, "cu" + "bes-display")
DISPLAY_LEGACY_SUFFIXES=(".cdisplay", ".xml")
DISPLAY_IMAGE_LIMIT=16 * 1024 * 1024
DISPLAY_ASSETS_LIMIT=64 * 1024 * 1024
DISPLAY_ASSET_NAME=re.compile(r"image-[0-9a-f]{64}\.png")
DISPLAY_MAX_BYTES=64 * 1024 * 1024
DISPLAY_MAX_SLIDES=200
DISPLAY_MAX_TITLE=200
DISPLAY_MAX_BODY=6000
MAX_OBJECTS=500
SHAPES=("square", "rounded_square", "ellipse", "triangle", "star",
          "rectangle", "rounded_rectangle", "disk")
CONNECTOR_ENDS=("line", "start_arrow", "end_arrow", "double_arrow")
CONNECTOR_GROUPS=(
    ("Straight connectors", ""),
    ("Angled connectors", "angled_"),
    ("Curved connectors", "curved_"),
)
CONNECTORS=tuple(prefix+end for _,prefix in CONNECTOR_GROUPS for end in CONNECTOR_ENDS)
def connector_parts(kind):
    for group,prefix in CONNECTOR_GROUPS[1:]:
        if kind.startswith(prefix):
            return group,kind[len(prefix):]
    return CONNECTOR_GROUPS[0][0],kind
KINDS=SHAPES + CONNECTORS + ("text", "image")
def new_id():
    return uuid.uuid4().hex
def color(value,transparent=False):
    if transparent and value == "none":
        return value
    if not re.fullmatch(r"#[a-fA-F0-9]{6}",value):
        raise ValueError("Invalid presentation")
    return value
def image_folder(path):
    return Path(path).with_suffix("")
def image_bytes(data):
    raw=base64.b64decode(data,validate=True)
    return validate_png(raw)
def validate_png(raw):
    if (len(raw) < 33 or len(raw) > DISPLAY_IMAGE_LIMIT
            or not raw.startswith(b"\x89PNG\r\n\x1a\n")
            or raw[12:16] != b"IHDR"):
        raise ValueError("Invalid image")
    w=int.from_bytes(raw[16:20], "big")
    h=int.from_bytes(raw[20:24], "big")
    if not (1 <= w <= 4096 and 1 <= h <= 4096):
        raise ValueError("Invalid image")
    return raw
class DisplayAssets:
    """Companion PNG store. Content-addressed files never replace old assets."""
    def __init__(self,path):
        self.folder=image_folder(path)
        self.pending={}
        self.loaded={}
        self.total=0
    def count_bytes(self,raw):
        self.total += len(raw)
        if self.total > DISPLAY_ASSETS_LIMIT:
            raise ValueError("Presentation images are too large")
    def check_folder(self,create=False):
        if self.folder.is_symlink() or getattr(self.folder, "is_junction",lambda:False)():
            raise ValueError("Invalid presentation image folder")
        if create and not self.folder.exists():
            self.folder.mkdir(exist_ok=True)
        if not self.folder.is_dir():
            raise ValueError("Invalid presentation image folder")
    def collect(self,data):
        raw=image_bytes(data)
        name= "image-" + hashlib.sha256(raw).hexdigest() + ".png"
        if name not in self.pending:
            self.count_bytes(raw)
            self.pending[name]=raw
        return name
    def read_raw(self,name):
        if not DISPLAY_ASSET_NAME.fullmatch(name):
            raise ValueError("Invalid image")
        self.check_folder()
        path=self.folder / name
        try:
            mode=path.lstat().st_mode
            if not stat.S_ISREG(mode):
                raise ValueError("Invalid image")
            with path.open("rb") as stream:
                raw=stream.read(DISPLAY_IMAGE_LIMIT + 1)
        except FileNotFoundError as error:
            raise ValueError("Missing presentation image") from error
        raw=validate_png(raw)
        if hashlib.sha256(raw).hexdigest() != name[6:-4]:
            raise ValueError("Invalid image")
        return raw
    def read(self,name):
        if name not in self.loaded:
            raw=self.read_raw(name)
            self.count_bytes(raw)
            self.loaded[name]=base64.b64encode(raw).decode("ascii")
        return self.loaded[name]
    def commit(self):
        self.check_folder(create=True)
        for name,raw in self.pending.items():
            path=self.folder / name
            try:
                stream=path.open("xb")
            except FileExistsError:
                try:
                    if self.read_raw(name) != raw:
                        raise ValueError("Invalid image")
                except (OSError,ValueError) as error:
                    raise ValueError("Presentation image file conflict") from error
                continue
            try:
                with stream:
                    stream.write(raw)
                    stream.flush()
                    os.fsync(stream.fileno())
            except BaseException:
                path.unlink(missing_ok=True)
                raise
@dataclass
class Element:
    kind:str= "rectangle"
    id:str=field(default_factory=new_id)
    x:float=50.
    y:float=50.
    w:float=180.
    h:float=100.
    rotation:float=0.
    stroke:str= "#303030"
    fill:str= "#dbeafe"
    width:float=2.
    text:str= ""
    font:str= "Sans Serif"
    size:int=24
    bold:bool=False
    italic:bool=False
    underline:bool=False
    text_color:str= "#202020"
    align:str= "center"
    link:str= ""
    png:str= ""
    start:str= ""
    end:str= ""
    start_angle:float=0.
    end_angle:float=0.
    @property
    def connector(self):
        return self.kind in CONNECTORS
    @classmethod
    def from_xml(cls,node,assets=None):
        item=cls(kind=node.get("kind", ""),id=node.get("id", ""))
        if item.kind not in KINDS or not re.fullmatch(r"[a-zA-Z0-9_-]{1,64}",item.id):
            raise ValueError("Invalid presentation")
        for key in ("x","y","w","h","rotation","width","start_angle","end_angle"):
            value=float(node.get(key,str(getattr(item,key))))
            if not math.isfinite(value) or abs(value)>100000:
                raise ValueError("Invalid presentation")
            setattr(item,key,value)
        if not item.connector and (item.w <= 0 or item.h <= 0):
            raise ValueError("Invalid presentation")
        if not 0 <= item.width <= 40:
            raise ValueError("Invalid presentation")
        for key in ("stroke","fill","text_color"):
            setattr(item,key,color(node.get(key,getattr(item,key)),key=="fill"))
        item.size=int(node.get("size","24"))
        if not 6 <= item.size <= 200:
            raise ValueError("Invalid presentation")
        for key in ("bold","italic","underline"):
            setattr(item,key,node.get(key,"0")=="1")
        for key in ("font","align","link","start","end"):
            setattr(item,key,node.get(key,getattr(item,key)))
        if item.align not in ("left","center","right") or len(item.link)>4096 or len(item.font)>200:
            raise ValueError("Invalid presentation")
        item.text=node.findtext("text","")
        item.png=node.findtext("png","")
        reference=node.get("image","")
        if len(item.text)>DISPLAY_MAX_BODY:
            raise ValueError("Invalid presentation")
        if assets is not None:
            if item.png or (item.kind == "image" and not reference):
                raise ValueError("Invalid image")
            if reference:
                if item.kind != "image":
                    raise ValueError("Invalid image")
                item.png=assets.read(reference)
        elif item.png:
            raw=base64.b64decode(item.png,validate=True)
            if not raw.startswith(b"\x89PNG\r\n\x1a\n") or len(raw)>DISPLAY_IMAGE_LIMIT:
                raise ValueError("Invalid image")
        return item
    def to_xml(self,parent,assets=None):
        values=asdict(self)
        text=values.pop("text")
        png=values.pop("png")
        node=ET.SubElement(parent,"object",{k:str(int(v)) if isinstance(v,bool) else str(v) for k,v in values.items()})
        ET.SubElement(node,"text").text=text
        if assets is not None:
            if self.kind == "image":
                node.set("image",assets.collect(png))
            elif png:
                raise ValueError("Invalid image")
        elif png:
            ET.SubElement(node,"png").text=png
@dataclass
class Slide:
    label:str= ""
    width:int=960
    height:int=540
    objects:list=field(default_factory=list)
    @classmethod
    def from_xml(cls,node,assets=None):
        slide=cls(node.get("label",""),int(node.get("width","960")),int(node.get("height","540")))
        if len(slide.label)>DISPLAY_MAX_TITLE or not (100<=slide.width<=4096 and 100<=slide.height<=4096):
            raise ValueError("Invalid presentation")
        children=node.findall("object")
        if len(children)>MAX_OBJECTS:
            raise ValueError("Too many objects")
        slide.objects=[Element.from_xml(n,assets) for n in children]
        ids={item.id:item for item in slide.objects}
        if len(ids)!=len(slide.objects):
            raise ValueError("Invalid presentation")
        for item in slide.objects:
            if item.connector:
                for key in ("start","end"):
                    target=ids.get(getattr(item,key))
                    if target is None or target.connector:
                        setattr(item,key,"")
        return slide
    @classmethod
    def legacy(cls,node):
        if not isinstance(node,dict):
            raise ValueError("Invalid presentation")
        title,body=node.get("title",""),node.get("body","")
        if not isinstance(title,str) or not isinstance(body,str):
            raise ValueError("Invalid presentation")
        if len(title)>DISPLAY_MAX_TITLE or len(body)>DISPLAY_MAX_BODY:
            raise ValueError("Invalid presentation")
        slide=cls(label=title)
        bg=color(node.get("background","#ffffff"))
        fg=color(node.get("foreground","#182c46"))
        accent=color(node.get("accent","#2773b8"))
        if bg!="#ffffff":
            slide.objects.append(Element(kind="rectangle",x=0,y=0,w=960,h=540,fill=bg,width=0))
        slide.objects.append(Element(kind="rectangle",x=42,y=44,w=8,h=118,fill=accent,width=0))
        for value,y,h,size,bold in ((title,45,122,node.get("title_size",44),True),
                                     (body,188,303,node.get("body_size",26),False)):
            if value:
                slide.objects.append(Element(kind="text",x=66,y=y,w=838,h=h,text=value,
                                             size=max(6,min(200,int(size))),bold=bold,
                                             fill="none",width=0,text_color=fg))
        return slide
    def to_xml(self,parent,assets=None):
        node=ET.SubElement(parent,"slide",label=self.label,width=str(self.width),height=str(self.height))
        for item in self.objects:
            item.to_xml(node,assets)
class DisplayDocument:
    def __init__(self):
        self.slides=[Slide()]
        self.path=None
        self.saved=copy.deepcopy(self.slides)
        self.undo_stack=[]
        self.redo_stack=[]
    @property
    def dirty(self):
        return self.slides!=self.saved
    def checkpoint(self):
        self.undo_stack.append(copy.deepcopy(self.slides))
        del self.undo_stack[:-30]
        self.redo_stack.clear()
    def undo(self):
        if self.undo_stack:
            self.redo_stack.append(copy.deepcopy(self.slides))
            self.slides=self.undo_stack.pop()
    def redo(self):
        if self.redo_stack:
            self.undo_stack.append(copy.deepcopy(self.slides))
            self.slides=self.redo_stack.pop()
    def insert(self,index,duplicate=False):
        if len(self.slides)>=DISPLAY_MAX_SLIDES:
            raise ValueError("Too many slides")
        self.checkpoint()
        self.slides.insert(index+1,copy.deepcopy(self.slides[index]) if duplicate else Slide())
        return index+1
    def delete(self,index):
        if len(self.slides)<=1:
            raise ValueError("Keep at least one slide")
        self.checkpoint()
        del self.slides[index]
        return min(index,len(self.slides)-1)
    def move(self,index,direction):
        target=index+direction
        if 0<=target<len(self.slides):
            self.checkpoint()
            self.slides[index],self.slides[target]=self.slides[target],self.slides[index]
            return target
        return index
    def rotate(self,index,direction):
        self.checkpoint()
        slide=self.slides[index]
        oldw,oldh=slide.width,slide.height
        def rot(x,y):
            return (oldh-y,x) if direction>0 else (y,oldw-x)
        for obj in slide.objects:
            if obj.connector:
                p=rot(obj.x,obj.y);q=rot(obj.x+obj.w,obj.y+obj.h)
                obj.x,obj.y=p
                obj.w,obj.h=q[0]-p[0],q[1]-p[1]
            else:
                x,y=rot(obj.x+obj.w/2,obj.y+obj.h/2)
                obj.x,obj.y=x-obj.w/2,y-obj.h/2
                obj.rotation=(obj.rotation+direction*90)%360
        slide.width,slide.height=oldh,oldw
    @classmethod
    def load(cls,path):
        path=Path(path).resolve()
        with path.open("rb") as stream:
            raw=stream.read(DISPLAY_MAX_BYTES+1)
        if len(raw)>DISPLAY_MAX_BYTES:
            raise ValueError("Presentation is too large")
        text=raw.decode("utf-8-sig")
        model=cls()
        if text.lstrip().startswith("{"):
            data=json.loads(text)
            if data.get("format") not in DISPLAY_READ_FORMATS or data.get("version")!=1:
                raise ValueError("Invalid presentation")
            rows=data.get("slides")
            if not isinstance(rows,list) or not 1<=len(rows)<=DISPLAY_MAX_SLIDES:
                raise ValueError("Invalid presentation")
            model.slides=[Slide.legacy(row) for row in rows]
        else:
            if "<!DOCTYPE" in text.upper() or "<!ENTITY" in text.upper():
                raise ValueError("Invalid presentation")
            root=ET.fromstring(text)
            version=root.get("version")
            if root.tag not in DISPLAY_READ_FORMATS or version not in ("2","3"):
                raise ValueError("Invalid presentation")
            assets=DisplayAssets(path) if version=="3" else None
            rows=root.findall("slide")
            if not 1<=len(rows)<=DISPLAY_MAX_SLIDES:
                raise ValueError("Invalid presentation")
            model.slides=[Slide.from_xml(row,assets) for row in rows]
        model.path=path.resolve()
        model.saved=copy.deepcopy(model.slides)
        return model
    def save(self,path):
        path=Path(path)
        if path.suffix.casefold() != DISPLAY_SUFFIX:
            path=path.with_suffix(DISPLAY_SUFFIX)
        assets=DisplayAssets(path)
        root=ET.Element(DISPLAY_FORMAT,version="3")
        for slide in self.slides:
            slide.to_xml(root,assets)
        data=ET.tostring(root,encoding="utf-8",xml_declaration=True)
        if len(data)>DISPLAY_MAX_BYTES:
            raise ValueError("Presentation is too large")
        try:
            ET.fromstring(data)
        except ET.ParseError as error:
            raise ValueError("Invalid presentation") from error
        assets.commit()
        fd,temp=tempfile.mkstemp(prefix=".display-",dir=path.parent)
        try:
            with os.fdopen(fd,"wb") as stream:
                stream.write(data)
                stream.flush()
                os.fsync(stream.fileno())
            if path.exists():
                os.chmod(temp,path.stat().st_mode&0o777)
            os.replace(temp,path)
        finally:
            if os.path.exists(temp):
                os.unlink(temp)
        self.path=path.resolve()
        self.saved=copy.deepcopy(self.slides)
        return self.path
