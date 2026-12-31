import math
import random
import importlib.util
import logging
import sys
from pathlib import Path
from collections import deque
from functools import lru_cache
from statistics import median
from PyQt6.QtCore import QPointF,QRectF,Qt
from PyQt6.QtGui import (
    QBrush,QColor,QLinearGradient,QPainter,QPainterPath,QPen,QPolygonF,
    QRadialGradient,
)
DAY_SECONDS=600.0
SUNSET_SECONDS=90.0
NIGHT_SECONDS=300.0
SUNRISE_SECONDS=90.0
CYCLE_SECONDS=DAY_SECONDS + SUNSET_SECONDS + NIGHT_SECONDS + SUNRISE_SECONDS
MIN_KMH=90.0
MAX_KMH=170.0
OVERTAKE_DECELERATION=2.5
TRUCK_MAX_KMH=90.0
TRUCK_MAX_MPS=TRUCK_MAX_KMH / 3.6
CAMERA_HEIGHT=1.65
LANE_WIDTH=3.6
MEDIAN=1.2
ROAD_EDGE=MEDIAN + 2 * LANE_WIDTH
SHOULDER=ROAD_EDGE + 1.5
CAMERA_LANE=MEDIAN + LANE_WIDTH * 1.5
FAR=600.0
INNER=MEDIAN + LANE_WIDTH / 2
CHANGE_SECONDS=2.8
EGO_LENGTH=4.6
POLICE_ID=10**12
POLICE_INTERVAL=600.
POLICE_SPEED=190./3.6
EXIT_LENGTH=390.
def exit_offset(world,site):
    d=clamp(world-site,0.,EXIT_LENGTH)
    return 3.6*smooth(d/90.)+95.*(max(0.,d-90.)/300.)**1.55
def clamp(value,low=0.0,high=1.0):
    return min(high,max(low,value))
def smooth(value):
    value=clamp(value)
    return value * value * (3 - 2 * value)
def mix(a,b,amount):
    amount=clamp(amount)
    if len(a)==len(b)==3:
        return (round(a[0]+(b[0]-a[0])*amount),
                round(a[1]+(b[1]-a[1])*amount),
                round(a[2]+(b[2]-a[2])*amount))
    return tuple(round(x + (y - x) * amount) for x,y in zip(a,b))
DRIVE_LIGHTS={"morning":(.83,.35,.18,.16), "midday":(1.,0.,.50,.55),
                "sunset":(.44,.85,.86,.055), "night":(0.,0.,.50,-.2)}
def road_light(seconds):
    t=seconds % CYCLE_SECONDS
    if t < DAY_SECONDS:
        p=t / DAY_SECONDS
        return 1.0,0.0,.12 + .76 * p,.08 + .52 * math.sin(math.pi * p)
    t -= DAY_SECONDS
    if t < SUNSET_SECONDS:
        p=t / SUNSET_SECONDS
        return 1 - smooth(p),math.sin(math.pi * p),.88,.08 - .15 * p
    t -= SUNSET_SECONDS
    if t < NIGHT_SECONDS:
        return 0.0,0.0,.88,-.1
    p=(t - NIGHT_SECONDS) / SUNRISE_SECONDS
    return smooth(p),math.sin(math.pi * p),.12,-.07 + .15 * p
def sun_position(view,sun_x,sun_y):
    return QPointF(sun_x*view.width,view.height*(.43-.65*sun_y))
def road_segment(distance):
    phase=distance % 4000.
    if phase < 1700:
        return 0.,0.,1700.-phase
    if phase < 2000:
        t=(phase-1700.)/300.
        return 70*t**3*(10-15*t+6*t*t),7*t*t*(1-t)**2,0.
    if phase < 3700:
        return 70.,0.,3700.-phase
    t=(phase-3700.)/300.
    return 70*(1-t**3*(10-15*t+6*t*t)),-7*t*t*(1-t)**2,0.
def road_center(distance):
    return road_segment(distance)[0]
def road_tangent(distance):
    return road_segment(distance)[1]
def straight_remaining(distance):
    return road_segment(distance)[2]
class RoadProjection:
    def __init__(self,width,height,distance,camera_lane=CAMERA_LANE):
        self.width=width
        self.height=height
        self.distance=distance
        self.camera_lateral=camera_lane
        self._depth_cache={}
        self.horizon=height * .43
        self.focal=height * .77
        self.center=road_center(distance)
        self.tangent=road_tangent(distance)
        self.near=max(.9,self.focal * CAMERA_HEIGHT / (height - self.horizon) * .85)
    def _depth_terms(self,depth):
        scale=self.scale(depth)
        curve=road_center(self.distance+depth)-self.center-self.tangent*depth
        return scale,curve,0.
    def point(self,lateral,depth,elevation=0.0):
        terms=self._depth_cache.get(depth)
        if terms is None:
            terms=self._depth_terms(depth)
            self._depth_cache[depth]=terms
        scale,curve,bend=terms
        return QPointF(self.width/2+(curve+lateral-self.camera_lateral)*scale,
                       self.horizon+(CAMERA_HEIGHT-elevation)*scale+bend)
    def scale(self,depth):
        return self.focal / max(.05,depth)
@lru_cache(maxsize=32)
def roadside(index):
    rng=random.Random((index * 73856093) ^ 483671)
    return (rng.uniform(13,30),rng.uniform(13,30),
            rng.uniform(5,11),rng.uniform(5,11),
            rng.randrange(3),rng.randrange(3))
@lru_cache(maxsize=128)
def car_style(lane,index):
    rng=random.Random(index * 83492791 + lane * 19349663)
    return rng.choice(((91,104,116),(32,64,116),(128,34,41),(46,52,61),
                       (142,144,146),(40,84,54),(126,103,43),(134,72,37),
                       (84,53,112),(30,99,104),(91,29,53),(97,81,69),
                       (56,68,85),(64,78,40),(107,99,112),(39,44,52),
                       (112,61,73),(66,101,123),(94,64,40),(75,84,87)))
AMBULANCE_LENGTH=6.0
def emergency_on_duty(index):
    return (index+index//10)%10==0
def ambulance_lights(index):
    return emergency_on_duty(index)
def police_livery(culture=None):
    if culture is None:
        from i18n import i18n_culture
        culture=i18n_culture()
    white=(239,242,245)
    if culture in ("fr","de"):
        blue=(27,77,166) if culture=="fr" else (28,92,180)
        return white,((-.48,.55,.96,.13,blue),(-.48,.20,.96,.045,blue))
    if culture=="it":
        return (45,119,190),((-.48,.55,.96,.145,white),(-.48,.20,.96,.045,white))
    if culture=="es":
        red,yellow=(202,30,40),(249,197,36)
        return (25,43,78),((-.48,.55,.96,.045,red),
                            (-.48,.505,.96,.080,yellow),
                            (-.48,.425,.96,.045,red))
    blue,yellow=(29,78,180),(245,224,43)
    patches=tuple((-.48+col*.16,.55-row*.085,.16,.085,
                   blue if (col+row)%2==0 else yellow)
                  for row in range(2) for col in range(6))
    return white,patches
def rescue_livery(kind):
    white=(248,248,247)
    red=(203,32,39)
    if kind=="ambulance":
        return white,((-.055,.54,.11,.29,red),(-.145,.43,.29,.085,red))
    return (195,41,38),((-.48,.55,.18,.17,white),(.30,.55,.18,.17,white),
                         (-.46,.25,.10,.045,white),(.36,.25,.10,.045,white))
def vehicle_sprite(painter,x,y,scale,kind,index,day,haze,fog,*,rear=True,ego=False,ego_color=None,light_mode=None,flashing=False,clock=0.,braking=False,indicator=None):
    large=kind in ("truck","bus","delivery","ambulance","fire")
    width=2.48 if large else 1.82
    ht={"truck":3.75,"bus":3.2,"delivery":2.6,"ambulance":2.55,"fire":3.2}.get(kind,1.4)
    w=scale*width;h=scale*ht
    if w<.2 or h<.2:return
    markings=()
    if kind=="police":
        base,markings=police_livery()
    elif kind in ("ambulance","fire"):
        base,markings=rescue_livery(kind)
    else:
        base=(ego_color or (224,68,155)) if ego else {"delivery":(206,209,211)}.get(kind,car_style(0,index))
    def shade(c):return mix(mix((25,29,37),c,max(.45,day) if ego else day),haze,fog)
    body=shade(base);glass=shade((55,83,99));dark=shade((29,33,39));white=shade((232,233,229))
    def rect(l,t,ww,hh,color):
        painter.fillRect(QRectF(x+w*l,y-h*t,w*ww,h*hh),QColor(*color))
    painter.save()
    try:
        painter.setPen(Qt.PenStyle.NoPen)
        if large:
            rect(-.5,1.,1.,.94,white if kind=="truck" and rear else body)
            if kind!="truck" or not rear:rect(-.39,.87,.78,.29,glass)
            else:rect(-.012,.98,.024,.82,dark)
        else:
            rect(-.50,.57,1.,.57,body);rect(-.37,1.,.74,.43,body);rect(-.30,.90,.60,.30,glass)
            if w>=3:
                rect(-.64,.61,.16,.10,dark);rect(.48,.61,.16,.10,dark)
        for l,t,ww,hh,color in markings:
            rect(l,t,ww,hh,shade(color))
        if ego and light_mode=="side" and int(clock*2.7)%2==0:indicator="both"
        for side in (-1,1):
            tone=(255,169,26) if indicator in (side,"both") else (245,36,28) if braking and rear else (155,33,32) if rear else (241,229,199)
            if ego and light_mode=="off" and not braking and indicator not in (side,"both"):
                tone=(76,29,30) if rear else (104,105,107)
            elif ego and light_mode in ("side","low","high") and not braking and indicator not in (side,"both"):
                tone=(247,56,48) if rear else (255,246,218)
            rect(side*.33-.10,.35 if not large else .20,.20,.10,shade(tone))
        if kind in ("police","ambulance","fire"):
            rect(-.28,1.12,.56,.14,dark)
            for k,flash in zip((-1,1),police_flash(clock)):
                c=QPointF(x+k*w*.15,y-h*1.05)
                on=flashing and flash
                tone=(243,44,37) if kind=="fire" else (45,146,255)
                if on:
                    radius=max(1.,min(19.,w*.28))
                    glow=QRadialGradient(c,radius);glow.setColorAt(0,QColor(*tone,170));glow.setColorAt(1,QColor(*tone,0))
                    painter.setBrush(QBrush(glow));painter.drawEllipse(c,radius,radius)
                painter.setBrush(QColor(*(tone if on else shade((87,27,30) if kind=="fire" else (31,55,96)))))
                painter.drawEllipse(c,max(.5,w*.10),max(.4,h*.055))
    finally:painter.restore()
def polygon(painter,points,color):
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(color if isinstance(color,QColor) else QColor(*color))
    painter.drawPolygon(QPolygonF(points))
def face_visible(view,points):
    x0,x1=-2,view.width+2
    y0,y1=-2,view.height+2
    return not (all(p.x()<x0 for p in points) or all(p.x()>x1 for p in points)
                or all(p.y()<y0 for p in points) or all(p.y()>y1 for p in points))
def strip(painter,view,start,end,left,right,color):
    points=(view.point(left,start),view.point(right,start),
            view.point(right,end),view.point(left,end))
    if face_visible(view,points):
        polygon(painter,points,color)
def solid_box(painter,view,x0,x1,d0,d1,z0,z1,color):
    if d0+getattr(view,"camera_back",0.) <= .05 or d1 <= d0 or x1 <= x0:
        return
    def point(x,d,z):
        return view.point(x,d,z)
    a,b=point(x0,d0,z0),point(x1,d0,z0)
    c,e=point(x0,d0,z1),point(x1,d0,z1)
    f,g=point(x0,d1,z0),point(x1,d1,z0)
    h,i=point(x0,d1,z1),point(x1,d1,z1)
    shade=mix(color,(12,18,24),.23)
    if (a.x()+b.x())/2 >= view.width/2:
        polygon(painter,(f,a,c,h),shade)
    else:
        polygon(painter,(b,g,i,e),shade)
    if (h.y()+i.y()) < (c.y()+e.y()):
        polygon(painter,(c,e,i,h),mix(color,(235,235,230),.18))
    if (f.y()+g.y()) > (a.y()+b.y()):
        polygon(painter,(a,f,g,b),mix(color,(12,18,24),.32))
    polygon(painter,(a,b,e,c),color)
def vehicle_lamps(painter,view,x,depth,width,height,rear,day,fog):
    s=view.scale(depth)
    color=(199,36,32) if rear else (214,203,177)
    for side in (-1,1):
        p=view.point(x+side*width*.38,depth,height)
        w,h=max(.7,s*width*.22),max(.65,s*.13)
        if day < .8:
            radius=clamp(s*.24,.65,7.)
            glow=QRadialGradient(p,radius)
            glow.setColorAt(0,QColor(*color,round(70*(1-day)*(1-fog))))
            glow.setColorAt(1,QColor(*color,0))
            painter.setBrush(QBrush(glow))
            painter.setPen(Qt.PenStyle.NoPen)
            painter.drawEllipse(p,radius,radius*.65)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(21,24,29))
        painter.drawRoundedRect(QRectF(p.x()-w*.55,p.y()-h*.65,w*1.1,h*1.3),.6,.6)
        painter.setBrush(QColor(*color))
        painter.drawRoundedRect(QRectF(p.x()-w/2,p.y()-h/2,w,h),.5,.5)
def small_lamp(painter,point,scale,color,day,fog,size=.16):
    strength=clamp((.85-day)/.85)*(1-clamp(fog)*.84)
    if strength<=0:
        return
    radius=clamp(scale*size,.65,6.)
    glow=QRadialGradient(point,radius*2.7)
    glow.setColorAt(0,QColor(*color,round(155*strength)))
    glow.setColorAt(1,QColor(*color,0))
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(QBrush(glow))
    painter.drawEllipse(point,radius*2.7,radius*1.7)
    painter.setBrush(QColor(*color,round(255*strength)))
    painter.drawEllipse(point,radius,radius*.7)
def clip_vehicle_face(points,near=.25):
    if all(p[2]>=near for p in points):
        return points
    if all(p[2]<near for p in points):
        return []
    out=[]
    prev=points[-1]
    for cur in points:
        if (prev[2]>=near)!=(cur[2]>=near):
            t=(near-prev[2])/(cur[2]-prev[2])
            out.append((prev[0]+t*(cur[0]-prev[0]),
                        prev[1]+t*(cur[1]-prev[1]),near))
        if cur[2]>=near:
            out.append(cur)
        prev=cur
    return out
class RigidVehicleProjection:
    """One local 3D frame for all parts of a vehicle.

    The road curves under the tires, but the body is not warped by
    projecting its individual corners along different road tangents.
    """
    def __init__(self,view,lateral,depth):
        self.view=view
        self.width=view.width
        self.height=view.height
        self.lateral=lateral
        depth=max(1.,depth)
        self.depth=depth
        def road_point(d):
            p=view.point(lateral,d)
            scale=view.scale(d)
            return ((p.x()-view.width/2)/scale,
                    (view.horizon-p.y())/scale,d)
        self.origin=road_point(depth)
        a,b=road_point(max(.25,depth-.5)),road_point(depth+.5)
        direction=tuple(y-x for x,y in zip(a,b))
        norm=math.sqrt(sum(v*v for v in direction))
        self.forward=tuple(v/norm for v in direction)
        dx,dy,dz=self.forward
        norm=math.hypot(dx,dz)
        self.right=(dz/norm,0.,-dx/norm)
        rx,_,rz=self.right
        self.up=(dy*rz,dz*rx-dx*rz,-dy*rx)
    def coordinates(self,x,d,z):
        lateral=x-self.lateral
        along=d-self.depth
        ox,oy,oz=self.origin
        rx,ry,rz=self.right
        fx,fy,fz=self.forward
        ux,uy,uz=self.up
        return (ox+lateral*rx+along*fx+z*ux,
                oy+lateral*ry+along*fy+z*uy,
                oz+lateral*rz+along*fz+z*uz)
    def project_camera(self,point):
        a,b,c=point
        scale=self.view.focal/max(.25,c)
        return QPointF(self.width/2+a*scale,self.view.horizon-b*scale)
    def point(self,x,d,z=0):
        return self.project_camera(self.coordinates(x,d,z))
    def scale(self,d):
        return self.view.focal/max(.15,self.coordinates(self.lateral,d,0)[2])
    def box(self,painter,x0,x1,d0,d1,z0,z1,color):
        corners=[(x,d,z) for z in (z0,z1) for d in (d0,d1) for x in (x0,x1)]
        coords=[self.coordinates(*point) for point in corners]
        if all(point[2]<.25 for point in coords):
            return
        faces=[
            ((0,1,5,4),tuple(-v for v in self.forward),color),
            ((2,6,7,3),self.forward,mix(color,(22,26,30),.18)),
            ((0,4,6,2),tuple(-v for v in self.right),mix(color,(12,18,24),.23)),
            ((1,3,7,5),self.right,mix(color,(12,18,24),.17)),
            ((4,5,7,6),self.up,mix(color,(235,235,230),.18)),
            ((0,2,3,1),tuple(-v for v in self.up),mix(color,(12,18,24),.4)),
        ]
        visible=[]
        for indices,normal,shade in faces:
            center=tuple(sum(coords[i][axis] for i in indices)/4 for axis in range(3))
            if sum(n*-v for n,v in zip(normal,center))>0:
                clipped=clip_vehicle_face([coords[i] for i in indices])
                if len(clipped)>=3:
                    visible.append((center[2],clipped,shade))
        for _,face,shade in sorted(visible,key=lambda item:-item[0]):
            polygon(painter,[self.project_camera(pt) for pt in face],shade)
    def wheel(self,painter,x,d,z,side,color,radius=.50,track=1.04,half_width=.19):
        projected_radius=self.scale(d)*radius
        if projected_radius<.55:
            return
        segments=12 if projected_radius>=9 else 8 if projected_radius>=4 else 6
        center=x+side*track
        bevel=radius*.86
        detailed=projected_radius>=4
        rims=([(center-half_width,bevel),(center-half_width*.74,radius),
               (center+half_width*.74,radius),(center+half_width,bevel)] if detailed
              else [(center-half_width,radius),(center+half_width,radius)])
        faces=[]
        def at(ax,r,i):
            angle=2*math.pi*i/segments
            return (ax,d+r*math.cos(angle),z+r*math.sin(angle))
        def add(vertices,n,tone):
            coords=[self.coordinates(*p) for p in vertices]
            if all(p[2]<.25 for p in coords):
                return
            midpoint=tuple(sum(p[i] for p in coords)/len(coords) for i in range(3))
            normal=tuple(n[0]*self.right[i]+n[1]*self.forward[i]+n[2]*self.up[i] for i in range(3))
            if sum(-a*b for a,b in zip(midpoint,normal))<=0:
                return
            clipped=clip_vehicle_face(coords)
            if len(clipped)>=3:
                faces.append((midpoint[2],[self.project_camera(pt) for pt in clipped],color(tone)))
        for j,((ax,r),(bx,r2)) in enumerate(zip(rims,rims[1:])):
            for i in range(segments):
                angle=2*math.pi*(i+.5)/segments
                tone=mix((15,18,23),(59,64,69),.23+.40*max(0.,math.sin(angle)))
                add([at(ax,r,i),at(bx,r2,i),at(bx,r2,i+1),at(ax,r,i+1)],
                    ((-.45,0.,.45)[j] if detailed else 0.,math.cos(angle),math.sin(angle)),tone)
        for ax,sign in ((rims[0][0],-1),(rims[-1][0],1)):
            add([at(ax,bevel if detailed else radius,i) for i in range(segments)],(sign,0,0),(24,27,31))
            if projected_radius<1.6:
                continue
            add([at(ax+sign*.012,radius*.60,i) for i in range(segments)],(sign,0,0),(125,132,138))
            if detailed:
                add([at(ax+sign*.027,radius*.42,i) for i in range(segments)],(sign,0,0),(66,73,81))
                add([at(ax+sign*.043,radius*.21,i) for i in range(segments)],(sign,0,0),(157,161,166))
        for _,vertices,tone in sorted(faces,key=lambda item:-item[0]):
            polygon(painter,vertices,tone)
def sparse_truck(lane,index,spacing,reach=FAR):
    period=max(2,math.ceil((reach+40)/spacing))
    return (index+lane)%period==0
def truck_fade(view,depth):
    return smooth((depth+19.)/9.5)
def vehicle_visible(view,depth,length,far=FAR):
    return depth+length>min(0.,view.near) and depth<far
def draw_truck_model(painter,view,d,x,lane,day,haze,fog,index=0):
    alpha=truck_fade(view,d)
    if alpha <= 0:
        return
    if alpha >= 1:
        _draw_truck_opaque(painter,view,d,x,lane,day,haze,fog,index)
        return
    painter.save()
    try:
        painter.setOpacity(painter.opacity()*alpha)
        _draw_truck_opaque(painter,view,d,x,lane,day,haze,fog,index)
    finally:
        painter.restore()
def _draw_truck_opaque(painter,view,d,x,lane,day,haze,fog,index=0):
    rear=lane < 2
    if d <= -19.:
        return
    view=RigidVehicleProjection(view,x,d+9.5)
    fog=min(.86,fog)
    def color(value):
        return mix(mix((25,31,40),value,day),haze,fog)
    def box(a,b,w,lo,hi,tone):
        view.box(painter,x-w/2,x+w/2,d+a,d+b,lo,hi,color(tone))
    body=((164,43,37),(34,80,143),(200,201,194),(226,165,42),
          (48,115,78),(83,92,107),(219,109,42),(105,70,122),
          (37,132,142),(232,226,209))[(index*7+lane*3)%10]
    trailer=(211,213,211)
    for offset in ((1.25,2.65,4.05,13.7,15.2,17.8) if rear else
                   (1.2,3.8,5.3,14.95,16.35,17.75)):
        for side in (-1,1):
            view.wheel(painter,x,d+offset,.50,side,color)
    if rear:
        box(15.6,19,2.48,.65,3.65,body)
        box(13.1,18.3,2.12,.46,.88,(53,57,62))
        box(0,14.4,2.54,.87,4.05,trailer)
        box(0,.15,2.57,.35,.65,(72,77,80))
        if d>.25:
            p0,p1=view.point(x,d,.89),view.point(x,d,4.0)
            painter.setPen(QPen(QColor(*color((95,99,102))),max(.65,view.scale(d)*.028)))
            painter.drawLine(p0,p1)
        for side in (-1,1):
            for height in (1.1,3.8):
                box(0,.055,2.45,height,height+.035,(123,128,132))
    else:
        box(4.6,19,2.54,.87,4.05,trailer)
        box(.2,6.1,2.12,.46,.88,(53,57,62))
        box(0,3.4,2.48,.59,3.65,body)
        box(0,.045,2.18,2.06,3.18,(49,76,94))
        box(0,.055,1.58,.87,1.65,(71,78,83))
        for height in (1.03,1.23,1.43):
            box(0,.025,1.49,height,height+.045,(140,146,150))
        box(0,.10,2.46,.35,.58,(102,108,111))
    if d>.25 and view.coordinates(x,d,.65)[2]>.25:
        vehicle_lamps(painter,view,x,d,2.55,.65 if rear else .78,rear,day,fog)
    if day<.85:
        side=-1 if view.origin[0]>0 else 1
        for offset in (1.1,4.2,7.3,10.4,13.4,16.9):
            zz=.78
            local=view.coordinates(x+side*1.31,d+offset,zz)
            if local[2]>.25:
                small_lamp(painter,view.project_camera(local),
                           view.view.focal/local[2],(255,169,46),day,fog,.10)
        for offset,tone in ((.09,(199,36,32) if rear else (214,203,177)),
                            (18.91,(214,203,177) if rear else (199,36,32))):
            local=view.coordinates(x+side*1.27,d+offset,.75)
            if local[2]>.25:
                small_lamp(painter,view.project_camera(local),
                           view.view.focal/local[2],tone,day,fog,.14)
class Traffic:
    """Continuous world-space lanes. A vehicle never changes its own lane."""
    def __init__(self,desert=False,rolling=False,trucks=True):
        self.trucks=bool(trucks)
        self.desert=desert
        self.rolling=rolling
        self.reduced=False
        self.density= "medium"
        self.speed_zone=None
        self.lanes=(((28.,220.,76.),(35.,370.,210.),
                       (-17.,195.,24.),(-29.,230.,92.))
                      if desert or rolling else
                      ((28.,220.,76.),(35.,370.,210.),
                       (-24.,155.,24.),(-29.,190.,92.)))
        self.live=[[],[],[],[]]
        for lane in range(4):
            self.live[lane]=self.seed_lane(lane,0.)
    def spacing(self,lane):
        return self.lanes[lane][1]*{"low":1.75,"medium":1.,"high":.64}[self.density]
    def set_reduced(self,value,position):
        self.set_density("low" if value else "medium",position)
    def set_density(self,value,position):
        if value not in ("low","medium","high"):raise ValueError("Invalid traffic density")
        if value==self.density:return
        self.density=value
        self.reduced=value=="low"
        if self.reduced:
            for lane,cars in enumerate(self.live):
                here=position if lane<2 else -position
                self.live[lane]=[car for car in cars if abs(car[0]-here)<=FAR+200
                                 or car[2]>10 or car[3]%2==0]
    def seed_lane(self,lane,position):
        _,_,phase=self.lanes[lane]
        spacing=self.spacing(lane)
        if lane>=2:
            phase=-phase
        origin=math.floor((position-phase)/spacing)
        return [(phase+i*spacing,abs(self.cruise_speed(lane,i)),
                 self.length(lane,i),i) for i in range(origin-10,origin+11)]
    def advance(self,dt,position,ego_speed,occupied,extra=None):
        extra=extra or {}
        if dt<=0:
            return
        for lane in range(4):
            spacing=self.spacing(lane)
            here=position if lane<2 else -position
            cars=self.live[lane]
            if not cars:
                cars=self.seed_lane(lane,here)
            while cars[0][0]>here-1100:
                x,_,_,i=cars[0]
                cars.insert(0,(x-spacing,abs(self.cruise_speed(lane,i-1)),
                               self.length(lane,i-1),i-1))
            while cars[-1][0]<here+1100:
                x,_,_,i=cars[-1]
                cars.append((x+spacing,abs(self.cruise_speed(lane,i+1)),
                             self.length(lane,i+1),i+1))
            allowed=getattr(self,"lane_seed_allowed",None)
            if allowed is not None:
                cars=[car for car in cars if allowed(lane,car[0])]
            updated=[]
            lead=None
            for x,v,length,i in reversed(cars):
                obstacle=lead
                if lane<2 and lane in occupied and x<here and (lead is None or lead[0]>here):
                    obstacle=(here,ego_speed,EGO_LENGTH,-1)
                for other in extra.get(lane,()):
                    if x < other[0] and (obstacle is None or other[0]<obstacle[0]):
                        obstacle=other
                target=abs(self.cruise_speed(lane,i))
                direction=1 if lane<2 else -1
                if self.speed_zone is not None:
                    target=min(target,self.speed_zone(direction*x,direction)/3.6)
                if length>10 or length==AMBULANCE_LENGTH:
                    target=min(target,TRUCK_MAX_MPS)
                    v=min(v,TRUCK_MAX_MPS)
                if obstacle:
                    gap=obstacle[0]-x-(length+obstacle[2])/2
                    target=min(target,max(0.,obstacle[1]+(gap-max(14.,v*1.6))/2))
                v=max(0.,v+clamp(target-v,-5*dt,2.5*dt))
                if self.speed_zone is not None:
                    v=min(v,self.speed_zone(direction*(x+v*dt),direction)/3.6)
                if length>10 or length==AMBULANCE_LENGTH:
                    v=min(v,TRUCK_MAX_MPS)
                nx=x+v*dt
                if obstacle:
                    nx=min(nx,max(x,obstacle[0]-(length+obstacle[2])/2-8.))
                actual=max(0.,(nx-x)/dt)
                if length>10 or length==AMBULANCE_LENGTH:
                    actual=min(actual,TRUCK_MAX_MPS)
                lead=(nx,actual,length,i)
                updated.append(lead)
            self.live[lane]=[car for car in reversed(updated) if abs(car[0]-here)<1500]
    def length(self,lane,index):
        if self.rolling and lane in (0,2) and (index+lane*3)%13==4:
            return AMBULANCE_LENGTH
        if self.trucks and lane in (0,2) and sparse_truck(lane,index,self.lanes[lane][1]):
            period=max(2,math.ceil((FAR+40)/self.lanes[lane][1]))
            return 19.0 if ((index+lane)//period)%2==0 else 12.0
        return 4.6
    def cruise_speed(self,lane,index):
        velocity=self.lanes[lane][0]
        if self.length(lane,index)>10 or self.length(lane,index)==AMBULANCE_LENGTH:
            speed=min(abs(velocity),TRUCK_MAX_MPS-(index%3)*.65)
            return math.copysign(speed,velocity)
        return velocity
    def vehicles(self,lane,position,seconds,reach=FAR):
        direction=1 if lane<2 else -1
        for x,speed,length,index in self.live[lane]:
            world=direction*x
            if abs(world-position)<=reach:
                yield world,direction*speed,length,index
    def neighbours(self,lane,position,seconds):
        front=rear=None
        for car in self.vehicles(lane,position,seconds,750):
            if car[0] >= position and (front is None or car[0] < front[0]):
                front=car
            if car[0] < position and (rear is None or car[0] > rear[0]):
                rear=car
        return front,rear
    @staticmethod
    def nose_gap(car,position):
        return car[0] - position - (car[2] + EGO_LENGTH) / 2
    def safe_lane(self,lane,position,seconds,speed):
        front,rear=self.neighbours(lane,position,seconds)
        if front:
            gap=self.nose_gap(front,position)
            if gap < max(24.,speed * 1.6) + max(0.,speed + 5 - front[1]) * CHANGE_SECONDS:
                return False
        if rear:
            gap=position - rear[0] - (rear[2] + EGO_LENGTH) / 2
            if gap < max(24.,rear[1] * 1.6) + max(0.,rear[1] - max(0.,speed - 9)) * CHANGE_SECONDS:
                return False
        return True
def police_flash(seconds):
    phase=seconds%0.48
    return (phase<.075 or .12<=phase<.195,
            .24<=phase<.315 or .36<=phase<.435)
class PoliceTraffic(Traffic):
    """One emergency vehicle in the ordinary traffic collision model."""
    def __init__(self,desert=False,rolling=False):
        super().__init__(desert,rolling,trucks=True)
        self.clock=0.
        self.next_police=POLICE_INTERVAL
        self.police=None
        self.police_count=0
        self.exit_sites=None
        self.exit_cars=[]
        self.used_exits=set()
    def exit_records(self):
        for car in self.exit_cars:
            if car["x"]-car["site"]<90.:
                yield car["x"],car["v"],EGO_LENGTH,car["index"]
    def advance_exits(self,dt,position,ego_speed,occupied):
        for car in self.exit_cars:
            x,v=car["x"],car["v"]
            target=18.
            boundary=float("inf")
            if x-car["site"]<90.:
                leaders=list(self.live[0])
                if 0 in occupied:
                    leaders.append((position,ego_speed,EGO_LENGTH,-1))
                if 0 in self.police_lanes():
                    leaders.append(self.police_record())
                head=min((c for c in leaders if c[0]>=x),
                         key=lambda c:c[0],default=None)
                if head:
                    gap=self.nose_gap(head,x)
                    target=min(target,max(0.,head[1]+(gap-max(14.,v*1.35))/2))
                    boundary=head[0]-(head[2]+EGO_LENGTH)/2-8.
            v=max(0.,v+clamp(target-v,-2.2*dt,1.8*dt))
            nx=min(x+v*dt,max(x,boundary))
            car["x"],car["v"]=nx,(nx-x)/dt
        self.exit_cars=[car for car in self.exit_cars
                        if car["x"]-car["site"]<EXIT_LENGTH]
        self.used_exits={site for site in self.used_exits if site>=position-1800.}
    def choose_exit(self,position):
        if not self.exit_sites:
            return
        for site in self.exit_sites(position,FAR+100):
            if site in self.used_exits:
                continue
            for car in self.live[0][1:-1]:
                if car[2]<10 and car[2]!=AMBULANCE_LENGTH and site<=car[0]<=site+12. and (car[3]+int(site)//100)%3!=0:
                    self.used_exits.add(site)
                    self.live[0].remove(car)
                    self.exit_cars.append(dict(x=car[0],v=car[1],site=site,index=car[3]))
                    break
    def police_lanes(self):
        p=self.police
        if p is None or p.get("service_site") is not None:
            return ()
        return (p["lane"],p["to"]) if p["lane"]!=p["to"] else (p["lane"],)
    def police_motion(self):
        p=self.police
        if p is None:
            return 0.
        return p["lane"]+(p["to"]-p["lane"])*smooth(p["elapsed"]/CHANGE_SECONDS)
    def police_record(self):
        p=self.police
        return (p["x"],p["v"],EGO_LENGTH,POLICE_ID) if p else None
    def traffic_gaps(self,lane,x,position,ego_speed,occupied):
        candidates=list(self.live[lane])
        if lane==0:
            candidates.extend(self.exit_records())
        if lane in occupied:
            candidates.append((position,ego_speed,EGO_LENGTH,-1))
        front=min((car for car in candidates if car[0]>=x),
                  key=lambda car:car[0],default=None)
        rear=max((car for car in candidates if car[0]<x),
                 key=lambda car:car[0],default=None)
        return front,rear
    def merge_clear(self,lane,x,speed,position,ego_speed,occupied):
        front,rear=self.traffic_gaps(lane,x,position,ego_speed,occupied)
        if front and self.nose_gap(front,x)<max(20.,speed*1.35)+max(0.,speed+4-front[1])*CHANGE_SECONDS:
            return False
        if rear and x-rear[0]-(rear[2]+EGO_LENGTH)/2<max(20.,rear[1]*1.35)+max(0.,rear[1]-speed+5)*CHANGE_SECONDS:
            return False
        return True
    def spawn_police(self,position,ego_speed,occupied):
        active=self.police_count%10==9
        speed=min(POLICE_SPEED if active else 130./3.6,max(33.,ego_speed+6.))
        for distance in (350.,420.,490.,560.,630.,700.):
            x=position-distance
            speed_here=min(speed,self.speed_zone(x,1)/3.6) if self.speed_zone is not None else speed
            for lane in (1,0):
                if self.merge_clear(lane,x,speed_here,position,ego_speed,occupied):
                    self.police=dict(x=x,v=speed_here,lane=lane,to=lane,elapsed=0.,cooldown=0.,lights=active)
                    self.police_count+=1
                    self.next_police=self.clock+POLICE_INTERVAL
                    return
    def advance_police(self,dt,position,ego_speed,occupied):
        p=self.police
        if p is None:
            return
        x,v=p["x"],p["v"]
        lane=p["lane"]
        escort=p.get("escort",False)
        site=p.get("escort_site")
        if p.get("service_site") is not None:
            stop=p["service_site"]+205.
            target=min(15.,math.sqrt(max(0.,6.*(stop-x))))
            speed=max(0.,v+clamp(target-v,-5.*dt,3.*dt))
            p["x"]=min(stop,x+speed*dt)
            p["v"]=(p["x"]-x)/dt
            if p.get("released") and position>p["x"]+FAR:
                self.police=None
            return
        if escort and site is not None and lane==p["to"]==0 and site<=x<=site+24.:
            p["service_site"]=site
            return
        front,_=self.traffic_gaps(lane,x,position,ego_speed,occupied)
        gap=self.nose_gap(front,x) if front else float("inf")
        target=(min(POLICE_SPEED,max(100./3.6,ego_speed+2.)) if escort else POLICE_SPEED if p.get("lights",True) else 130./3.6)
        if escort and site is not None and 0.<site-x<500.:
            target=min(target,90./3.6)
        if self.speed_zone is not None:
            target=min(target,self.speed_zone(x,1)/3.6)
        straight=straight_remaining(x)
        if straight<=0:
            target=min(target,135./3.6)
        p["cooldown"]=max(0.,p["cooldown"]-dt)
        if lane==p["to"] and p["cooldown"]<=0 and straight>POLICE_SPEED*(CHANGE_SECONDS+.6):
            other=1-lane
            other_front,_=self.traffic_gaps(other,x,position,ego_speed,occupied)
            other_gap=self.nose_gap(other_front,x) if other_front else float("inf")
            want=(lane==0 and (other_gap>v*3.5 or other_gap>gap+30.)) or (
                gap<max(90.,v*4.) and other_gap>gap+55.)
            if escort:want=lane==1
            if want and self.merge_clear(other,x,v,position,ego_speed,occupied):
                p["to"]=other
                p["elapsed"]=0.
        boundary=float("inf")
        for active_lane in self.police_lanes():
            head,_=self.traffic_gaps(active_lane,x,position,ego_speed,occupied)
            if head:
                gap=self.nose_gap(head,x)
                target=min(target,max(0.,head[1]+(gap-max(16.,v*1.4))/2))
                boundary=min(boundary,head[0]-(head[2]+EGO_LENGTH)/2-8.)
        v=max(0.,v+clamp(target-v,-6.*dt,3.8*dt))
        if self.speed_zone is not None:
            v=min(v,self.speed_zone(x+v*dt,1)/3.6)
        nx=min(x+v*dt,max(x,boundary))
        p["x"],p["v"]=nx,(nx-x)/dt
        if lane!=p["to"]:
            p["elapsed"]+=dt
            if p["elapsed"]>=CHANGE_SECONDS:
                p["lane"]=p["to"]
                p["elapsed"]=0.
                p["cooldown"]=2.5
        if not escort and (nx-position>FAR+180. or position-nx>1500.):
            self.police=None
    def advance(self,dt,position,ego_speed,occupied,extra=None):
        if dt<=0:
            return
        self.clock+=dt
        self.advance_exits(dt,position,ego_speed,occupied)
        if self.police is None and self.clock>=self.next_police:
            self.spawn_police(position,ego_speed,occupied)
        previous=self.police_record()
        previous_lanes=self.police_lanes()
        self.advance_police(dt,position,ego_speed,occupied)
        now=self.police_record()
        obstacles=dict(extra or {})
        obstacles[0]=tuple(obstacles.get(0,()))+tuple(self.exit_records())
        if now:
            for lane in set(previous_lanes)|set(self.police_lanes()):
                obstacles[lane]=tuple(obstacles.get(lane,()))+(now,)
        elif previous:
            for lane in previous_lanes:
                obstacles[lane]=tuple(obstacles.get(lane,()))+(previous,)
        super().advance(dt,position,ego_speed,occupied,obstacles)
        self.choose_exit(position)
    def vehicles(self,lane,position,seconds,reach=FAR):
        yield from super().vehicles(lane,position,seconds,reach)
        if lane==0:
            for car in self.exit_records():
                if abs(car[0]-position)<=reach:
                    yield car
        record=self.police_record()
        if record and lane in self.police_lanes() and abs(record[0]-position)<=reach:
            yield record
def aircraft_tracks(seconds):
    for slot,period in enumerate((112.,151.,187.)):
        time=seconds+slot*47.
        cycle=math.floor(time/period)
        phase=time%period/period
        rng=random.Random(6317+slot*1379+cycle*117)
        direction=-1 if (cycle+slot)%2==0 else 1
        x0,x1=(1.18,-.18) if direction<0 else (-.18,1.18)
        y0,y1=rng.uniform(.12,.68),rng.uniform(.12,.68)
        if (cycle+slot)%3==0:
            x0,x1=rng.uniform(.1,.9),rng.uniform(.2,.8)
            y0,y1=-.08,.94
        bow=rng.uniform(-.10,.10)
        def position(t):
            return x0+(x1-x0)*t,y0+(y1-y0)*t+bow*4*t*(1-t)
        yield slot,phase,position
def highway_scenario_helper():
    if "coubicals_driving_highway_drive" in sys.modules:
        return sys.modules["coubicals_driving_highway_drive"]
    if getattr(highway_scenario_helper,"failed",False):
        return None
    try:
        for name,filename in (("coubicals_driving_highway_variants","highway_variants.py"),
                              ("coubicals_driving_highway_drive","highway_drive.py")):
            if name in sys.modules:
                continue
            spec=importlib.util.spec_from_file_location(name,Path(__file__).with_name(filename))
            if spec is None or spec.loader is None:
                raise ImportError("Highway helper not found")
            module=importlib.util.module_from_spec(spec)
            sys.modules[name]=module
            try:
                spec.loader.exec_module(module)
            except Exception:
                sys.modules.pop(name,None)
                raise
        return sys.modules["coubicals_driving_highway_drive"]
    except Exception:
        highway_scenario_helper.failed=True
        logging.getLogger(__name__).warning("Highway scenario helper unavailable")
        return None
class HighwayScene:
    traffic_enabled=True
    def __init__(self):
        self.seconds=0.0
        self.scenario= "midday"
        self.distance=0.0
        self.speed=MIN_KMH
        self.side=1
        self.traffic=Traffic()
        self.lane=0
        self.motion=0.
        self.change_from=self.change_to=0
        self.change_elapsed=0.
        self.lane_look=None
        self.lane_look_clear_since=None
        self.lane_look_seen=False
        self.braking=0.
        self.drive_clock=0.
        self.demand=self.speed
        self.overtake_active=False
        self.overtake_recovering=False
        self.accident_remaining=0.
        self.previous_beat=0.0
        self.last_onset=None
        self.beat_intervals=deque(maxlen=7)
        self.pulse=0.0
        rng=random.Random(418)
        self.stars=[(rng.random(),rng.random(),rng.uniform(.25,.95))
                      for _ in range(90)]
        self.clouds=[(rng.random(),rng.uniform(.07,.28),
                        rng.uniform(.07,.16),rng.uniform(.012,.032))
                       for _ in range(9)]
    @property
    def camera_lane(self):
        return self.side*(CAMERA_LANE-self.motion*LANE_WIDTH)
    @property
    def changing(self):
        return self.change_from != self.change_to
    def cancel_lane_look(self):
        self.lane_look=None
        self.lane_look_clear_since=None
        self.lane_look_seen=False
    def check_lane_change(self,lane,clear):
        if self.lane_look!=lane:
            self.lane_look=lane
            self.lane_look_clear_since=None
        self.lane_look_seen=True
        if not clear:
            self.lane_look_clear_since=None
            return False
        if self.lane_look_clear_since is None:
            self.lane_look_clear_since=self.drive_clock
        return self.drive_clock-self.lane_look_clear_since>=1.-1e-8
    def start_change(self,lane):
        self.cancel_lane_look()
        self.change_from,self.change_to=self.lane,lane
        self.change_elapsed=0.
    def straight_left(self):
        return float("inf") if getattr(self,"mode","")=="desert" else straight_remaining(self.distance)
    def set_overtake(self,enabled):
        if self.accident_remaining>0:
            return
        enabled=bool(enabled)
        if self.overtake_active and not enabled:
            self.overtake_recovering=True
        elif enabled:
            self.overtake_recovering=False
        self.overtake_active=enabled
    def start_accident(self):
        if self.accident_remaining<=0:
            self.accident_remaining=5.
            self.overtake_active=False
            self.overtake_recovering=False
            self.speed=0.
    def reset_after_accident(self):
        side,scenario=self.side,self.scenario
        self.__init__()
        self.side=side
        self.scenario=scenario
    def advance_accident(self,elapsed):
        if self.accident_remaining<=0:
            return False
        self.accident_remaining-=max(0.,elapsed)
        if self.accident_remaining<=1e-8:
            self.reset_after_accident()
        return True
    def draw_accident(self,painter,view):
        if self.accident_remaining<=0:
            return
        helper=highway_scenario_helper()
        tr=helper.rolling_translator() if helper is not None else (lambda key:key)
        w,h=view.width,view.height
        painter.save()
        try:
            painter.fillRect(QRectF(0,0,w,h),QColor(112,12,16,115))
            panel=QRectF(w*.19,h*.30,w*.62,h*.40)
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(30,18,22,225))
            painter.drawRoundedRect(panel,8,8)
            painter.setPen(QPen(QColor(255,178,42),max(2.,h*.006)))
            painter.setBrush(Qt.BrushStyle.NoBrush)
            x,y=w*.5,h*.39
            r=min(w,h)*.07
            painter.drawPolygon(QPolygonF((QPointF(x,y-r*.75),QPointF(x-r,y+r*.8),QPointF(x+r,y+r*.8))))
            painter.drawText(QRectF(x-r,y-r*.15,r*2,r),Qt.AlignmentFlag.AlignCenter,"!")
            painter.setPen(QColor(255,255,255))
            painter.drawText(QRectF(w*.2,h*.48,w*.6,h*.09),Qt.AlignmentFlag.AlignCenter,tr("Accident"))
            painter.drawText(QRectF(w*.2,h*.58,w*.6,h*.09),Qt.AlignmentFlag.AlignCenter,
                             tr("Restart in {seconds} s").format(seconds=math.ceil(self.accident_remaining)))
        finally:
            painter.restore()
    def set_scenario(self,scenario):
        if scenario not in DRIVE_LIGHTS:
            raise ValueError("Invalid driving scenario")
        self.scenario=scenario
    def light(self):
        return DRIVE_LIGHTS[self.scenario]
    def advance(self,elapsed,energy,beat):
        if self.advance_accident(elapsed):
            return
        if not self.traffic_enabled:
            self.advance_cruise(elapsed,energy,beat)
            return
        old_position,old_speed=self.distance,self.speed
        self.speed=self.demand
        self.advance_cruise(elapsed,energy,beat,allow_overtake=False)
        self.demand=self.speed
        self.distance,self.speed=old_position,old_speed
        dt=clamp(elapsed,0.,.12)
        if dt:
            self.drive_clock+=dt
            self.advance_traffic(dt)
    def passing_lane_clear(self,speed,duration):
        front,rear=self.traffic.neighbours(1,self.distance,self.drive_clock)
        if front and self.traffic.nose_gap(front,self.distance) < max(30.,speed*1.6)+max(0.,speed-front[1])*duration:
            return False
        if rear and self.distance-rear[0]-(rear[2]+EGO_LENGTH)/2 < max(25.,rear[1]*1.6)+max(0.,rear[1]-self.speed/3.6)*CHANGE_SECONDS:
            return False
        return True
    def mandatory_speed_limit(self,distance):
        return MAX_KMH
    def anticipated_speed_limit(self,v,fast):
        def limit(position):
            return min(MAX_KMH if fast else self.speed_limit(position),self.mandatory_speed_limit(position))/3.6
        cap=limit(self.distance)
        if fast:return cap
        reach=min(650.,max(30.,v*v/(2*2.2)+v*.9))
        for offset in range(15,math.ceil(reach)+15,15):
            lower=limit(self.distance+offset)
            cap=min(cap,math.sqrt(lower*lower+2*2.2*max(0.,offset-v*.5)))
        return cap
    def longitudinal_speed(self,v,target,dt,urgent=False):
        if dt<=0:return v
        brake=5. if urgent else 2.5
        desired=clamp((target-v)*1.5,-brake,2.5)
        prior=getattr(self,"longitudinal_accel",0.)
        jerk=14. if urgent else 5.
        accel=clamp(prior+clamp(desired-prior,-jerk*dt,jerk*dt),-brake,2.5)
        result=max(0.,v+accel*dt)
        if (target-v)*(target-result)<0.:
            result=max(0.,target)
        self.longitudinal_accel=(result-v)/dt
        return result
    def advance_traffic(self,dt):
        self.lane_look_seen=False
        preparing=getattr(self,"parking_preparing",False)
        fast=self.overtake_active and not getattr(self,"parking_slow",False) and getattr(self,"ticket",None) not in ("escort","fine")
        now=self.drive_clock
        v=self.speed / 3.6
        cap=self.anticipated_speed_limit(v,fast)
        target=cap if fast else min(self.demand/3.6,cap)
        passing_speed=min(cap,MAX_KMH/3.6 if fast else max(135./3.6,v+4.))
        straight=self.straight_left()
        merge_room=MAX_KMH/3.6*(CHANGE_SECONDS+.3)
        occupied_before={self.lane}
        if self.changing:
            occupied_before.update((self.change_from,self.change_to))
        self.traffic.advance(dt,self.distance,v,occupied_before)
        front,_=self.traffic.neighbours(self.lane,self.distance,now)
        gap=self.traffic.nose_gap(front,self.distance) if front else float("inf")
        requested=getattr(self,'overtake_requested',False) and not fast
        following=requested and front and gap < max(95.,v * 4.5) and (passing_speed if fast else target) > front[1] + .5
        manual_control=getattr(self,"manual_lane_control",None)
        mandatory_control=getattr(self,"mandatory_lane_control",None)
        manual=mandatory_control(v,straight) if callable(mandatory_control) else False
        if not manual and callable(manual_control):
            manual=manual_control(v,straight)
        if not self.changing and not manual:
            if self.lane == 0 and following:
                self.braking += dt
                target=min(target,max(min(MIN_KMH/3.6,front[1]),front[1] - min(1.,max(0.,v-front[1]))))
                relative=passing_speed-front[1]
                pass_time=(2*CHANGE_SECONDS + 2. +
                             (gap+front[2]+EGO_LENGTH+35.)/max(2.,relative))
                pass_room=max(2*merge_room,passing_speed*pass_time)
                if (not preparing and self.braking >= .7 and relative>2. and straight>pass_room
                        and self.check_lane_change(1,self.traffic.safe_lane(1,self.distance,now,v)
                                                   and self.passing_lane_clear(passing_speed,pass_time))):
                    self.start_change(1)
                    self.braking=0.
            else:
                self.braking=0.
                if self.lane == 1 and (requested or preparing) and straight > (v*(CHANGE_SECONDS+.8) if preparing else merge_room):
                    f,_=self.traffic.neighbours(0,self.distance,now)
                    if self.check_lane_change(0,self.traffic.safe_lane(0,self.distance,now,v) and
                            (f is None or self.traffic.nose_gap(f,self.distance)>(max(30.,v*1.6) if preparing else max(95.,v*4)))):
                        self.start_change(0)
                        if requested:self.overtake_requested=False
        if not self.lane_look_seen:
            self.cancel_lane_look()
        if not getattr(self,"parking_slow",False) and not self.overtake_recovering and requested and (self.lane == 1 or (self.changing and self.change_to == 1)):
            target=max(target,passing_speed)
        advisory=getattr(self,"manual_lane_speed_target",None)
        if callable(advisory):
            target=advisory(v,straight,target)
        occupied={self.lane}
        if self.changing:
            occupied.update((self.change_from,self.change_to))
        for lane in occupied:
            f,_=self.traffic.neighbours(lane,self.distance,now)
            if f and not fast:
                clearance=self.traffic.nose_gap(f,self.distance)
                target=min(target,max(0.,f[1] + (clearance - max(13.,v * 1.5)) / 2))
        recovering=self.overtake_recovering
        urgent=not fast and gap<max(15.,v*1.1) and target<v
        v=self.longitudinal_speed(v,target,dt,urgent)
        ahead=self.distance+v*dt
        next_cap=min(MAX_KMH if fast else self.speed_limit(ahead),self.mandatory_speed_limit(ahead))/3.6
        new_position=self.distance+v*dt
        safe=True
        next_motion=self.motion
        if self.changing:
            t=smooth((self.change_elapsed+dt)/CHANGE_SECONDS)
            next_motion=self.change_from+(self.change_to-self.change_from)*t
        for lane in occupied:
            f,rear=self.traffic.neighbours(lane,self.distance,now)
            overlaps=abs(lane-next_motion)*LANE_WIDTH<=2.05 or abs(lane-self.motion)*LANE_WIDTH<=2.05
            if fast and overlaps and rear and self.distance-rear[0]<(rear[2]+EGO_LENGTH)/2:
                self.speed=v*3.6
                self.start_accident()
                return
            if f:
                boundary=f[0]-(f[2]+EGO_LENGTH)/2-8.
                if boundary-new_position<max(13.,v*1.5):
                    safe=False
                if fast:
                    contact=f[0]-(f[2]+EGO_LENGTH)/2
                    if overlaps and new_position>=contact:
                        self.distance=max(self.distance,contact)
                        self.speed=v*3.6
                        self.start_accident()
                        return
                else:
                    new_position=min(new_position,max(self.distance,boundary))
            if rear and self.distance-rear[0]-(rear[2]+EGO_LENGTH)/2<8.:
                safe=False
        if recovering and safe and not self.changing and v<=next_cap+1e-6 and abs(v-target)<.15:
            self.overtake_recovering=False
        actual=(new_position-self.distance)/dt
        if actual<v-.01:self.longitudinal_accel=min(0.,self.longitudinal_accel)
        self.speed=actual*3.6
        self.distance=new_position
        self.advance_lane_change(dt)
    def advance_lane_change(self,dt):
        if self.changing:
            self.change_elapsed += dt
            p=smooth(self.change_elapsed / CHANGE_SECONDS)
            self.motion=self.change_from + (self.change_to - self.change_from) * p
            if self.change_elapsed >= CHANGE_SECONDS:
                self.lane=self.change_to
                self.change_from=self.change_to
                self.motion=float(self.lane)
    def advance_cruise(self,elapsed,energy,beat,*,allow_overtake=True):
        elapsed=max(0.0,elapsed)
        self.seconds += elapsed
        step=clamp(elapsed,0,.12)
        energy,beat=clamp(energy),clamp(beat)
        rising=beat >= .15 and (
            self.previous_beat < .10 or beat - self.previous_beat > .055)
        self.previous_beat=beat
        if rising:
            interval=(self.seconds - self.last_onset
                        if self.last_onset is not None else None)
            if interval is None or interval >= .23:
                if interval is not None:
                    if interval <= 1.5:
                        self.beat_intervals.append(interval)
                    else:
                        self.beat_intervals.clear()
                self.last_onset=self.seconds
        self.pulse=max(beat,self.pulse * math.exp(-step * 2.8))
        tempo=confidence=0.0
        if self.beat_intervals and self.last_onset is not None:
            tempo=smooth((60 / median(self.beat_intervals) - 55) / 115)
            age=self.seconds - self.last_onset
            freshness=clamp(1 - max(0,age - 1) / 1.7)
            confidence=min(1,len(self.beat_intervals) / 3) * freshness
        drive=clamp(.20 * energy + .12 * self.pulse + .68 * tempo * confidence)
        normal_target=MIN_KMH + (MAX_KMH - MIN_KMH) * drive
        target=min(normal_target,self.speed_limit(self.distance))
        ease=1 - math.exp(-step * (1.7 if target > self.speed else .8))
        ahead=self.distance+self.speed/3.6*step
        next_cap=self.speed_limit(ahead)
        if allow_overtake and self.overtake_recovering:
            target=min(target,next_cap)
            self.speed+=clamp(target-self.speed,-OVERTAKE_DECELERATION*3.6*step,3.*3.6*step)
            if abs(self.speed-target)<.05:
                self.overtake_recovering=False
        else:
            self.speed += (target - self.speed) * ease
            self.speed=min(self.speed,next_cap)
        self.distance += self.speed / 3.6 * step
    def speed_limit(self,distance):
        return MAX_KMH
    def projection(self,width,height):
        return RoadProjection(width,height,self.distance,self.camera_lane)
    def draw(self,painter,width,height):
        if width <= 0 or height <= 0:
            return
        view=self.projection(width,height)
        day,warmth,sun_x,sun_y=self.light()
        haze=mix((25,34,53),(173,194,198),day)
        haze=mix(haze,(216,139,102),warmth * .65)
        painter.save()
        try:
            painter.setClipRect(QRectF(0,0,width,height))
            painter.setOpacity(1.0)
            painter.setCompositionMode(QPainter.CompositionMode.CompositionMode_SourceOver)
            painter.fillRect(QRectF(0,0,width,height),QColor(*haze))
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setRenderHint(QPainter.RenderHint.Antialiasing)
            self.draw_sky(painter,view,day,warmth,sun_x,sun_y,haze)
            self.draw_landscape(painter,view,day,haze)
            self.draw_road(painter,view,day,haze)
            self.draw_objects(painter,view,day,haze)
            self.draw_speed(painter,view)
            self.draw_overtake(painter,view)
            self.draw_accident(painter,view)
        finally:
            painter.restore()
    def draw_aircraft(self,painter,view,day,visibility=1.):
        w,hh=view.width,view.height*.43
        for slot,phase,track in aircraft_tracks(self.seconds):
            if not .05<phase<.95:
                continue
            if day<.2 and slot==2:
                continue
            def at(t):
                x,y=track(t)
                return QPointF(x*w,y*hh)
            tip,prev=at(phase),at(phase-.002)
            visibility_at=visibility*smooth((hh*.94-tip.y())/(hh*.22))
            if visibility_at<=0:
                continue
            dx,dy=tip.x()-prev.x(),tip.y()-prev.y()
            norm=max(.01,math.hypot(dx,dy))
            ux,uy=dx/norm,dy/norm
            nx,ny=-uy,ux
            plane=max(1.5,view.height*.005)
            tail=min(.19,phase-.035)
            for k in range(12):
                a,b=at(phase-tail*k/12),at(phase-tail*(k+1)/12)
                for side in (-1,1):
                    offset=side*max(.5,view.height*.0018)
                    alpha=round((8+145*day)*(1-(k+1)/13)*visibility_at)
                    painter.setPen(QPen(QColor(241,244,249,alpha),max(.5,view.height*.0015)))
                    painter.drawLine(QPointF(a.x()+nx*offset,a.y()+ny*offset),
                                     QPointF(b.x()+nx*offset,b.y()+ny*offset))
            tint=QColor(*mix((32,39,53),(238,241,247),day),round((25+220*day)*visibility_at))
            polygon(painter,(QPointF(tip.x()+ux*plane,tip.y()+uy*plane),
                             QPointF(tip.x()-ux*plane*.4+nx*plane,tip.y()-uy*plane*.4+ny*plane),
                             QPointF(tip.x()-ux*plane*.3,tip.y()-uy*plane*.3),
                             QPointF(tip.x()-ux*plane*.4-nx*plane,tip.y()-uy*plane*.4-ny*plane)),tint)
            blink=(self.seconds+slot*.67)%2.4
            if day<.65 and blink<.35:
                light=(255,48,29) if blink<.18 else (255,207,75)
                painter.setPen(Qt.PenStyle.NoPen)
                painter.setBrush(QColor(*light,round(210*(1-day)*visibility_at)))
                r=max(.8,view.height*.0022)
                painter.drawEllipse(tip,r,r)
    def draw_sky(self,painter,view,day,warmth,sun_x,sun_y,haze):
        w,h=view.width,view.height
        sky=QLinearGradient(0,0,0,view.horizon)
        sky.setColorAt(0,QColor(*mix(mix((3,10,28),(32,113,184),day),
                                     (57,48,96),warmth * .6)))
        sky.setColorAt(1,QColor(*haze))
        painter.fillRect(QRectF(0,0,w,view.horizon + 1),QBrush(sky))
        painter.setPen(Qt.PenStyle.NoPen)
        if day < .98:
            for x,y,brightness in self.stars:
                painter.setBrush(QColor(220,232,255,round(210 * brightness * (1-day))))
                painter.drawEllipse(QPointF(x*w,y*view.height*.43*.92),.8,.8)
        if sun_y > -.025:
            center=sun_position(view,sun_x,sun_y)
            radius=max(3,h*.027)
            glow=QRadialGradient(center,5*radius)
            glow.setColorAt(0,QColor(255,215,140,180))
            glow.setColorAt(1,QColor(255,192,105,0))
            painter.setBrush(QBrush(glow))
            painter.drawEllipse(center,5*radius,5*radius)
            painter.setBrush(QColor(*mix((255,250,225),(255,162,85),warmth)))
            painter.drawEllipse(center,radius,radius)
        elif day < .15:
            painter.setBrush(QColor(213,227,240))
            painter.drawEllipse(QPointF(.24*w,.15*h),h*.018,h*.018)
        self.draw_aircraft(painter,view,day)
        for i,(x,y,width,height) in enumerate(self.clouds):
            x=((x - self.distance*.000027) % 1.3 - .15) * w
            center=QPointF(x,h*y)
            rx,ry=w*width,h*height
            color=mix((38,48,71),(242,245,245),day)
            color=mix(color,(246,165,133),warmth*.52)
            painter.setBrush(QColor(*color,round(110 + 70*day)))
            for dx,dy,size in ((-.37,.02,.72),(-.08,-.28,1),(.29,.06,.65)):
                painter.drawEllipse(center + QPointF(dx*rx,dy*ry),rx*size,ry*size)
    def draw_landscape(self,painter,view,day,haze):
        w,h=view.width,view.height
        for layer in range(2):
            phase=self.distance * (.00045 + layer*.00025)
            points=[QPointF(0,h*.43)]
            for i in range(49):
                x=i / 48
                ridge=(.54 + .23*math.sin(13*(x+phase*.06)+layer) +
                         .13*math.sin(29*(x+phase*.06)) + .08*math.sin(51*(x+phase*.06)+layer))
                height=h*(.11 - layer*.035)*ridge
                points.append(QPointF(x*w,h*.43-height))
            points.append(QPointF(w,h*.43))
            base=mix((15,24,37),(76,112,100),day)
            polygon(painter,points,mix(base,haze,.58 - layer*.27))
        ground=QLinearGradient(0,view.horizon,0,h)
        ground.setColorAt(0,QColor(*haze))
        ground.setColorAt(.28,QColor(*mix((20,33,32),(91,128,78),day)))
        ground.setColorAt(1,QColor(*mix((10,23,18),(63,101,48),day)))
        painter.fillRect(QRectF(0,view.horizon,w,h-view.horizon),QBrush(ground))
    def road_colors(self,view,depth,day,haze):
        fog=smooth((depth-55)/540)
        dim=max(day,.08)
        beam=(1-day)*.46*math.exp(-depth/48)
        asphalt=mix((15,19,25),(70,72,75),dim + beam)
        shoulder=mix((23,28,29),(107,111,106),dim+beam)
        median=mix((18,30,21),(83,106,57),day)
        line=mix((106,113,117),(237,236,218),dim+beam)
        return tuple(mix(color,haze,fog) for color in (asphalt,shoulder,median,line))
    def barrier_centers(self):
        return (0.,)
    def barrier_height(self,center):
        return 1.45 if abs(center)<.01 else .72
    def barrier_near_depths(self,view):
        near=view.near
        return [near*.20,near*.40,near*.70,near]
    def guardrail_geometry(self,view,lo,hi,center):
        cache=getattr(view,"_guardrail_cache",None)
        if cache is None:
            cache=view._guardrail_cache={}
        key=(lo,hi,center)
        if key in cache:
            return cache[key]
        geometry=[]
        facing=1 if view.camera_lateral>=center else -1
        height=self.barrier_height(center)
        post_detail=view.scale(lo)*.14
        for n in range(math.ceil((view.distance+lo)/4.5),
                       math.ceil((view.distance+hi)/4.5)) if post_detail>=.22 else ():
            d=n*4.5-view.distance
            a,b=max(.05,d-.075),d+.075
            x=center-facing*.12
            geometry.extend((
                ((view.point(x-.07,a),view.point(x+.07,a),
                  view.point(x+.07,a,height-.04),view.point(x-.07,a,height-.04)),.28),
                ((view.point(x+facing*.07,a),view.point(x+facing*.07,b),
                  view.point(x+facing*.07,b,height-.04),view.point(x+facing*.07,a,height-.04)),.52),
            ))
        profile=((height-.29,.055),(height-.23,.14),(height-.15,.065),
                 (height-.075,.14),(height,.055))
        shades=(.54,.82,.50,.92)
        if view.scale(lo)*.075<.65:
            profile=((height-.29,.055),(height,.055))
            shades=(.72,)
        for side in (-facing,facing):
            for (z0,w0),(z1,w1),shade in zip(profile,profile[1:],shades):
                face=(view.point(center+side*w0,lo,z0),
                      view.point(center+side*w0,hi,z0),
                      view.point(center+side*w1,hi,z1),
                      view.point(center+side*w1,lo,z1))
                geometry.append((face,shade if side==facing else shade*.68))
        geometry.append(((view.point(center-.055,lo,height),
                          view.point(center+.055,lo,height),
                          view.point(center+.055,hi,height),
                          view.point(center-.055,hi,height)),1.))
        geometry=tuple((face,shade) for face,shade in geometry if face_visible(view,face))
        cache[key]=geometry
        return geometry
    def barrier_faces(self,view,lo,hi,center):
        if abs(center)>=.01:
            return tuple(face for face,_ in self.guardrail_geometry(view,lo,hi,center))
        height=self.barrier_height(center)
        return (
            tuple(view.point(center + x,d,z) for x,d,z in
                  ((-.32,lo,0),(-.32,hi,0),(-.17,hi,height),(-.17,lo,height))),
            tuple(view.point(center + x,d,z) for x,d,z in
                  ((.32,lo,0),(.32,hi,0),(.17,hi,height),(.17,lo,height))),
            tuple(view.point(center + x,d,z) for x,d,z in
                  ((-.17,lo,height),(.17,lo,height),(.17,hi,height),(-.17,hi,height))),
        )
    def median_barrier(self,painter,view,lo,hi,day,haze):
        depth=(lo+hi)/2
        fog=self.depth_fog(depth) if hasattr(self,"depth_fog") else smooth((depth-55)/540)
        concrete=mix(mix((68,74,81),(174,177,177),day),haze,fog)
        tones=(mix(concrete,(70,75,78),.18*(1-fog)),mix(concrete,(70,75,78),.04*(1-fog)),
               mix(concrete,(230,230,220),.22*(1-fog)))
        for center in self.barrier_centers():
            if abs(center)>=.01:
                steel=mix((49,57,65),(172,181,188),day)
                geometry=self.guardrail_geometry(view,lo,hi,center)
                colors={}
                for face,shade in geometry:
                    tone=colors.get(shade)
                    if tone is None:
                        tone=mix(mix(steel,(220,225,230),shade*.48),haze,fog)
                        if shade<.55:
                            tone=mix(tone,(42,47,51),(.55-shade)*.7*(1-fog))
                        colors[shade]=tone
                    polygon(painter,face,tone)
                continue
            faces=self.barrier_faces(view,lo,hi,center)
            order=(0,1,2) if view.camera_lateral>=center else (1,0,2)
            for i in order:
                if face_visible(view,faces[i]):
                    polygon(painter,faces[i],tones[i])
    def draw_barrier_foreground(self,painter,view,day,haze):
        depths=self.barrier_near_depths(view)
        painter.save()
        try:
            painter.setRenderHint(QPainter.RenderHint.Antialiasing,False)
            for lo,hi in reversed(list(zip(depths,depths[1:]))):
                self.median_barrier(painter,view,lo,hi,day,haze)
        finally:
            painter.restore()
    def barrier_visibility(self,view,center):
        cache=getattr(view,"_barrier_visibility",None)
        if cache is None:
            cache=view._barrier_visibility={}
        if center not in cache:
            silhouette=QPainterPath()
            silhouette.setFillRule(Qt.FillRule.WindingFill)
            depths=getattr(view,"_barrier_depths",None)
            if depths is None:
                depths=self.barrier_near_depths(view)
                while depths[-1]<FAR:
                    depths.append(min(FAR,depths[-1]*1.14+.15))
            for lo,hi in zip(depths,depths[1:]):
                for face in self.barrier_faces(view,lo,hi,center):
                    if not face_visible(view,face):
                        continue
                    area=sum(a.x()*b.y()-b.x()*a.y() for a,b in
                             zip(face,face[1:]+face[:1]))
                    if area<0:
                        face=face[::-1]
                    silhouette.addPolygon(QPolygonF(face))
                    silhouette.closeSubpath()
            visible=QPainterPath()
            visible.addRect(QRectF(0,0,view.width,view.height))
            cache[center]=visible.subtracted(silhouette)
        return cache[center]
    def draw_road(self,painter,view,day,haze):
        depths=[view.near]
        while depths[-1] < FAR:
            depths.append(min(FAR,depths[-1]*1.17+.18))
        painter.setRenderHint(QPainter.RenderHint.Antialiasing,False)
        for lo,hi in reversed(list(zip(depths,depths[1:]))):
            asphalt,shoulder,median,line=self.road_colors(view,(lo+hi)/2,day,haze)
            strip(painter,view,lo,hi,-SHOULDER,SHOULDER,shoulder)
            strip(painter,view,lo,hi,-ROAD_EDGE,ROAD_EDGE,asphalt)
            strip(painter,view,lo,hi,-MEDIAN,MEDIAN,median)
            for x in (-ROAD_EDGE,-MEDIAN,MEDIAN,ROAD_EDGE):
                strip(painter,view,lo,hi,x-.065,x+.065,line)
        first=math.floor((view.distance+view.near)/12)
        last=math.floor((view.distance+FAR)/12)
        for i in range(last,first-1,-1):
            lo=max(view.near,i*12-view.distance)
            hi=min(FAR,i*12+5-view.distance)
            if hi <= lo:
                continue
            _,_,_,line=self.road_colors(view,(lo+hi)/2,day,haze)
            for x in (-MEDIAN-LANE_WIDTH,MEDIAN+LANE_WIDTH):
                strip(painter,view,lo,hi,x-.07,x+.07,line)
        for lo,hi in reversed(list(zip(depths,depths[1:]))):
            self.median_barrier(painter,view,lo,hi,day,haze)
        self.draw_barrier_foreground(painter,view,day,haze)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    def city_access(self,world):
        return False
    def sign_allowed(self,world):
        return True
    def sign_items(self,view):
        start,end=view.distance+(view.near if getattr(view,"camera_back",0.) else max(view.near,8.)),view.distance+FAR
        for period,offset,kind in ((480,160,"road_sign"),(1500,440,"gantry"),
                                   (900,640,"city_signal")):
            for index in range(math.ceil((start-offset)/period),
                               math.floor((end-offset)/period)+1):
                world=index*period+offset
                if not self.sign_allowed(world):
                    continue
                if kind=="city_signal" and not self.city_access(world):
                    continue
                yield (world-view.distance,kind,self.side*(SHOULDER+1.1),world,index)
    def draw_traffic_fixture(self,painter,view,item,day,haze):
        d,kind,lateral,world,index=item
        helper=sys.modules.get("coubicals_driving_highway_drive")
        tr=helper.rolling_translator() if helper is not None else (lambda key: "Ring\nroad" if key=="Ring road sign" else key)
        s=view.scale(d)
        fog=smooth((d-55)/540)
        metal=mix(mix((85,92,101),(174,181,183),day),haze,fog)
        white=mix((221,231,236),haze,fog)
        def panel(l,r,low,high,color,lines):
            a,b=view.point(l,d,high),view.point(r,d,low)
            x,y=min(a.x(),b.x()),min(a.y(),b.y())
            w,h=abs(a.x()-b.x()),abs(a.y()-b.y())
            x-=w*.25;y-=h*.25;w*=1.5;h*=1.5
            if w<1 or h<1 or x>view.width or x+w<0:
                return
            rect=QRectF(x,y,w,h)
            painter.setBrush(QColor(*color))
            painter.setPen(QPen(QColor(*white),max(.55,s*.035)))
            painter.drawRoundedRect(rect,max(.3,s*.08),max(.3,s*.08))
            if h>=12 and w>=23:
                font=painter.font()
                font.setBold(True)
                font.setPixelSize(max(5,min(60,round(min(h/(len(lines)*1.25),w/(max(map(len,lines))*.66))))))
                painter.setFont(font)
                painter.setPen(QColor(*white))
                for i,line in enumerate(lines):
                    painter.drawText(QRectF(x,y+i*h/len(lines),w,h/len(lines)),
                                     Qt.AlignmentFlag.AlignCenter,line)
        def pole(x,height):
            painter.setPen(QPen(QColor(*metal),max(.65,s*.11)))
            painter.drawLine(view.point(x,d),view.point(x,d,height))
        painter.save()
        try:
            if kind=="gantry":
                l,r=sorted((self.side*(MEDIAN-.25),self.side*(SHOULDER+1.)))
                pole(l,6.6);pole(r,6.6)
                painter.setPen(QPen(QColor(*metal),max(.8,s*.22)))
                painter.drawLine(view.point(l,d,6.5),view.point(r,d,6.5))
                blue=mix(mix((22,59,107),(15,77,145),day),haze,fog)
                center=self.side*INNER
                panel(center-1.6,center+1.6,4.7,6.35,blue,tuple((tr("Ring road sign") if tr("Ring road sign")!="Ring road sign" else "Ring\nroad").upper().splitlines()))
            elif kind in ("exit_sign","exit_marker"):
                pole(lateral,3.45)
                color=mix(mix((20,53,98),(15,77,145),day),haze,fog)
                number=int(round((world-1100.)/2500.))%40+1
                label=f"{tr('Exit').upper()} {number}"
                service=getattr(self,"is_service_exit",lambda site:helper is not None and helper.service_exit(site))(world)
                lines=(label, "P  ⚡") if service else (label,)
                if kind=="exit_marker":
                    lines+=(("↗" if self.side>0 else "↖"),)
                panel(lateral-1.45,lateral+1.45,1.55 if kind=="exit_marker" else 1.8,3.45,color,lines)
            elif kind in ("tunnel_limit","tunnel_end"):
                pole(lateral,3.1)
                c=view.point(lateral,d,2.5)
                radius=max(.7,min(72.,s*.94))
                painter.setBrush(QColor(*white))
                border=(207,30,35) if kind=="tunnel_limit" else (51,54,57)
                painter.setPen(QPen(QColor(*mix(border,haze,fog)),max(.55,radius*.15)))
                painter.drawEllipse(c,radius,radius)
                if kind=="tunnel_limit" and radius>=3:
                    font=painter.font();font.setBold(True);font.setPixelSize(max(5,round(radius*.88)))
                    painter.setFont(font);painter.setPen(QColor(*mix((21,24,28),haze,fog)))
                    painter.drawText(QRectF(c.x()-radius,c.y()-radius,2*radius,2*radius),
                                     Qt.AlignmentFlag.AlignCenter,"90")
                elif kind=="tunnel_end":
                    painter.setPen(QPen(QColor(*mix((48,51,54),haze,fog)),max(.45,radius*.12)))
                    for offset in (-.43,0.,.43):
                        half=math.sqrt(max(0.,.87**2-offset**2))*radius
                        cx=c.x()+offset*radius/math.sqrt(2)
                        cy=c.y()+offset*radius/math.sqrt(2)
                        delta=half/math.sqrt(2)
                        painter.drawLine(QPointF(cx-delta,cy+delta),QPointF(cx+delta,cy-delta))
            elif kind=="road_sign":
                pole(lateral,3.0)
                c=view.point(lateral,d,2.4)
                radius=max(.7,min(72.,s*.83))
                limit=math.ceil(self.speed_limit(world)/10)*10
                painter.setBrush(QColor(*white))
                painter.setPen(QPen(QColor(*mix((207,30,35),haze,fog)),max(.65,radius*.18)))
                if limit<=130 and index%2==0:
                    painter.drawEllipse(c,radius,radius)
                    label=str(limit)
                else:
                    x,y=c.x(),c.y()
                    painter.drawPolygon(QPolygonF((QPointF(x,y-radius),
                        QPointF(x-radius*1.07,y+radius*.8),QPointF(x+radius*1.07,y+radius*.8))))
                    label="!"
                if radius>=4:
                    font=painter.font();font.setBold(True);font.setPixelSize(max(5,round(radius*.81)))
                    painter.setFont(font);painter.setPen(QColor(21,24,28))
                    painter.drawText(QRectF(c.x()-radius,c.y()-radius,2*radius,2*radius),
                                     Qt.AlignmentFlag.AlignCenter,label)
            else:
                side=1 if lateral>0 else -1
                polygon(painter,(view.point(side*SHOULDER,max(view.near,d-18)),
                    view.point(side*(SHOULDER+4.),max(view.near,d-18)),
                    view.point(side*19.,d+25),view.point(side*15.,d+25)),
                    mix((62,65,68),haze,fog))
                signal_x=side*16.
                pole(signal_x,3.6)
                a,b=view.point(signal_x-.29,d,3.5),view.point(signal_x+.29,d,2.0)
                painter.setPen(Qt.PenStyle.NoPen)
                painter.setBrush(QColor(*mix((20,23,26),haze,fog)))
                painter.drawRoundedRect(QRectF(min(a.x(),b.x()),min(a.y(),b.y()),abs(b.x()-a.x()),
                                         abs(b.y()-a.y())),max(.3,s*.08),max(.3,s*.08))
                phase=(self.seconds+index*7)%46
                active=0 if phase<22 else 2 if phase<42 else 1
                for n,color in enumerate(((250,43,33),(250,183,25),(54,230,92))):
                    c=view.point(signal_x,d,3.25-n*.46)
                    radius=max(.4,s*.15)
                    painter.setBrush(QColor(*mix(color if n==active else (50,53,55),haze,fog*.65)))
                    painter.drawEllipse(c,radius,radius)
                a,b=sorted((side*11.,side*14.5))
                panel(a,b,1.9,3.0,mix((25,98,72),haze,fog),(destinations[1] if side>0 else destinations[0],"→" if side>0 else "←"))
                pole(side*12.7,1.9)
        finally:
            painter.restore()
    def draw_objects(self,painter,view,day,haze):
        items=list(self.sign_items(view))
        first=math.floor((view.distance+view.near)/29)
        last=math.floor((view.distance+FAR)/29)
        for i in range(first,last+1):
            d=i*29-view.distance
            if not view.near <= d <= FAR:
                continue
            xl,xr,hl,hr,tl,tr=roadside(i)
            items.extend(((d, "tree",-xl,hl,tl),(d, "tree",xr,hr,tr)))
            if i % 2 == 0:
                items.extend(((d, "post",-SHOULDER-.3,0,0),
                              (d, "post",SHOULDER+.3,0,0)))
            if i % 5 == 0:
                items.append((d, "lamp",SHOULDER+.9,0,0))
        for lane in range(4):
            direction=self.side if lane<2 else -self.side
            lateral=direction*(CAMERA_LANE if lane%2==0 else INNER)
            for center,velocity,length,index in self.traffic.vehicles(lane,self.distance,self.drive_clock):
                depth=center-self.distance-length/2
                if vehicle_visible(view,depth,length):
                    items.append((depth,"truck" if length>10 else "car",lateral,lane,index))
        for d,kind,lateral,value,variant in sorted(items,key=lambda a:-a[0]):
            fog=smooth((d-55)/540)
            if kind in ("gantry","road_sign","city_signal"):
                self.draw_traffic_fixture(painter,view,(d,kind,lateral,value,variant),day,haze)
            elif kind == "tree":
                self.draw_tree(painter,view,d,lateral,value,variant,day,haze,fog)
            elif kind == "car":
                self.draw_car(painter,view,d,lateral,value,variant,day,haze,min(.86,fog))
            elif kind == "truck":
                draw_truck_model(painter,view,d,lateral,value,day,haze,min(.86,fog),variant)
            elif kind == "post":
                self.draw_post(painter,view,d,lateral,day,haze,fog)
            else:
                self.draw_lamp(painter,view,d,lateral,day,haze,fog)
    def draw_tree(self,painter,view,d,lateral,height,variant,day,haze,fog):
        p=view.point(lateral,d)
        s=view.scale(d)
        if p.x() < -height*s or p.x() > view.width+height*s:
            return
        trunk=mix(mix((16,23,22),(89,73,52),day),haze,fog)
        green=mix(mix((12,31,25),((46,89,45),(67,109,57),
                    (52,98,68))[variant],day),haze,fog)
        x,y,h=p.x(),p.y(),height*s
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(*trunk))
        painter.drawRect(QRectF(x-.036*h,y-.60*h,.072*h,.60*h))
        if variant == 0:
            for level in range(3):
                bottom=y-h*(.25+level*.19)
                half=h*(.29-level*.06)
                polygon(painter,(QPointF(x,bottom-.44*h),QPointF(x-half,bottom),
                                  QPointF(x+half,bottom)),green)
        else:
            for dx,dy,rx,ry in ((-.14,.54,.24,.25),(.12,.58,.25,.27),(0,.77,.24,.23)):
                painter.setBrush(QColor(*green))
                painter.drawEllipse(QPointF(x+dx*h,y-dy*h),rx*h,ry*h)
            painter.setBrush(QColor(*mix(green,(180,194,139),day*.13*(1-fog))))
            painter.drawEllipse(QPointF(x-.08*h,y-.77*h),.19*h,.15*h)
    def draw_post(self,painter,view,d,lateral,day,haze,fog):
        p=view.point(lateral,d)
        s=view.scale(d)
        color=mix(mix((73,77,80),(221,225,222),day),haze,fog)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(*color))
        painter.drawRect(QRectF(p.x()-.075*s,p.y()-.85*s,.15*s,.85*s))
        painter.setBrush(QColor(*mix((255,170,67),(159,35,38),day)))
        painter.drawRect(QRectF(p.x()-.075*s,p.y()-.76*s,.15*s,.15*s))
    def draw_lamp(self,painter,view,d,lateral,day,haze,fog):
        p=view.point(lateral,d)
        top=view.point(lateral,d,8)
        end=view.point(lateral-1.4,d,8)
        color=mix(mix((38,45,54),(160,166,171),day),haze,fog)
        painter.setPen(QPen(QColor(*color),max(.5,view.scale(d)*.11)))
        painter.drawLine(p,top)
        painter.drawLine(top,end)
        if day < .9:
            radius=clamp(view.scale(d)*.65,1,24)
            glow=QRadialGradient(end,radius)
            glow.setColorAt(0,QColor(255,208,129,round(210*(1-day)*(1-fog))))
            glow.setColorAt(1,QColor(255,195,100,0))
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QBrush(glow))
            painter.drawEllipse(end,radius,radius)
    def draw_car(self,painter,view,depth,lateral,lane,index,day,haze,fog):
        if depth+4.6<min(0.,view.near):return
        depth=max(view.near if getattr(view,"camera_back",0.) else view.near*.20,depth+2.3)
        scale=view.scale(depth);p=view.point(lateral,depth)
        if p.x()+scale*2<0 or p.x()-scale*2>view.width or p.y()<0:return
        police=index==POLICE_ID
        patrol=getattr(self.traffic,"police",None)
        vehicle_sprite(painter,p.x(),p.y(),scale,"police" if police else "car",index,day,haze,fog,
                       rear=lane<2,flashing=bool(police and patrol and patrol.get("lights",True)),clock=self.drive_clock)
    def draw_speed(self,painter,view):
        w,h=view.width,view.height
        rect=QRectF(max(4,w-108),max(4,h-36),100,29)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(10,18,24,160))
        painter.drawRoundedRect(rect,5,5)
        painter.setPen(QColor(238,244,249))
        painter.drawText(rect,Qt.AlignmentFlag.AlignCenter,f"{self.speed:.0f} km/h")
    def draw_overtake(self,painter,view):
        if not self.overtake_active:
            return
        painter.save()
        try:
            x=view.width/2
            y=max(10.,view.height-30.)
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(34,40,52))
            painter.drawRoundedRect(QRectF(x-14,y+11,28,5),2,2)
            painter.setBrush(QColor(255,45,48) if int(self.drive_clock*5)%2 else QColor(165,20,30))
            painter.drawRoundedRect(QRectF(x-10,y-4,20,17),6,6)
            painter.setPen(QPen(QColor(255,120,105),2))
            for direction in (-1,1):
                painter.drawLine(QPointF(x+direction*15,y+1),QPointF(x+direction*21,y-2))
        finally:
            painter.restore()
