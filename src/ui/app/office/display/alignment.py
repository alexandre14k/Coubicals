import math
import copy
from PyQt6.QtCore import QPointF,QRectF,Qt,pyqtSignal
from PyQt6.QtGui import QColor,QPainter,QPainterPath,QPainterPathStroker,QPen
from PyQt6.QtWidgets import QComboBox,QDialog,QDialogButtonBox,QLabel,QVBoxLayout
import coubicals_display_canvas as canvas
from coubicals_display_numbering import SlideCanvas as NumberedCanvas,checked_settings,print_bounds
from i18n import i18n_app
tr=i18n_app("office/display")
RESOLUTIONS=(
    ("qHD",960,540),
    ("wxga",1366,768),
    ("fullHD",1920,1080),
)
SNAP_PIXELS=7
DRAG_PIXELS=3
def resolution_name(width,height):
    for name,w,h in RESOLUTIONS:
        if (width,height) in ((w,h),(h,w)):
            return name
    return tr("Custom")
def resize_slide(slide,width,height):
    if (width,height) not in [(w,h) for _,w,h in RESOLUTIONS]:
        raise ValueError("Invalid canvas size")
    if (slide.width,slide.height) == (width,height):
        return False
    scale=min(width / slide.width,height / slide.height)
    offset_x=(width - slide.width * scale) / 2
    offset_y=(height - slide.height * scale) / 2
    def limit(value):
        return max(-100000.,min(100000.,value))
    for obj in slide.objects:
        obj.x=limit(obj.x * scale + offset_x)
        obj.y=limit(obj.y * scale + offset_y)
        obj.w=limit(obj.w * scale)
        obj.h=limit(obj.h * scale)
        obj.width=max(0.,min(40.,obj.width * scale))
        obj.size=max(6,min(200,round(obj.size * scale)))
    slide.width,slide.height=width,height
    return True
def snap_axis(anchors,targets,tolerance):
    best=None
    for anchor in anchors:
        for target in targets:
            difference=target - anchor
            distance=abs(difference)
            if distance <= tolerance and (best is None or distance < best[0]):
                best=(distance,difference,target)
    return (best[1],best[2]) if best is not None else (0.,None)
UNIFORM_SHAPES={"square", "rounded_square", "disk"}
MIN_SHAPE=12.
def resize_object(obj,fixed,width,height):
    result=copy.copy(obj)
    width=max(MIN_SHAPE,min(100000.,width))
    height=max(MIN_SHAPE,min(100000.,height))
    if obj.kind in UNIFORM_SHAPES:
        height=width=max(width,height)
    angle=math.radians(obj.rotation)
    c,s=math.cos(angle),math.sin(angle)
    result.x=fixed.x()+(c*width-s*height-width)/2
    result.y=fixed.y()+(s*width+c*height-height)/2
    result.w,result.h=width,height
    return result
def outline_edges(obj):
    r=canvas.mapped_path(obj).boundingRect()
    return r.left(),r.right(),r.top(),r.bottom()
def snap_size(obj,fixed,width,height,targets,margins,tolerance):
    uniform=obj.kind in UNIFORM_SHAPES
    base=(max(MIN_SHAPE,width,height),) if uniform else (max(MIN_SHAPE,width),max(MIN_SHAPE,height))
    def make(values):
        return resize_object(obj,fixed,values[0],values[0] if uniform else values[1])
    def edges(values):
        return outline_edges(make(values))
    def gradients(values):
        current=edges(values)
        columns=[]
        for i in range(len(values)):
            step=max(.1,abs(values[i])*.0001)
            trial=list(values);trial[i]+=step
            nxt=edges(trial)
            columns.append(tuple((b-a)/step for a,b in zip(current,nxt)))
        return current,list(zip(*columns))
    current,jac=gradients(base)
    choices=[]
    for axis,indices in enumerate(((0,1),(2,3))):
        candidates=[]
        for edge in indices:
            if sum(v*v for v in jac[edge])<1e-8:
                continue
            for priority,values in enumerate((margins[axis],targets[axis])):
                for value in values:
                    delta=value-current[edge]
                    if abs(delta)<=tolerance:
                        candidates.append((priority,abs(delta),edge,value))
        if candidates:
            choices.append(min(candidates))
    choices.sort()
    def solve(constraints):
        values=list(base)
        for _ in range(5):
            coords,jac=gradients(values)
            errors=[target-coords[edge] for _,_,edge,target in constraints]
            if max(map(abs,errors))<1e-4:
                return values
            rows=[jac[edge] for _,_,edge,_ in constraints]
            if len(rows)==2 and len(values)==2:
                (a,b),(c,d)=rows
                det=a*d-b*c
                if abs(det)<1e-8:
                    return None
                dx=(errors[0]*d-b*errors[1])/det
                dy=(a*errors[1]-errors[0]*c)/det
                values[0]+=dx
                values[1]+=dy
            else:
                row=rows[0]
                norm=sum(x*x for x in row)
                if norm<1e-8:
                    return None
                values=[v+errors[0]*g/norm for v,g in zip(values,row)]
            if any(not MIN_SHAPE<=v<=100000. or abs(v-b)>4*tolerance
                   for v,b in zip(values,base)):
                return None
        return None
    attempts=([choices] if len(choices)==2 and not uniform else [])+[[c] for c in choices]
    result=make(base)
    for attempt in attempts:
        values=solve(attempt)
        if values is not None:
            result=make(values)
            break
    edges_after=outline_edges(result)
    guides=[None,None]
    for _,_,edge,target in choices:
        if abs(edges_after[edge]-target)<1e-3:
            guides[edge//2]=target
    return result,tuple(guides)
class CanvasSizeLabel(QComboBox):
    size_selected=pyqtSignal(int,int)
    def __init__(self,parent=None):
        super().__init__(parent)
        self.setAccessibleName(tr("Canvas size"))
        self.activated.connect(self.select_size)
    def set_size(self,width,height):
        sizes=[(w,h) if width>=height else (h,w) for _,w,h in RESOLUTIONS]
        if (width,height) not in sizes:
            sizes.append((width,height))
        blocked=self.blockSignals(True)
        try:
            self.clear()
            for w,h in sizes:
                self.addItem(f"{w} × {h} px",(w,h))
            self.setCurrentIndex(sizes.index((width,height)))
        finally:
            self.blockSignals(blocked)
    def select_size(self,index):
        size=self.itemData(index)
        if size:
            self.size_selected.emit(*size)
class ResolutionDialog(QDialog):
    def __init__(self,parent,width,height):
        super().__init__(parent)
        self.setWindowTitle(tr("Canvas size"))
        layout=QVBoxLayout(self)
        self.options=QComboBox()
        for index,(name,w,h) in enumerate(RESOLUTIONS):
            self.options.addItem(name,(w,h))
            self.options.setItemData(index, f"{w} × {h} px", Qt.ItemDataRole.ToolTipRole)
            if (width,height) in ((w,h),(h,w)):
                self.options.setCurrentIndex(index)
        self.options.currentIndexChanged.connect(self.update_tooltip)
        self.update_tooltip()
        layout.addWidget(self.options)
        buttons=QDialogButtonBox(QDialogButtonBox.StandardButton.Ok |
                                   QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)
    def update_tooltip(self,*_):
        w,h=self.options.currentData()
        self.options.setToolTip(f"{w} × {h} px")
    def value(self):
        return tuple(self.options.currentData())
class SlideCanvas(NumberedCanvas):
    """Keep the original canvas and route model; add editor-only interactions."""
    tool_used=pyqtSignal(str)
    def __init__(self,*args,**kwargs):
        self.resize_drag=None
        self.selection_ids=set()
        self.group_drag=None
        self.marquee=None
        self.guides=(None,None)
        self.print_margins=[.5,.5,.5,.5]
        super().__init__(*args,**kwargs)
    def set_slide(self,slide):
        self.selection_ids.clear()
        self.resize_drag=None
        self.group_drag=None
        self.marquee=None
        self.guides=(None,None)
        super().set_slide(slide)
    def selected_objects(self):
        if self.slide is None:
            return []
        return [obj for obj in self.slide.objects if obj.id in self.selection_ids]
    def set_selection(self,ids,primary=None):
        members=[obj.id for obj in (self.slide.objects if self.slide else []) if obj.id in ids]
        self.selection_ids=set(members)
        self.selection=primary if primary in self.selection_ids else (members[-1] if members else "")
        self.selected.emit(self.selection)
        self.update()
    def choose(self,id):
        self.set_selection({id} if id else set(),id)
    def set_print_margins(self,margins):
        self.print_margins=checked_settings({"margins":margins})["margins"]
        self.update()
    def object_path(self,obj):
        if not obj.connector:
            return canvas.mapped_path(obj)
        path=canvas.connector_path(self.slide,obj)
        stroker=QPainterPathStroker()
        stroker.setWidth(max(obj.width,4 / self.geometry_map()[0]))
        return stroker.createStroke(path).intersected(canvas.connector_clip(self.slide))
    def selection_bounds(self,objects):
        bounds=None
        shapes=[obj for obj in objects if not obj.connector]
        for obj in shapes or objects:
            if obj.connector:
                a,b=canvas.endpoints(self.slide,obj)
                points=([a] if not obj.start else []) + ([b] if not obj.end else [])
                if not points:
                    continue
                rect=QRectF(points[0],points[-1]).normalized()
            else:
                rect=canvas.mapped_path(obj).boundingRect()
            bounds=QRectF(rect) if bounds is None else bounds.united(rect)
        return bounds
    def snap_targets(self,selected):
        if self.slide is None:
            return [],[]
        w,h=self.slide.width,self.slide.height
        left,top,right,bottom=print_bounds(w,h,self.print_margins)
        xs=[w / 2,0.,float(w),left,right]
        ys=[h / 2,0.,float(h),top,bottom]
        for obj in self.slide.objects:
            if obj.id in selected or obj.connector:
                continue
            r=canvas.mapped_path(obj).boundingRect()
            xs.extend((r.left(),r.center().x(),r.right()))
            ys.extend((r.top(),r.center().y(),r.bottom()))
        return xs,ys
    def margin_targets(self):
        left,top,right,bottom=print_bounds(self.slide.width,self.slide.height,self.print_margins)
        return (left,right),(top,bottom)
    def move_axis(self,edges,targets,margins,tolerance):
        delta,guide=snap_axis((edges[0],edges[-1]),margins,tolerance)
        return (delta,guide) if guide is not None else snap_axis(edges,targets,tolerance)
    def begin_resize(self,obj,point):
        fixed=canvas.transform(obj).map(QPointF(obj.x,obj.y))
        self.resize_drag=dict(obj=obj,original=copy.copy(obj),start=point,
                              fixed=fixed,targets=self.snap_targets({obj.id}),
                              margins=self.margin_targets(),committed=False)
    def move_resize(self,point):
        drag=self.resize_drag
        obj,old=drag["obj"],drag["original"]
        dx,dy=point.x()-drag["start"].x(),point.y()-drag["start"].y()
        scale=self.geometry_map()[0]
        if not drag["committed"] and math.hypot(dx,dy)*scale<DRAG_PIXELS:
            return
        angle=math.radians(old.rotation)
        c,s=math.cos(angle),math.sin(angle)
        width=old.w+c*dx+s*dy
        height=old.h-s*dx+c*dy
        resized,guides=snap_size(old,drag["fixed"],width,height,drag["targets"],
                                 drag["margins"],SNAP_PIXELS/scale)
        self.guides=guides
        if not drag["committed"] and any(abs(getattr(obj,k)-getattr(resized,k))>1e-7
                                          for k in ("x","y","w","h")):
            self.checkpoint.emit()
            drag["committed"]=True
        if drag["committed"]:
            obj.x,obj.y,obj.w,obj.h=resized.x,resized.y,resized.w,resized.h
        self.update()
    def finish_resize(self):
        drag=self.resize_drag
        self.resize_drag=None
        self.guides=(None,None)
        if drag is not None and drag["committed"]:
            self.changed.emit()
        self.update()
    def near_handle(self,obj,point):
        if obj is None:
            return False
        tol=10 / self.geometry_map()[0]
        if obj.connector:
            handles=canvas.endpoints(self.slide,obj)
        else:
            handles=[canvas.transform(obj).map(QPointF(obj.x + obj.w,obj.y + obj.h))]
        return any(math.hypot(point.x() - h.x(),point.y() - h.y()) <= tol
                   for h in handles)
    def mousePressEvent(self,event):
        if (not self.editable or self.slide is None or self.tool != "select"
                or event.button() != Qt.MouseButton.LeftButton):
            return super().mousePressEvent(event)
        self.setFocus()
        self.guides=(None,None)
        self.group_drag=None
        self.resize_drag=None
        self.marquee=None
        self.drag=None
        point=self.point(event.position())
        additive=bool(event.modifiers() & (Qt.KeyboardModifier.ControlModifier |
                                             Qt.KeyboardModifier.ShiftModifier))
        if not additive and len(self.selection_ids) == 1 and self.near_handle(self.object(),point):
            obj=self.object()
            if obj.connector:
                return super().mousePressEvent(event)
            self.begin_resize(obj,point)
            event.accept()
            return
        obj=self.hit(point)
        if obj is None:
            initial=set(self.selection_ids) if additive else set()
            if not additive:
                self.set_selection(set())
            self.marquee=(point,point,initial)
            self.update()
            event.accept()
            return
        if additive:
            ids=set(self.selection_ids)
            if obj.id in ids:
                ids.remove(obj.id)
                self.set_selection(ids)
                event.accept()
                return
            ids.add(obj.id)
            self.set_selection(ids,obj.id)
        elif obj.id not in self.selection_ids:
            self.choose(obj.id)
        else:
            self.set_selection(self.selection_ids,obj.id)
        objects=self.selected_objects()
        originals=[(o,o.x,o.y,o.w,o.h) for o in objects]
        moving=any(not o.connector or not (o.start and o.end) for o in objects)
        if moving:
            self.group_drag=dict(start=point,originals=originals,
                bounds=self.selection_bounds(objects),
                targets=self.snap_targets(self.selection_ids),
                committed=False,moved=False)
        event.accept()
    def move_group(self,point):
        drag=self.group_drag
        dx,dy=point.x() - drag["start"].x(),point.y() - drag["start"].y()
        scale=self.geometry_map()[0]
        if not drag["committed"] and math.hypot(dx,dy) * scale < DRAG_PIXELS:
            return
        bounds=drag["bounds"]
        gx=gy=None
        if bounds is not None:
            xs,ys=drag["targets"]
            mx,my=self.margin_targets()
            tx,gx=self.move_axis((bounds.left()+dx,bounds.center().x()+dx,bounds.right()+dx),
                                    xs,mx,SNAP_PIXELS/scale)
            ty,gy=self.move_axis((bounds.top()+dy,bounds.center().y()+dy,bounds.bottom()+dy),
                                    ys,my,SNAP_PIXELS/scale)
            dx += tx
            dy += ty
        self.guides=gx,gy
        if not drag["committed"] and (abs(dx) > 1e-8 or abs(dy) > 1e-8):
            self.checkpoint.emit()
            drag["committed"]=True
        if not drag["committed"]:
            self.update()
            return
        for obj,x,y,w,h in drag["originals"]:
            if not obj.connector:
                obj.x,obj.y=x + dx,y + dy
        for obj,x,y,w,h in drag["originals"]:
            if obj.connector:
                a,b=canvas.endpoints(self.slide,obj)
                if not obj.start:
                    a=QPointF(x + dx,y + dy)
                if not obj.end:
                    b=QPointF(x + w + dx,y + h + dy)
                obj.x,obj.y=a.x(),a.y()
                obj.w,obj.h=b.x() - a.x(),b.y() - a.y()
        drag["moved"]=True
        self.update()
    def create(self,p,q):
        obj=super().create(p,q)
        if obj.connector or not self.editable:
            return obj
        if math.hypot(q.x()-p.x(),q.y()-p.y())*self.geometry_map()[0]<DRAG_PIXELS:
            return obj
        tolerance=SNAP_PIXELS/self.geometry_map()[0]
        mx,my=self.margin_targets()
        edges=outline_edges(obj)
        dx,gx=snap_axis(edges[:2],mx,tolerance)
        dy,gy=snap_axis(edges[2:],my,tolerance)
        obj.x+=dx
        obj.y+=dy
        self.guides=gx,gy
        return obj
    def mouseMoveEvent(self,event):
        if self.resize_drag is not None:
            self.move_resize(self.point(event.position()))
            event.accept()
            return
        if self.marquee is not None:
            start,_,initial=self.marquee
            self.marquee=start,self.point(event.position()),initial
            self.update()
            event.accept()
            return
        if self.group_drag is not None:
            self.move_group(self.point(event.position()))
            event.accept()
            return
        super().mouseMoveEvent(event)
    def finish_marquee(self,point):
        start,_,initial=self.marquee
        self.marquee=None
        if math.hypot(point.x() - start.x(),point.y() - start.y()) * self.geometry_map()[0] < DRAG_PIXELS:
            self.set_selection(initial)
            return
        rect=QRectF(start,point).normalized()
        area=QPainterPath()
        area.addRect(rect)
        ids=set(initial)
        for obj in self.slide.objects:
            path=self.object_path(obj)
            if not path.isEmpty() and (path.intersects(area) or area.contains(path)):
                ids.add(obj.id)
        self.set_selection(ids)
    def finish_group(self):
        drag=self.group_drag
        self.group_drag=None
        self.guides=(None,None)
        if drag is not None and drag["moved"]:
            self.changed.emit()
        self.update()
    def mouseReleaseEvent(self,event):
        if event.button() == Qt.MouseButton.LeftButton:
            if self.resize_drag is not None:
                self.move_resize(self.point(event.position()))
                self.finish_resize()
                event.accept()
                return
            if self.marquee is not None:
                self.finish_marquee(self.point(event.position()))
                event.accept()
                return
            if self.group_drag is not None:
                self.move_group(self.point(event.position()))
                self.finish_group()
                event.accept()
                return
        creating=bool(self.drag and self.drag[0]=="create" and self.slide is not None)
        slide=self.slide
        count=len(slide.objects) if creating else 0
        super().mouseReleaseEvent(event)
        if creating and self.slide is slide and len(slide.objects)>count:
            obj=slide.objects[-1]
            if not obj.connector:
                edges=outline_edges(obj)
                mx,my=self.margin_targets()
                tolerance=SNAP_PIXELS/self.geometry_map()[0]
                dx,_=snap_axis(edges[:2],mx,tolerance)
                dy,_=snap_axis(edges[2:],my,tolerance)
                if abs(dx)>1e-7 or abs(dy)>1e-7:
                    obj.x+=dx
                    obj.y+=dy
                    self.changed.emit()
            self.tool_used.emit(obj.kind)
        self.guides=(None,None)
        self.update()
    def focusOutEvent(self,event):
        if self.marquee is not None:
            self.marquee=None
        if self.group_drag is not None:
            self.finish_group()
        if self.resize_drag is not None:
            self.finish_resize()
        self.guides=(None,None)
        self.update()
        super().focusOutEvent(event)
    def paintEvent(self,event):
        primary=self.selection
        multiple=len(self.selection_ids) > 1
        if multiple:
            self.selection= ""
        try:
            super().paintEvent(event)
        finally:
            self.selection=primary
        if not self.editable or self.slide is None:
            return
        scale,x,y=self.geometry_map()
        painter=QPainter(self)
        try:
            painter.translate(x,y)
            painter.scale(scale,scale)
            painter.setClipRect(QRectF(0,0,self.slide.width,self.slide.height))
            painter.setRenderHint(QPainter.RenderHint.Antialiasing)
            painter.setBrush(Qt.BrushStyle.NoBrush)
            l,t,r,b=print_bounds(self.slide.width,self.slide.height,self.print_margins)
            painter.setPen(QPen(QColor(105,115,130,165),1./scale,Qt.PenStyle.DashLine))
            painter.drawRect(QRectF(l,t,r-l,b-t))
            if multiple:
                painter.setPen(QPen(QColor("#2585e9"),1.4 / scale,Qt.PenStyle.DashLine))
                for obj in self.selected_objects():
                    painter.drawPath(self.object_path(obj))
            if self.marquee is not None:
                a,b,_=self.marquee
                painter.setPen(QPen(QColor("#2585e9"),1. / scale,Qt.PenStyle.DashLine))
                painter.setBrush(QColor(37,133,233,38))
                painter.drawRect(QRectF(a,b).normalized())
                painter.setBrush(Qt.BrushStyle.NoBrush)
            gx,gy=self.guides
            painter.setPen(QPen(QColor(255,0,0,128),1. / scale,Qt.PenStyle.DotLine))
            if gx is not None:
                painter.drawLine(QPointF(gx,0),QPointF(gx,self.slide.height))
            if gy is not None:
                painter.drawLine(QPointF(0,gy),QPointF(self.slide.width,gy))
        finally:
            painter.end()
