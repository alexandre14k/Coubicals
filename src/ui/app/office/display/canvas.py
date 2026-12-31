import base64
import heapq
import math
from functools import lru_cache
from PyQt6.QtCore import QPointF,QRectF,Qt,pyqtSignal
from PyQt6.QtGui import (QColor,QFont,QImage,QPainter,QPainterPath,QPainterPathStroker,
                         QPen,QPolygonF,QTransform)
from PyQt6.QtWidgets import QWidget
from coubicals_display_document import Element,connector_parts
def transform(obj):
    cx,cy=obj.x+obj.w/2,obj.y+obj.h/2
    t=QTransform()
    t.translate(cx,cy)
    t.rotate(obj.rotation)
    t.translate(-cx,-cy)
    return t
def shape_path(obj):
    r=QRectF(obj.x,obj.y,obj.w,obj.h)
    p=QPainterPath()
    if obj.kind in ("ellipse","disk"):
        p.addEllipse(r)
    elif obj.kind in ("rounded_square","rounded_rectangle"):
        rad=min(obj.w,obj.h)*.17
        p.addRoundedRect(r,rad,rad)
    elif obj.kind in ("triangle","star"):
        count=3 if obj.kind=="triangle" else 10
        points=[]
        for i in range(count):
            angle=2*math.pi*i/count-math.pi/2
            factor=.42 if obj.kind=="star" and i%2 else 1.
            points.append(QPointF(r.center().x()+r.width()/2*math.cos(angle)*factor,
                                  r.center().y()+r.height()/2*math.sin(angle)*factor))
        p.addPolygon(QPolygonF(points))
        p.closeSubpath()
    else:
        p.addRect(r)
    return p
def mapped_path(obj):
    return transform(obj).map(shape_path(obj))
def border_point(obj,angle):
    p=shape_path(obj)
    center=QPointF(obj.x+obj.w/2,obj.y+obj.h/2)
    dx,dy=math.cos(angle),math.sin(angle)
    lo,hi=0.,max(obj.w,obj.h)*2
    for _ in range(24):
        middle=(lo+hi)/2
        test=QPointF(center.x()+dx*middle,center.y()+dy*middle)
        if p.contains(test):
            lo=middle
        else:
            hi=middle
    return transform(obj).map(QPointF(center.x()+dx*lo,center.y()+dy*lo))
def snap(slide,point,tolerance):
    best=None
    for obj in slide.objects:
        if obj.connector:
            continue
        inverse,valid=transform(obj).inverted()
        if not valid:
            continue
        p=inverse.map(point)
        angle=math.atan2(p.y()-obj.y-obj.h/2,p.x()-obj.x-obj.w/2)
        edge=border_point(obj,angle)
        distance=math.hypot(edge.x()-point.x(),edge.y()-point.y())
        if distance<=tolerance and (best is None or distance<best[0]):
            best=(distance,obj.id,angle,edge)
    return (best[1],best[2],best[3]) if best else ("",0.,point)
def endpoints(slide,obj):
    points=[QPointF(obj.x,obj.y),QPointF(obj.x+obj.w,obj.y+obj.h)]
    for i,(ref,angle) in enumerate(((obj.start,obj.start_angle),(obj.end,obj.end_angle))):
        target=next((x for x in slide.objects if x.id==ref and not x.connector),None)
        if target is not None:
            points[i]=border_point(target,angle)
    return points
def _obstacles(slide):
    return [item for item in slide.objects if not item.connector]
def _outward(obj,angle,anchor):
    mapping=transform(obj)
    inverse,ok=mapping.inverted()
    if not ok:
        return QPointF(math.cos(angle),math.sin(angle))
    p=inverse.map(anchor)
    cx,cy=obj.x+obj.w/2,obj.y+obj.h/2
    radial=QPointF(math.cos(angle),math.sin(angle))
    outline=shape_path(obj)
    if obj.kind in ("ellipse","disk"):
        n=QPointF((p.x()-cx)/(obj.w/2)**2,(p.y()-cy)/(obj.h/2)**2)
    else:
        best=None
        n=radial
        for poly in outline.toSubpathPolygons():
            for a,b in zip(poly,poly[1:]):
                dx,dy=b.x()-a.x(),b.y()-a.y()
                length=math.hypot(dx,dy)
                if length<1e-8:
                    continue
                q=max(0.,min(1.,((p.x()-a.x())*dx+(p.y()-a.y())*dy)/(length*length)))
                edge=QPointF(a.x()+q*dx,a.y()+q*dy)
                normal=QPointF(dy/length,-dx/length)
                if outline.contains(edge+normal*.01):
                    normal=-normal
                distance=math.hypot(p.x()-edge.x(),p.y()-edge.y())
                alignment=normal.x()*radial.x()+normal.y()*radial.y()
                score=(round(distance,4),-alignment)
                if best is None or score<best:
                    best,n=score,normal
    length=math.hypot(n.x(),n.y())
    n=n/length if length>1e-9 else radial
    projected=mapping.map(p+n)-mapping.map(p)
    length=math.hypot(projected.x(),projected.y())
    return projected/length if length>1e-9 else radial
def _bounds(item,margin):
    r=mapped_path(item).boundingRect()
    m=margin+max(0.,item.width)/2
    return (r.left()-m,r.top()-m,r.right()+m,r.bottom()+m)
def _inside(point,rect):
    x,y=point
    l,t,r,b=rect
    eps=1e-6
    return l+eps<x<r-eps and t+eps<y<b-eps
def _clear(a,b,rects):
    for rect in rects:
        if _inside(a,rect) or _inside(b,rect):
            return False
        lo,hi=0.,1.
        for start,end,minimum,maximum in ((a[0],b[0],rect[0],rect[2]),
                                          (a[1],b[1],rect[1],rect[3])):
            minimum+=1e-6
            maximum-=1e-6
            delta=end-start
            if abs(delta)<1e-10:
                if not minimum<start<maximum:
                    lo,hi=1.,0.
                    break
            else:
                q0,q1=sorted(((minimum-start)/delta,(maximum-start)/delta))
                lo,hi=max(lo,q0),min(hi,q1)
                if hi<=lo:
                    break
        if hi>lo:
            return False
    return True
def _compact(points):
    out=[]
    for p in points:
        if out and math.hypot(p[0]-out[-1][0],p[1]-out[-1][1])<1e-7:
            continue
        while len(out)>1:
            a,b=out[-2:]
            dx,dy=b[0]-a[0],b[1]-a[1]
            ex,ey=p[0]-b[0],p[1]-b[1]
            if abs(dx*ey-dy*ex)>1e-7 or dx*ex+dy*ey<0:
                break
            out.pop()
        out.append(p)
    return out
def _route(a,b,rects,width,height,straight=False):
    if any(_inside(a,r) or _inside(b,r) for r in rects):
        return None
    if straight and _clear(a,b,rects):
        return [a,b]
    mx,my=(a[0]+b[0])/2,(a[1]+b[1])/2
    candidates=([a,(mx,a[1]),(mx,b[1]),b],
                [a,(a[0],my),(b[0],my),b],
                [a,(a[0],b[1]),b],[a,(b[0],a[1]),b])
    for candidate in candidates:
        if all(_clear(x,y,rects) for x,y in zip(candidate,candidate[1:])):
            return _compact(candidate)
    left=min(0.,a[0],b[0]);right=max(width,a[0],b[0])
    top=min(0.,a[1],b[1]);bottom=max(height,a[1],b[1])
    xs=sorted({left,right,a[0],b[0],*(v for r in rects for v in (r[0],r[2]) if left<v<right)})
    ys=sorted({top,bottom,a[1],b[1],*(v for r in rects for v in (r[1],r[3]) if top<v<bottom)})
    start=(xs.index(a[0]),ys.index(a[1]),-1)
    goal=(xs.index(b[0]),ys.index(b[1]))
    def position(node):
        return xs[node[0]],ys[node[1]]
    def heuristic(node):
        x,y=position(node)
        return abs(x-b[0])+abs(y-b[1])
    costs={start:0.}
    previous={}
    queue=[(heuristic(start),0.,start)]
    steps=0
    while queue and steps<16000:
        _,cost,node=heapq.heappop(queue)
        if cost!=costs.get(node):
            continue
        steps+=1
        i,j,direction=node
        if (i,j)==goal:
            result=[position(node)]
            while node in previous:
                node=previous[node]
                result.append(position(node))
            result=_compact(result[::-1])
            if straight:
                shortened=[result[0]]
                index=0
                while index<len(result)-1:
                    n=len(result)-1
                    while n>index+1 and not _clear(result[index],result[n],rects):
                        n-=1
                    shortened.append(result[n]);index=n
                result=shortened
            return result
        for di,dj,axis in ((1,0,0),(-1,0,0),(0,1,1),(0,-1,1)):
            ni,nj=i+di,j+dj
            if not (0<=ni<len(xs) and 0<=nj<len(ys)):
                continue
            other=(ni,nj,axis)
            p,q=position(node),position(other)
            if not _clear(p,q,rects):
                continue
            nc=cost+abs(q[0]-p[0])+abs(q[1]-p[1])+(8. if direction not in (-1,axis) else 0.)
            if nc<costs.get(other,float("inf")):
                costs[other]=nc
                previous[other]=node
                heapq.heappush(queue,(nc+heuristic(other),nc,other))
    return None
def _lead(anchor,normal,rect):
    x,y=anchor
    dx,dy=normal.x(),normal.y()
    distances=[]
    if abs(dx)>1e-9:
        distances.append(((rect[2] if dx>0 else rect[0])-x)/dx)
    if abs(dy)>1e-9:
        distances.append(((rect[3] if dy>0 else rect[1])-y)/dy)
    travel=max(0.,min(distances)) if distances else 0.
    return x+dx*(travel+.02),y+dy*(travel+.02)
def _as_path(points,curved,margin):
    path=QPainterPath(QPointF(*points[0]))
    for a,b,c in zip(points,points[1:],points[2:]):
        if not curved:
            path.lineTo(QPointF(*b))
            continue
        ab,bc=math.dist(a,b),math.dist(b,c)
        radius=min(7.,margin*.45,ab*.30,bc*.30)
        if radius<.1:
            path.lineTo(QPointF(*b))
            continue
        p=QPointF(b[0]+(a[0]-b[0])*radius/ab,b[1]+(a[1]-b[1])*radius/ab)
        q=QPointF(b[0]+(c[0]-b[0])*radius/bc,b[1]+(c[1]-b[1])*radius/bc)
        path.lineTo(p)
        path.quadTo(QPointF(*b),q)
    path.lineTo(QPointF(*points[-1]))
    return path
def _open_curve(pa,pb,s,t,rects):
    span=math.dist(s,t)
    if span<18 or not _clear(s,t,rects):
        return None
    along=QPointF((t[0]-s[0])/span,(t[1]-s[1])/span)
    normal=QPointF(-along.y(),along.x())
    start,end=QPointF(*s),QPointF(*t)
    a,b=QPointF(*pa),QPointF(*pb)
    def unit(v):
        length=math.hypot(v.x(),v.y())
        return v/length if length>1e-6 else along
    n0,n1=unit(start-a),unit(b-end)
    handle=min(36.,span*.18)
    for side in (1,-1):
        middle=(start+end)/2+normal*(side*min(40.,span*.20))
        curve=QPainterPath(start)
        curve.cubicTo(start+n0*handle,middle-along*handle,middle)
        curve.cubicTo(middle+along*handle,end-n1*handle,end)
        n=max(32,min(400,int(curve.length()/3)+1))
        points=[curve.pointAtPercent(i/n) for i in range(n+1)]
        coords=[(p.x(),p.y()) for p in points]
        if all(_clear(x,y,rects) for x,y in zip(coords,coords[1:])):
            path=QPainterPath(a)
            if a!=start:
                path.lineTo(start)
            path.connectPath(curve)
            if b!=end:
                path.lineTo(b)
            return path
    return None
def connector_path(slide,obj):
    geometry=tuple((item.id,item.kind,item.x,item.y,item.w,item.h,item.rotation,item.width)
                   for item in _obstacles(slide))
    key=(obj.kind,obj.x,obj.y,obj.w,obj.h,obj.width,obj.start,obj.end,obj.start_angle,obj.end_angle)
    return _cached_connector_path(slide.width,slide.height,geometry,key)
@lru_cache(maxsize=256)
def _cached_connector_path(width,height,geometry,key):
    class Scene:
        pass
    slide=Scene()
    slide.width,slide.height=width,height
    slide.objects=[Element(id=i,kind=k,x=x,y=y,w=w,h=h,rotation=rot,width=stroke)
                   for i,k,x,y,w,h,rot,stroke in geometry]
    kind,x,y,w,h,stroke,start,end,sa,ea=key
    obj=Element(kind=kind,x=x,y=y,w=w,h=h,width=stroke,start=start,end=end,start_angle=sa,end_angle=ea)
    a,b=endpoints(slide,obj)
    pa,pb=(a.x(),a.y()),(b.x(),b.y())
    anchors=[next((item for item in slide.objects if item.id==ref),None) for ref in (start,end)]
    route,_=connector_parts(kind)
    for margin in (max(12.,stroke/2+9.),max(2.,stroke/2+1.)):
        rects=[_bounds(item,margin) for item in slide.objects]
        leads=[]
        valid=True
        for point,anchor,target,angle in zip((pa,pb),(a,b),anchors,(sa,ea)):
            if target is None:
                if any(_inside(point,r) for r in rects):
                    valid=False
                    break
                leads.append(point)
                continue
            index=slide.objects.index(target)
            normal=_outward(target,angle,anchor)
            lead=_lead(point,normal,rects[index])
            if not _clear(point,lead,[r for j,r in enumerate(rects) if j!=index]):
                valid=False
                break
            outline=mapped_path(target)
            if any(outline.contains(QPointF(point[0]+(lead[0]-point[0])*t/32,
                                            point[1]+(lead[1]-point[1])*t/32)) for t in range(1,33)):
                valid=False
                break
            leads.append(lead)
        if not valid:
            continue
        s,t=leads
        mid=_route(s,t,rects,width,height,route=="Straight connectors")
        if mid is None:
            continue
        points=_compact([pa,*mid,pb])
        if len(points)<2:
            return QPainterPath()
        if route=="Curved connectors" and not rects:
            dx,dy=pb[0]-pa[0],pb[1]-pa[1]
            path=QPainterPath(a)
            path.quadTo(QPointF((pa[0]+pb[0])/2-dy*.3,(pa[1]+pb[1])/2+dx*.3),b)
            return path
        if route=="Curved connectors":
            curve=_open_curve(pa,pb,s,t,rects)
            if curve is not None:
                return curve
        return _as_path(points,route=="Curved connectors",max(0.,margin-stroke/2))
    return QPainterPath()
def connector_clip(slide):
    geometry=tuple((item.kind,item.x,item.y,item.w,item.h,item.rotation,item.width)
                   for item in _obstacles(slide))
    return _cached_connector_clip(slide.width,slide.height,geometry)
@lru_cache(maxsize=32)
def _cached_connector_clip(width,height,geometry):
    clip=QPainterPath()
    clip.addRect(QRectF(0,0,width,height))
    for kind,x,y,w,h,rotation,stroke in geometry:
        item=Element(kind=kind,x=x,y=y,w=w,h=h,rotation=rotation,width=stroke)
        outline=mapped_path(item)
        if item.width>0:
            stroker=QPainterPathStroker()
            stroker.setWidth(item.width)
            outline=outline.united(stroker.createStroke(outline))
        clip=clip.subtracted(outline)
    return clip
def arrow(painter,tip,other,width,color):
    if math.hypot(tip.x()-other.x(),tip.y()-other.y())<1e-6:
        return
    angle=math.atan2(tip.y()-other.y(),tip.x()-other.x())
    length=max(10.,width*4.)
    points=[tip]+[QPointF(tip.x()-length*math.cos(angle+a),
                         tip.y()-length*math.sin(angle+a)) for a in (-.48,.48)]
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(color)
    painter.drawPolygon(QPolygonF(points))
@lru_cache(maxsize=24)
def image_data(data):
    try:
        return QImage.fromData(base64.b64decode(data),"PNG")
    except (ValueError,TypeError):
        return QImage()
def paint_object(painter,slide,obj):
    painter.save()
    try:
        if obj.connector:
            path=connector_path(slide,obj)
            if path.isEmpty():
                return
            painter.setClipPath(connector_clip(slide),Qt.ClipOperation.IntersectClip)
            _,ends=connector_parts(obj.kind)
            color=QColor(obj.stroke)
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.setPen(QPen(color,max(.5,obj.width),Qt.PenStyle.SolidLine,
                                Qt.PenCapStyle.RoundCap,Qt.PenJoinStyle.RoundJoin))
            painter.drawPath(path)
            a,b=endpoints(slide,obj)
            if ends in ("start_arrow","double_arrow"):
                e=path.elementAt(1)
                arrow(painter,a,QPointF(e.x,e.y),obj.width,color)
            if ends in ("end_arrow","double_arrow"):
                e=path.elementAt(path.elementCount()-2)
                arrow(painter,b,QPointF(e.x,e.y),obj.width,color)
            return
        painter.setWorldTransform(transform(obj),True)
        path=shape_path(obj)
        if obj.kind=="image":
            img=image_data(obj.png)
            if not img.isNull():
                painter.drawImage(QRectF(obj.x,obj.y,obj.w,obj.h),img)
        else:
            painter.setBrush(Qt.BrushStyle.NoBrush if obj.fill=="none" else QColor(obj.fill))
            painter.setPen(Qt.PenStyle.NoPen if obj.width==0 else QPen(QColor(obj.stroke),obj.width))
            painter.drawPath(path)
        if obj.text:
            font=QFont(obj.font)
            font.setPixelSize(obj.size)
            font.setBold(obj.bold)
            font.setItalic(obj.italic)
            font.setUnderline(obj.underline or bool(obj.link))
            painter.setFont(font)
            painter.setPen(QColor(obj.text_color))
            r=QRectF(obj.x+5,obj.y+4,max(1,obj.w-10),max(1,obj.h-8))
            align={"left":Qt.AlignmentFlag.AlignLeft,"center":Qt.AlignmentFlag.AlignHCenter,
                   "right":Qt.AlignmentFlag.AlignRight}[obj.align]
            flags=align.value|Qt.AlignmentFlag.AlignVCenter.value|Qt.TextFlag.TextWordWrap.value
            painter.setClipPath(path,Qt.ClipOperation.IntersectClip)
            painter.drawText(r,flags,obj.text)
    finally:
        painter.restore()
def display_paint(painter,slide,area):
    scale=min(area.width()/slide.width,area.height()/slide.height)
    if scale<=0:
        return
    x=area.x()+(area.width()-slide.width*scale)/2
    y=area.y()+(area.height()-slide.height*scale)/2
    painter.save()
    try:
        painter.translate(x,y)
        painter.scale(scale,scale)
        rect=QRectF(0,0,slide.width,slide.height)
        painter.setClipRect(rect)
        painter.fillRect(rect,QColor("#ffffff"))
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        for obj in slide.objects:
            paint_object(painter,slide,obj)
    finally:
        painter.restore()
class SlideCanvas(QWidget):
    selected=pyqtSignal(str)
    changed=pyqtSignal()
    checkpoint=pyqtSignal()
    edit_text=pyqtSignal(str)
    hyperlink=pyqtSignal(str)
    stepped=pyqtSignal(int)
    escaped=pyqtSignal()
    def __init__(self,parent=None,editable=True):
        super().__init__(parent)
        self.slide=None
        self.editable=editable
        self.selection=""
        self.tool="select"
        self.defaults={}
        self.drag=None
        self.drag_committed=False
        self.preview=None
        self.message=""
        self.setMinimumSize(160,90)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setMouseTracking(True)
    def set_slide(self,slide):
        self.slide=slide
        self.selection=""
        self.drag=None
        self.drag_committed=False
        self.preview=None
        self.update()
    def set_message(self,text):
        self.slide=None
        self.message=text
        self.update()
    def choose(self,id):
        self.selection=id
        self.selected.emit(id)
        self.update()
    def object(self):
        return next((e for e in self.slide.objects if e.id==self.selection),None) if self.slide else None
    def geometry_map(self):
        if not self.slide:
            return 1.,0.,0.
        padding=12 if self.editable else 0
        scale=max(.001,min((self.width()-2*padding)/self.slide.width,
                            (self.height()-2*padding)/self.slide.height))
        return scale,(self.width()-self.slide.width*scale)/2,(self.height()-self.slide.height*scale)/2
    def point(self,p):
        scale,x,y=self.geometry_map()
        return QPointF((p.x()-x)/scale,(p.y()-y)/scale)
    def hit(self,p):
        if not self.slide:
            return None
        tolerance=8/self.geometry_map()[0]
        for obj in reversed(self.slide.objects):
            if obj.connector:
                stroker=QPainterPathStroker()
                stroker.setWidth(max(obj.width+2*tolerance,2*tolerance))
                stroker.setCapStyle(Qt.PenCapStyle.RoundCap)
                stroker.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
                if (connector_clip(self.slide).contains(p)
                        and stroker.createStroke(connector_path(self.slide,obj)).contains(p)):
                    return obj
            elif mapped_path(obj).contains(p):
                return obj
        return None
    def paintEvent(self,event):
        painter=QPainter(self)
        try:
            painter.fillRect(self.rect(),QColor("#202124") if not self.editable else QColor("#777777"))
            if not self.slide:
                painter.setPen(QColor("#ffffff"))
                font=QFont("Sans Serif")
                font.setPixelSize(32)
                painter.setFont(font)
                painter.drawText(self.rect(),Qt.AlignmentFlag.AlignCenter,self.message)
                return
            scale,x,y=self.geometry_map()
            display_paint(painter,self.slide,QRectF(x,y,self.slide.width*scale,self.slide.height*scale))
            if not self.editable:
                return
            painter.save()
            try:
                painter.translate(x,y)
                painter.scale(scale,scale)
                painter.setRenderHint(QPainter.RenderHint.Antialiasing)
                if self.preview:
                    paint_object(painter,self.slide,self.preview)
                obj=self.object()
                if obj:
                    pen=QPen(QColor("#2585e9"),1.4/scale,Qt.PenStyle.DashLine)
                    painter.setPen(pen)
                    painter.setBrush(Qt.BrushStyle.NoBrush)
                    if obj.connector:
                        a,b=endpoints(self.slide,obj)
                        painter.save()
                        try:
                            painter.setClipPath(connector_clip(self.slide),Qt.ClipOperation.IntersectClip)
                            painter.drawPath(connector_path(self.slide,obj))
                        finally:
                            painter.restore()
                        handles=(a,b)
                    else:
                        painter.drawPath(mapped_path(obj))
                        handles=(transform(obj).map(QPointF(obj.x+obj.w,obj.y+obj.h)),)
                    painter.setBrush(QColor("#ffffff"))
                    for p in handles:
                        painter.drawRect(QRectF(p.x()-4/scale,p.y()-4/scale,8/scale,8/scale))
            finally:
                painter.restore()
        finally:
            painter.end()
    def create(self,p,q):
        obj=Element(kind=self.tool,**self.defaults)
        if obj.connector:
            tol=12/self.geometry_map()[0]
            obj.start,obj.start_angle,p=snap(self.slide,p,tol)
            obj.end,obj.end_angle,q=snap(self.slide,q,tol)
            obj.x,obj.y=p.x(),p.y()
            obj.w,obj.h=q.x()-p.x(),q.y()-p.y()
        else:
            obj.x,obj.y=min(p.x(),q.x()),min(p.y(),q.y())
            obj.w,obj.h=max(12,abs(q.x()-p.x())),max(12,abs(q.y()-p.y()))
            if obj.kind in ("square","rounded_square","disk"):
                obj.w=obj.h=max(obj.w,obj.h)
            if obj.kind=="text":
                obj.fill="none"
                obj.width=0
        return obj
    def mousePressEvent(self,event):
        if event.button()!=Qt.MouseButton.LeftButton:
            return
        self.setFocus()
        if not self.slide:
            return
        p=self.point(event.position())
        if not self.editable:
            obj=self.hit(p)
            if obj and obj.link:
                self.hyperlink.emit(obj.link)
            return
        if self.tool!="select":
            self.drag=("create",p,None)
            self.preview=self.create(p,p)
            self.update()
            return
        obj=self.object()
        tol=10/self.geometry_map()[0]
        if obj:
            handles=endpoints(self.slide,obj) if obj.connector else [transform(obj).map(QPointF(obj.x+obj.w,obj.y+obj.h))]
            for i,handle in enumerate(handles):
                if math.hypot(p.x()-handle.x(),p.y()-handle.y())<=tol:
                    self.drag_committed=False
                    self.drag=("endpoint" if obj.connector else "resize",p,(obj,i))
                    return
        obj=self.hit(p)
        self.choose(obj.id if obj else "")
        if obj and not obj.connector:
            self.drag_committed=False
            self.drag=("move",p,(obj,obj.x,obj.y))
    def mouseMoveEvent(self,event):
        if not self.drag:
            return
        p=self.point(event.position())
        mode,start,data=self.drag
        if mode!="create" and not self.drag_committed:
            if math.hypot(p.x()-start.x(),p.y()-start.y())<1:
                return
            self.checkpoint.emit()
            self.drag_committed=True
        if mode=="create":
            self.preview=self.create(start,p)
        elif mode=="move":
            obj,x,y=data
            obj.x=x+p.x()-start.x()
            obj.y=y+p.y()-start.y()
        elif mode=="resize":
            obj,_=data
            inverse,ok=transform(obj).inverted()
            if ok:
                local=inverse.map(p)
                obj.w=max(12,local.x()-obj.x)
                obj.h=max(12,local.y()-obj.y)
                if obj.kind in ("square","rounded_square","disk"):
                    obj.w=obj.h=max(obj.w,obj.h)
        elif mode=="endpoint":
            obj,which=data
            a,b=endpoints(self.slide,obj)
            ref,angle,p=snap(self.slide,p,12/self.geometry_map()[0])
            if which==0:
                obj.start,obj.start_angle=ref,angle
                a=p
            else:
                obj.end,obj.end_angle=ref,angle
                b=p
            obj.x,obj.y=a.x(),a.y()
            obj.w,obj.h=b.x()-a.x(),b.y()-a.y()
        self.update()
    def mouseReleaseEvent(self,event):
        if not self.drag:
            return
        mode,start,data=self.drag
        if mode=="create":
            p=self.point(event.position())
            obj=self.create(start,p)
            if len(self.slide.objects)<500:
                if not obj.connector and abs(p.x()-start.x())+abs(p.y()-start.y())<8:
                    obj.w,obj.h=(180,100) if obj.kind not in ("square","rounded_square","disk") else (100,100)
                self.checkpoint.emit()
                self.slide.objects.append(obj)
                self.choose(obj.id)
                self.tool="select"
                if obj.kind=="text":
                    self.edit_text.emit(obj.id)
        self.preview=None
        self.drag=None
        self.changed.emit()
        self.update()
    def mouseDoubleClickEvent(self,event):
        if self.editable:
            obj=self.hit(self.point(event.position()))
            if obj and not obj.connector and obj.kind!="image":
                self.edit_text.emit(obj.id)
    def wheelEvent(self,event):
        if not self.editable and event.angleDelta().y():
            self.stepped.emit(-1 if event.angleDelta().y()>0 else 1)
            event.accept()
        else:
            super().wheelEvent(event)
    def keyPressEvent(self,event):
        if not self.editable:
            key=event.key()
            if key==Qt.Key.Key_Escape:
                self.escaped.emit()
                return
            if key in (Qt.Key.Key_Right,Qt.Key.Key_Down,Qt.Key.Key_Space,Qt.Key.Key_PageDown):
                self.stepped.emit(1)
                return
            if key in (Qt.Key.Key_Left,Qt.Key.Key_Up,Qt.Key.Key_PageUp):
                self.stepped.emit(-1)
                return
        super().keyPressEvent(event)
