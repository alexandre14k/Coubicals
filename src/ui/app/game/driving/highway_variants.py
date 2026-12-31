import math
import random
from functools import lru_cache
from PyQt6.QtCore import QPointF,QRectF,Qt
from PyQt6.QtGui import QBrush,QColor,QLinearGradient,QPainter,QPen,QPolygonF,QRadialGradient
from coubicals_driving_highway import (
    HighwayScene,RoadProjection,MAX_KMH,CAMERA_HEIGHT,CAMERA_LANE,
    SHOULDER,FAR,MIN_KMH,clamp,smooth,mix,polygon,strip,road_light,
    draw_truck_model,sparse_truck,vehicle_visible,TRUCK_MAX_MPS,sun_position,
)
def mountain_slope(distance):
    return 7.0 * math.sin(distance / 370) + 3.0 * math.sin(distance / 143)
def mountain_center(distance):
    return 42 * math.sin(distance / 69) + 16 * math.sin(distance / 37)
def mountain_tangent(distance):
    return 42 / 69 * math.cos(distance / 69) + 16 / 37 * math.cos(distance / 37)
def mountain_curvature(distance):
    return abs(-42 / 69**2 * math.sin(distance / 69)
               - 16 / 37**2 * math.sin(distance / 37))
MOUNTAIN_EDGE=4.4
MOUNTAIN_SHOULDER=5.3
MOUNTAIN_CAMERA=2.2
MOUNTAIN_FAR=420.0
def mountain_elevation(distance):
    return -(math.radians(7)*370*math.cos(distance/370) +
             math.radians(3)*143*math.cos(distance/143))
TUNNEL_PERIOD=1700.0
TUNNEL_START=550.0
TUNNEL_END=880.0
TUNNEL_LAMP_SPACING=22.0
def in_mountain_tunnel(distance):
    return TUNNEL_START <= distance % TUNNEL_PERIOD < TUNNEL_END
def tunnel_boundaries(distance,near,far):
    first=math.floor((distance+near)/TUNNEL_PERIOD)
    last=math.floor((distance+far)/TUNNEL_PERIOD)
    return [absolute-distance for cycle in range(first,last+1)
            for absolute in (cycle*TUNNEL_PERIOD+TUNNEL_START,
                             cycle*TUNNEL_PERIOD+TUNNEL_END)
            if near < absolute-distance < far]
TUNNEL_ARCH=(
    (-5.35,0),(-5.35,2.65),(-5.05,3.98),(-3.90,5.08),
    (-2.06,5.85),(0,6.12),(2.06,5.85),(3.90,5.08),
    (5.05,3.98),(5.35,2.65),(5.35,0),
)
TUNNEL_ARCH=tuple((x*1.25,y*1.08) for x,y in TUNNEL_ARCH)
class MountainProjection(RoadProjection):
    def __init__(self,width,height,distance,camera=MOUNTAIN_CAMERA):
        super().__init__(width,height,distance,camera)
        self.pitch=mountain_slope(distance)
        self.horizon=height * .43 + self.focal * math.tan(math.radians(self.pitch))
        self.center=mountain_center(distance)
        self.tangent=mountain_tangent(distance)
        self.elevation=mountain_elevation(distance)
        self.grade=math.radians(self.pitch)
        self.near=max(.9,self.focal * CAMERA_HEIGHT /
                        max(1,height - self.horizon) * .79)
    def _depth_terms(self,depth):
        scale=self.scale(depth)
        curve=mountain_center(self.distance + depth) - self.center - self.tangent * depth
        rise=mountain_elevation(self.distance+depth)-self.elevation-self.grade*depth
        bend=-self.height*.115*math.tanh(rise*scale/max(1,self.height*.115))
        return scale,curve,bend
def mountain_posted_limit(distance):
    curvature=mountain_curvature(distance + 22)
    limit=80 if curvature > .013 else 100 if curvature > .008 else 130 if curvature > .004 else int(MAX_KMH)
    if mountain_slope(distance) < 0:
        limit=min(limit,110)
    return limit
def mountain_local_limit(distance):
    limit=mountain_posted_limit(distance)
    return min(limit,109.0) if mountain_slope(distance) < 0 else float(limit)
def mountain_speed_limit(distance):
    limit=mountain_local_limit(distance)
    for ahead in range(10,201,10):
        future=mountain_local_limit(distance + ahead)
        limit=min(limit,future + (MAX_KMH - future) * smooth(ahead / 200))
    return limit
def tunnel_mass(distance):
    phase=distance % TUNNEL_PERIOD
    if phase < TUNNEL_START:
        return smooth((phase - TUNNEL_START + 150) / 150)
    if phase > TUNNEL_END:
        return smooth((TUNNEL_END + 150 - phase) / 150)
    return 1.0
@lru_cache(maxsize=2048)
def mountain_cross_section(distance,side):
    ridge_side=math.sin(distance / 280 + .9) + .28 * math.sin(distance / 91)
    rising=smooth((side * ridge_side + .60) / 1.20)
    valley=-1 + 2 * rising
    rugged=.82 + .11 * math.sin(distance / 64 + side) + .045 * math.sin(distance / 24 + side)
    cover=tunnel_mass(distance)
    normal=(.7 * rising - .8 * (1-rising),valley*8*rugged,
              valley*26*rugged,valley*70*rugged,valley*135*rugged)
    ridge=(12.0,17.0,23.0,41.0,65.0)
    return ((MOUNTAIN_SHOULDER+(6.6875-MOUNTAIN_SHOULDER)*cover,0.),) + tuple(
        (x,y + (z-y)*cover) for x,y,z in zip((7.8,16.,30.,75.,170.),normal,ridge))
def roadside_lake(distance,side):
    phase=distance + (0 if side > 0 else 960)
    basin=smooth((math.sin(phase / 240 + .55) - .55) / .40)
    return basin * (20 + 48 * smooth((math.sin(phase/610)+1)/2))
def forest_density(distance,side):
    return smooth((math.sin(distance/240+side*2.7)+.40*math.sin(distance/79)-.15)/.9)
def urban_density(distance):
    return smooth((math.sin(distance / 380 + 1.4) + .36 * math.sin(distance / 97) - .10) / .95)
@lru_cache(maxsize=256)
def building_style(index,side):
    rng=random.Random((index * 593441) ^ (side * 98317))
    return (rng.random(),rng.uniform(5,11),rng.uniform(5,10),
            rng.uniform(14,38),rng.choice(((180,161,130),(178,185,185),
            (138,158,171),(171,135,113),(214,203,174))),
            rng.randrange(3),rng.randrange(100))
class ScenicHighway(HighwayScene):
    kind= "scenic"
    def __init__(self):
        super().__init__()
        rng=random.Random(21781)
        self.cloud_systems=[(rng.random(),rng.uniform(.045,.30),
                               rng.uniform(.045,.14),rng.uniform(.014,.037),
                               rng.uniform(.55,1.35),rng.random())
                              for _ in range(18)]
        self.rain_particles=[(rng.random(),rng.random(),rng.uniform(.6,1.5))
                               for _ in range(85)]
    def draw_sky(self,painter,view,day,warmth,sun_x,sun_y,haze):
        w,h=view.width,view.horizon
        rain=self.kind == "rain" or (self.kind == "mountain" and self.rain_strength() > .15)
        top=mix((3,10,28),(32,113,184),day)
        top=mix(top,(56,55,75),warmth * .48)
        if rain:
            top=mix(top,(92,111,126),.66 * day + .18)
            haze=mix(haze,(143,156,165),.56 * day)
        gradient=QLinearGradient(0,0,0,max(1,h))
        gradient.setColorAt(0,QColor(*top))
        gradient.setColorAt(1,QColor(*haze))
        painter.fillRect(QRectF(0,0,w,h+1),QBrush(gradient))
        painter.setPen(Qt.PenStyle.NoPen)
        cover=.67 + .27 * math.sin(self.seconds / 83)
        if not rain and day < .92:
            for x,y,brightness in self.stars:
                painter.setBrush(QColor(220,232,255,round(210*brightness*(1-day))))
                painter.drawEllipse(QPointF(x*w,y*view.height*.43*.91),.8,.8)
        if not rain and sun_y > -.025:
            center=sun_position(view,sun_x,sun_y)
            radius=max(3,view.height*.027)
            glow=QRadialGradient(center,5*radius)
            glow.setColorAt(0,QColor(255,215,140,170))
            glow.setColorAt(1,QColor(255,192,105,0))
            painter.setBrush(QBrush(glow))
            painter.drawEllipse(center,5*radius,5*radius)
            painter.setBrush(QColor(*mix((255,250,225),(255,162,85),warmth)))
            painter.drawEllipse(center,radius,radius)
        elif day < .15 and not rain:
            painter.setBrush(QColor(214,228,240))
            painter.drawEllipse(QPointF(.24*w,.37*view.height*.43),view.height*.018,view.height*.018)
        self.draw_aircraft(painter,view,day,.28 if rain else 1.)
        for index,(x,y,rx,ry,velocity,seed) in enumerate(self.cloud_systems):
            presence=smooth((cover + .18*math.sin(self.seconds/36+seed*9) - index/22)/.28)
            if rain:
                presence=max(.60,presence)
            if presence < .015:
                continue
            drift=self.seconds * .0017 * velocity
            cx=((x - drift) % 1.30 - .15)*w
            cy=y*view.height*.43*2
            rw=rx*w*(.83+.17*math.sin(self.seconds/48+seed*7))
            rh=ry*view.height*(.84+.16*math.cos(self.seconds/39+seed*5))
            color=mix((34,45,65),(242,246,250),day)
            if rain:
                color=mix(color,(105,117,131),.60)
            color=mix(color,(240,157,129),warmth*.35)
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(*color,round((130 if rain else 160)*presence)))
            for dx,dy,size in ((-.40,.06,.65),(-.12,-.32,.90),(.18,-.16,.83),(.43,.11,.63)):
                painter.drawEllipse(QPointF(cx+dx*rw,cy+dy*rh),rw*size,rh*size)
    def draw_landscape(self,painter,view,day,haze):
        super().draw_landscape(painter,view,day,haze)
        sides=(-1,1) if self.kind=="rain" else (-1,) if self.kind=="seaside" else ()
        if not sides:
            return
        depths=[view.near]
        while depths[-1] < FAR:
            depths.append(min(FAR,depths[-1]*1.18+.3))
        for lo,hi in reversed(list(zip(depths,depths[1:]))):
            a,b=view.distance+lo,view.distance+hi
            for side in sides:
                wa,wb=roadside_lake(a,side),roadside_lake(b,side)
                if max(wa,wb)<.8:
                    continue
                shore=SHOULDER+5.0
                fog=smooth(((lo+hi)/2-55)/540)
                water=mix(mix((11,28,40),(44,114,139),day),haze,fog)
                bank=mix(mix((28,32,31),(160,151,108),day),haze,fog)
                polygon(painter,(view.point(side*(shore-.7),lo),view.point(side*(shore+wa+.5),lo),
                                 view.point(side*(shore+wb+.5),hi),view.point(side*(shore-.7),hi)),bank)
                polygon(painter,(view.point(side*shore,lo),view.point(side*(shore+wa),lo),
                                 view.point(side*(shore+wb),hi),view.point(side*shore,hi)),water)
                if hi<220 and min(wa,wb)>8:
                    d=(lo+hi)/2
                    x=shore+min(wa,wb)*.45
                    painter.setPen(QPen(QColor(*mix(water,(177,202,203),day*.28),100),.8))
                    painter.drawLine(view.point(side*(x-1.6),d),view.point(side*(x+1.6),d))
    def city_access(self,world):
        side=self.side
        if getattr(self,"kind","")=="seaside" and side>0:
            return False
        return (self.city_density(world,side)>.65 and
                forest_density(world,side)<.55 and roadside_lake(world,side)<2.)
    def city_density(self,distance,side):
        return urban_density(distance)
    def draw_tree(self,painter,view,d,lateral,height,variant,day,haze,fog):
        index=round((view.distance+d)/29)
        side=1 if lateral > 0 else -1
        world=view.distance+d
        lake=roadside_lake(world,side) if self.kind=="rain" or (self.kind=="seaside" and side<0) else 0
        if lake>2:
            shore=SHOULDER+5
            if abs(lateral)>=shore-1 and abs(lateral)<=shore+lake+2:
                return
            HighwayScene.draw_tree(self,painter,view,d,lateral,height,variant,day,haze,fog)
            return
        forest=forest_density(world,side)
        if forest>.55:
            HighwayScene.draw_tree(self,painter,view,d,lateral,height,variant,day,haze,fog)
            HighwayScene.draw_tree(self,painter,view,d+5,lateral+side*7,height*1.14,
                                   (variant+1)%3,day,haze,fog)
            return
        chance,bw,bh,setback,color,roof,seed=building_style(index,side)
        density=self.city_density(world,side)
        if chance < .13 + .65*density:
            city=density > .63 and seed%3 != 0
            bh=bh*(1 + density*(2.5+(seed%7)/2)) if city else bh*.55
            self.draw_building(painter,view,d,side*setback,bw,bh,color,
                               city,roof,seed,day,haze,fog)
        else:
            super().draw_tree(painter,view,d,lateral,height,variant,day,haze,fog)
    def draw_building(self,painter,view,d,lateral,bw,bh,color,city,roof,seed,day,haze,fog):
        front_depth=d
        back_depth=d + bw*.75
        left,right=lateral-bw/2,lateral+bw/2
        fl,fr=view.point(left,front_depth),view.point(right,front_depth)
        bl,br=view.point(left,back_depth),view.point(right,back_depth)
        ftl,ftr=view.point(left,front_depth,bh),view.point(right,front_depth,bh)
        btl,btr=view.point(left,back_depth,bh),view.point(right,back_depth,bh)
        if max(p.x() for p in (fl,fr,bl,br)) < 0 or min(p.x() for p in (fl,fr,bl,br)) > view.width:
            return
        if abs(fr.x()-fl.x()) < .6:
            return
        front=mix(mix((26,34,41),color,day),haze,fog)
        side=mix(front,(12,20,29),.23*(1-fog))
        visible_left=(fl.x()+fr.x())/2 >= view.width/2
        if visible_left:
            side_face=(bl,fl,ftl,btl)
        else:
            side_face=(fr,br,btr,ftr)
        polygon(painter,side_face,side)
        polygon(painter,(fl,fr,ftr,ftl),front)
        if city:
            polygon(painter,(ftl,ftr,btr,btl),mix(front,(210,201,180),.12))
        else:
            roofcolor=((127,66,47),(84,91,99),(113,83,60))[roof]
            roofcolor=mix(mix((19,26,34),roofcolor,day),haze,fog)
            ridge_front=view.point(lateral,front_depth,bh+bw*.30)
            ridge_back=view.point(lateral,back_depth,bh+bw*.30)
            polygon(painter,(ftl,ridge_front,ridge_back,btl),mix(roofcolor,(12,20,29),.15))
            polygon(painter,(ftr,btr,ridge_back,ridge_front),roofcolor)
            polygon(painter,(ftl,ftr,ridge_front),mix(front,roofcolor,.50))
        if abs(fr.x()-fl.x()) < 3 or fog > .97:
            return
        def face_point(face,u,v):
            low_left,low_right,top_right,top_left=face
            x0=low_left.x()+(low_right.x()-low_left.x())*u
            y0=low_left.y()+(low_right.y()-low_left.y())*u
            x1=top_left.x()+(top_right.x()-top_left.x())*u
            y1=top_left.y()+(top_right.y()-top_left.y())*u
            return QPointF(x0+(x1-x0)*v,y0+(y1-y0)*v)
        rows=min(9,max(1,int(bh/3))) if city else 1
        cols=min(4,max(2,int(bw/2.5)))
        for face,count in (((fl,fr,ftr,ftl),cols),(side_face,max(1,cols-1))):
            for row in range(rows):
                for col in range(count):
                    lit=(seed+row*7+col*13)%5 != 0
                    glass=mix((255,201,101) if lit else (28,43,61),(68,95,113),day)
                    glass=mix(glass,haze,fog)
                    u0,u1=(col+.28)/count,(col+.70)/count
                    v0,v1=(row+.27)/rows,(row+.65)/rows
                    polygon(painter,(face_point(face,u0,v0),face_point(face,u1,v0),
                                     face_point(face,u1,v1),face_point(face,u0,v1)),glass)
class MountainHighway(ScenicHighway):
    kind= "mountain"
    traffic_enabled=False
    def __init__(self):
        super().__init__()
        self.drive_clock=0.
        self.weather_rng=random.Random()
        self.rain_start=self.weather_rng.uniform(32,75)
        self.rain_end=self.rain_start+self.weather_rng.uniform(20,36)
        self.rain_travel=0.
    def rain_strength(self):
        return smooth((self.drive_clock-self.rain_start)/4)*smooth((self.rain_end-self.drive_clock)/4)
    def vehicle_length(self,lane,index):
        return 19. if sparse_truck(lane,index,420 if lane==0 else 320,MOUNTAIN_FAR) else 4.6
    def advance(self,elapsed,energy,beat):
        previous=self.distance
        previous_speed=self.speed
        was_accident=self.accident_remaining>0
        super().advance(elapsed,energy,beat)
        if was_accident or self.accident_remaining>0:
            return
        dt=clamp(elapsed,0,.12)
        if not dt:
            return
        self.drive_clock+=dt
        if self.drive_clock>self.rain_end:
            self.rain_start=self.drive_clock+self.weather_rng.uniform(45,95)
            self.rain_end=self.rain_start+self.weather_rng.uniform(20,36)
        self.rain_travel+=dt*(.65+self.speed/260)
        target=self.speed/3.6
        front=min(((c,length) for c,length in self.mountain_traffic(0,previous)
                   if c>=previous),default=None)
        if front:
            center,length=front
            gap=center-previous-(length+4.6)/2
            target=min(target,max(0.,TRUCK_MAX_MPS+(gap-max(14.,previous_speed/3.6*1.6))/2))
            new=min(previous+target*dt,max(previous,center-(length+4.6)/2-8.))
        else:
            new=previous+target*dt
        self.distance=new
        self.speed=(new-previous)/dt*3.6
    def road_colors(self,view,depth,day,haze):
        asphalt,shoulder,median,line=super().road_colors(view,depth,day,haze)
        rain=self.rain_strength() if not in_mountain_tunnel(view.distance+depth) else 0
        return mix(asphalt,(42,49,56),rain*.55),shoulder,median,line
    def draw(self,painter,width,height):
        super().draw(painter,width,height)
        rain=self.rain_strength()
        if self.accident_remaining>0 or width<=0 or height<=0 or not rain or in_mountain_tunnel(self.distance):
            return
        painter.save()
        try:
            painter.setClipRect(QRectF(0,0,width,height))
            painter.fillRect(QRectF(0,0,width,height),QColor(52,68,82,round(38*rain)))
            painter.setPen(QPen(QColor(214,231,245,round(105*rain)),max(.5,height*.0013)))
            for x,y,size in self.rain_particles:
                yy=((y+self.rain_travel*size)%1.10-.05)*height
                xx=((x-self.seconds*.12*size)%1.10-.05)*width
                length=height*.033*size
                painter.drawLine(QPointF(xx,yy),QPointF(xx-length*.24,yy+length))
        finally:
            painter.restore()
        if self.overtake_active:
            self.draw_overtake(painter,self.projection(width,height))
    def mountain_traffic(self,lane,position):
        velocity,spacing,phase=(TRUCK_MAX_MPS,420,125) if lane==0 else (-min(16.5,TRUCK_MAX_MPS),320,74)
        offset=phase+velocity*self.drive_clock
        first=math.floor((position-offset)/spacing)
        for i in range(first-1,first+4):
            yield i*spacing+offset,self.vehicle_length(lane,i)
    def projection(self,width,height):
        return MountainProjection(width,height,self.distance,MOUNTAIN_CAMERA*(1-2*self.motion))
    def speed_limit(self,distance):
        return mountain_speed_limit(distance)
    def draw_landscape(self,painter,view,day,haze):
        w,h=view.width,view.height
        for layer in range(3):
            phase=self.distance*(.00045+layer*.00021)+view.tangent*.6
            count=42
            peaks=[]
            for i in range(count+1):
                x=i/count
                ridge=(.54 + .23*math.sin(11*(x+phase*.06)+layer) +
                         .14*math.sin(29*(x+phase*.06)+layer)+
                         .07*math.sin(59*(x+phase*.06)))
                height=h*(.53-.10*layer)*clamp(ridge,.10,1)
                peaks.append(QPointF(x*w,h*.43-height))
            base=mix((34,32,49),((160,121,102),(169,101,69),(148,81,48))[layer],day)
            color=mix(base,haze,.65-layer*.22)
            polygon(painter,(QPointF(0,h*.43),*peaks,QPointF(w,h*.43)),color)
            for i in range(1,len(peaks)-1,3):
                a,b,c=peaks[i-1:i+2]
                if b.y() < a.y() and b.y() < c.y():
                    foot=QPointF(b.x()+w*.018,h*.43)
                    polygon(painter,(b,c,QPointF(c.x(),h*.43),foot),
                            mix(color,(51,35,33),.16+layer*.05))
        ground=QLinearGradient(0,view.horizon,0,h)
        ground.setColorAt(0,QColor(*haze))
        ground.setColorAt(.22,QColor(*mix((39,34,41),(195,144,99),day)))
        ground.setColorAt(1,QColor(*mix((27,23,29),(160,104,57),day)))
        painter.fillRect(QRectF(0,view.horizon,w,h-view.horizon),QBrush(ground))
    def tunnel_slice(self,painter,view,lo,hi,day,haze):
        world=view.distance+(lo+hi)/2
        cycle=math.floor(world/TUNNEL_PERIOD)
        phase=world-(cycle*TUNNEL_PERIOD+TUNNEL_START)
        lamp_phase=(phase % TUNNEL_LAMP_SPACING)/TUNNEL_LAMP_SPACING
        light=(.5+.5*math.cos(math.tau*lamp_phase))**3
        for index,((x0,y0),(x1,y1)) in enumerate(zip(TUNNEL_ARCH,TUNNEL_ARCH[1:])):
            edge=abs(index-4.5)/4.5
            base=mix((30,32,35),(94,96,98),edge*.6+light*.23)
            base=mix(base,(158,155,148),light*.17)
            polygon(painter,(view.point(x0,lo,y0),view.point(x1,lo,y1),
                             view.point(x1,hi,y1),view.point(x0,hi,y0)),base)
        for side in (-1,1):
            x=side*6.64
            polygon(painter,(view.point(x,lo,.26),view.point(x,hi,.26),
                             view.point(x,hi,.41),view.point(x,lo,.41)),
                    mix((91,93,96),(181,174,157),light*.50))
        return light
    def tunnel_roof(self,painter,view,lo,hi,day,haze):
        fog=smooth(((lo+hi)/2-45)/375)
        def height(depth,x):
            world=view.distance+depth
            edge=mountain_cross_section(world,-1 if x<0 else 1)[1][1]
            return edge+2.0*(1-abs(x)/7.8)*tunnel_mass(world)
        for x0,x1 in zip((-7.8,-3.9,0,3.9),(-3.9,0,3.9,7.8)):
            tone=mix((156,104,72),(197,148,106),.5+.2*math.cos(x0))
            color=mix(mix((40,34,41),tone,day),haze,fog)
            polygon(painter,(view.point(x0,lo,height(lo,x0)),view.point(x1,lo,height(lo,x1)),
                             view.point(x1,hi,height(hi,x1)),view.point(x0,hi,height(hi,x0))),color)
    def tunnel_portal(self,painter,view,d,day,haze):
        if d<view.near:
            return
        fog=smooth((d-45)/375)
        rock=mix(mix((40,34,41),(165,119,82),day),haze,fog)
        for (x0,y0),(x1,y1) in zip(TUNNEL_ARCH,TUNNEL_ARCH[1:]):
            if x1 == x0:
                continue
            polygon(painter,(view.point(x0*1.16,d,y0*1.16),
                             view.point(x1*1.16,d,y1*1.16),
                             view.point(x1*1.16,d,12.+2.*max(0.,1-abs(x1*1.16)/7.8)),
                             view.point(x0*1.16,d,12.+2.*max(0.,1-abs(x0*1.16)/7.8))),rock)
        for side in (-1,1):
            polygon(painter,(view.point(side*7.7575,d,0),view.point(side*7.8,d,0),
                             view.point(side*7.8,d,12.),view.point(side*7.7575,d,12.)),rock)
        for index,((x0,y0),(x1,y1)) in enumerate(zip(TUNNEL_ARCH,TUNNEL_ARCH[1:])):
            outer0=(x0*1.16,y0*1.16)
            outer1=(x1*1.16,y1*1.16)
            masonry=mix(mix((48,50,53),(154,158,160),day),haze,fog)
            if index%2:
                masonry=mix(masonry,(89,92,95),.10)
            polygon(painter,(view.point(x0,d,y0),view.point(x1,d,y1),
                             view.point(outer1[0],d,outer1[1]),
                             view.point(outer0[0],d,outer0[1])),masonry)
    def tunnel_light(self,painter,view,d):
        p=view.point(0,d,6.30)
        scale=view.scale(d)
        if p.x() < -50 or p.x() > view.width+50 or p.y() < -50 or p.y() > view.height+50:
            return
        radius=clamp(scale*.80,1.2,45)
        glow=QRadialGradient(p,radius)
        glow.setColorAt(0,QColor(255,215,143,148))
        glow.setColorAt(1,QColor(255,192,103,0))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QBrush(glow))
        painter.drawEllipse(p,radius,radius*.68)
        painter.setBrush(QColor(255,235,184))
        painter.drawRoundedRect(QRectF(p.x()-scale*.30,p.y()-max(.5,scale*.085),
                                       scale*.60,max(1,scale*.17)),1,1)
    def terrain_strip(self,painter,view,lo,hi,day,haze):
        a,b=view.distance+lo,view.distance+hi
        fog=smooth(((lo+hi)/2-45)/375)
        for side in (-1,1):
            start,end=mountain_cross_section(a,side),mountain_cross_section(b,side)
            for index in range(len(start)-1):
                x0,y0=start[index]
                x1,y1=start[index+1]
                x2,y2=end[index+1]
                x3,y3=end[index]
                tone=.45+.25*math.sin((a+b)*.015+side*2+index*.8)
                palettes=((205,157,110),(178,117,73),(159,91,57),
                            (131,75,47),(111,73,55))
                rock=mix(palettes[index],(224,175,125),.23*tone)
                color=mix(mix((35,27,33),rock,day),haze,fog)
                points=(view.point(side*x0,lo,y0),view.point(side*x1,lo,y1),
                          view.point(side*x2,hi,y2),view.point(side*x3,hi,y3))
                polygon(painter,(points[0],points[1],points[2]),color)
                polygon(painter,(points[0],points[2],points[3]),
                        mix(color,(66,42,37),.09*(1-fog)) if index>=2 else color)
            wa,wb=roadside_lake(a,side),roadside_lake(b,side)
            if start[3][1] < -14 and end[3][1] < -14 and min(wa,wb)>3:
                near_x,far_x=32.0,32.0
                water=mix(mix((13,32,47),(37,116,150),day),haze,fog)
                ha=start[3][1]-.7
                hb=end[3][1]-.7
                polygon(painter,(view.point(side*near_x,lo,ha),
                                 view.point(side*(near_x+wa),lo,ha),
                                 view.point(side*(far_x+wb),hi,hb),
                                 view.point(side*far_x,hi,hb)),water)
    def draw_road(self,painter,view,day,haze):
        depths=[view.near]
        while depths[-1] < MOUNTAIN_FAR:
            depth=depths[-1]
            depths.append(min(MOUNTAIN_FAR,depth+min(9,max(.48,depth*.13))))
        portals=tunnel_boundaries(view.distance,view.near,MOUNTAIN_FAR)
        depths=sorted(set(depths+portals))
        items=self.mountain_items(view)
        cursor=0
        camera_inside=in_mountain_tunnel(view.distance)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing,False)
        for lo,hi in reversed(list(zip(depths,depths[1:]))):
            inside=in_mountain_tunnel(view.distance+(lo+hi)/2)
            if not inside or not camera_inside:
                self.terrain_strip(painter,view,lo,hi,day,haze)
            if inside and not camera_inside:
                self.tunnel_roof(painter,view,lo,hi,day,haze)
            asphalt,shoulder,_,line=self.road_colors(view,(lo+hi)/2,day,haze)
            if inside:
                illumination=self.tunnel_slice(painter,view,lo,hi,day,haze)
                asphalt=mix((32,32,36),(73,63,52),illumination*.78)
                shoulder=mix((47,45,43),(106,88,65),illumination*.55)
                line=mix((132,128,117),(223,207,166),illumination*.70)
            left0=mountain_cross_section(view.distance+lo,-1)[0][0]
            right0=mountain_cross_section(view.distance+lo,1)[0][0]
            left1=mountain_cross_section(view.distance+hi,-1)[0][0]
            right1=mountain_cross_section(view.distance+hi,1)[0][0]
            polygon(painter,(view.point(-left0,lo),view.point(right0,lo),
                             view.point(right1,hi),view.point(-left1,hi)),
                    shoulder if inside else mix(shoulder,(176,128,85),day*.43))
            strip(painter,view,lo,hi,-MOUNTAIN_EDGE,MOUNTAIN_EDGE,asphalt)
            for x in (-MOUNTAIN_EDGE,MOUNTAIN_EDGE):
                strip(painter,view,lo,hi,x-.065,x+.065,line)
            first=math.floor((view.distance+lo)/10)
            last=math.floor((view.distance+hi)/10)
            for i in range(first,last+1):
                start=max(lo,i*10-view.distance)
                end=min(hi,i*10+4.4-view.distance)
                if end>start:
                    strip(painter,view,start,end,-.065,.065,
                          mix(line,(238,199,102),.55*day))
            for side in (-1,1):
                section=mountain_cross_section(view.distance+(lo+hi)/2,side)
                if not inside and section[3][1] < -5:
                    x=side*(MOUNTAIN_SHOULDER-.12)
                    shade=mix(mix((43,48,57),(173,169,157),day),haze,
                              smooth(((lo+hi)/2-45)/375))
                    polygon(painter,(view.point(x,lo,.62),view.point(x,hi,.62),
                                     view.point(x,hi,.78),view.point(x,lo,.78)),shade)
            if lo in portals:
                self.tunnel_portal(painter,view,lo,day,haze)
            if inside:
                cycle=math.floor((view.distance+lo)/TUNNEL_PERIOD)
                start=cycle*TUNNEL_PERIOD+TUNNEL_START
                first=math.ceil((view.distance+lo-start)/TUNNEL_LAMP_SPACING)
                for index in range(first,first+2):
                    d=start+index*TUNNEL_LAMP_SPACING-view.distance
                    if lo<=d<hi and in_mountain_tunnel(view.distance+d):
                        self.tunnel_light(painter,view,d)
            if cursor<len(items) and items[cursor][0]>=lo:
                painter.setRenderHint(QPainter.RenderHint.Antialiasing)
                while cursor<len(items) and items[cursor][0]>=lo:
                    item=items[cursor]
                    cursor+=1
                    if inside and item[1] not in ("car","truck"):
                        continue
                    self.draw_mountain_object(painter,view,item,0.12 if inside else day,haze)
                painter.setRenderHint(QPainter.RenderHint.Antialiasing,False)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        for item in items[cursor:]:
            if item[1]=="truck":
                self.draw_mountain_object(painter,view,item,0.12 if camera_inside else day,haze)
    def draw_objects(self,painter,view,day,haze):
        pass
    def mountain_items(self,view):
        items=[]
        first=math.floor((view.distance+view.near)/15)
        last=math.floor((view.distance+MOUNTAIN_FAR)/15)
        for index in range(first,last+1):
            d=index*15-view.distance
            if not view.near <= d <= MOUNTAIN_FAR:
                continue
            for side in (-1,1):
                if mountain_cross_section(view.distance+d,side)[3][1] < -5:
                    items.append((d,"post",side*(MOUNTAIN_SHOULDER-.10),index))
            if index%13==3:
                items.append((d,"sign",MOUNTAIN_SHOULDER+.65,index))
            if index%4==0:
                for side in (-1,1):
                    if mountain_cross_section(view.distance+d,side)[2][1]>0:
                        if index%31==0:
                            items.append((d,"house",side*9.5,index))
                        elif forest_density(view.distance+d,side)>.53:
                            items.append((d,"scrub",side*9.8,index))
        for lane,lateral,velocity,spacing,phase in ((0,MOUNTAIN_CAMERA,TRUCK_MAX_MPS,420,125),
                                                     (2,-MOUNTAIN_CAMERA,-min(16.5,TRUCK_MAX_MPS),320,74)):
            offset=phase+velocity*self.drive_clock
            first_car=math.floor((view.distance-offset)/spacing)
            for index in range(first_car,first_car+4):
                length=self.vehicle_length(lane,index)
                d=index*spacing+offset-view.distance-length/2
                if vehicle_visible(view,d,length,MOUNTAIN_FAR-length):
                    items.append((d,"truck" if length>10 else "car",lateral,(lane,index)))
        return sorted(items,key=lambda item:-item[0])
    def draw_mountain_object(self,painter,view,item,day,haze):
        d,kind,lateral,value=item
        fog=smooth((d-45)/375)
        if kind in ("car","truck"):
            lane,index=value
            if kind=="truck":
                draw_truck_model(painter,view,d,lateral,lane,day,haze,fog,index)
            else:
                self.draw_car(painter,view,d,lateral,lane,index,day,haze,fog)
        elif kind=="sign":
            self.draw_sign(painter,view,d,lateral,day,haze,fog)
        elif kind=="post":
            self.draw_post(painter,view,d,lateral,day,haze,fog)
        elif kind=="house":
            self.draw_building(painter,view,d,lateral,2.6,2.4,
                               (174,139,102),False,0,value,day,haze,fog)
        else:
            for offset,dep in ((0,0),(2.6,2),(4.1,5.5)):
                side=1 if lateral>0 else -1
                x=lateral+side*offset
                section=mountain_cross_section(view.distance+d+dep,side)
                e=0.0
                for (x0,y0),(x1,y1) in zip(section,section[1:]):
                    if x0<=abs(x)<=x1:
                        e=y0+(y1-y0)*(abs(x)-x0)/(x1-x0)
                        break
                p=view.point(x,d+dep,e)
                radius=max(.6,view.scale(d+dep)*.64)
                if -radius<p.x()<view.width+radius:
                    painter.setPen(Qt.PenStyle.NoPen)
                    painter.setBrush(QColor(*mix(mix((28,29,25),(93,70,43),day),haze,fog)))
                    painter.drawRect(QRectF(p.x()-.12*radius,p.y()-radius*.95,.24*radius,radius*.95))
                    painter.setBrush(QColor(*mix(mix((29,36,32),(99,113,65),day),haze,fog)))
                    painter.drawEllipse(QPointF(p.x(),p.y()-radius*1.28),radius,radius*.88)
    def draw_sign(self,painter,view,d,lateral,day,haze,fog):
        p=view.point(lateral,d)
        s=view.scale(d)
        if p.x() < -6*s or p.x() > view.width+6*s or d<3:
            return
        x,y=p.x(),p.y()
        radius=clamp(s*.48,.8,42)
        post=mix(mix((56,56,66),(169,162,150),day),haze,fog)
        painter.setPen(QPen(QColor(*post),max(.55,s*.065)))
        painter.drawLine(p,view.point(lateral,d,2.95))
        speed_center=view.point(lateral,d,1.55)
        gradient_center=view.point(lateral,d,2.85)
        sample=view.distance+d+25
        posted=mountain_posted_limit(sample)
        pitch=mountain_slope(sample)
        white=mix(mix((131,128,131),(248,245,233),day),haze,fog)
        red=mix(mix((107,38,47),(183,32,30),day),haze,fog)
        black=mix((13,16,22),haze,fog*.75)
        painter.save()
        try:
            painter.setBrush(QColor(*white))
            painter.setPen(QPen(QColor(*red),max(.65,radius*.19)))
            painter.drawEllipse(speed_center,radius,radius)
            x,y=gradient_center.x(),gradient_center.y()
            painter.drawPolygon(QPolygonF((QPointF(x,y-radius*1.04),
                                QPointF(x-radius*1.12,y+radius*.80),
                                QPointF(x+radius*1.12,y+radius*.80))))
            if radius>=4:
                font=painter.font()
                font.setPixelSize(max(5,round(radius*.83)))
                font.setBold(True)
                painter.setFont(font)
                painter.setPen(QColor(*black))
                painter.drawText(QRectF(speed_center.x()-radius,speed_center.y()-radius,
                                        2*radius,2*radius),Qt.AlignmentFlag.AlignCenter,str(posted))
                font.setPixelSize(max(5,round(radius*.60)))
                painter.setFont(font)
                painter.drawText(QRectF(x-radius,y-radius*.13,2*radius,radius*.72),
                                 Qt.AlignmentFlag.AlignCenter,f"{pitch:+.0f}°")
        finally:
            painter.restore()
    def draw_speed(self,painter,view):
        w,h=view.width,view.height
        rect=QRectF(max(4,w-116),max(4,h-61),108,54)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(10,18,24,176))
        painter.drawRoundedRect(rect,5,5)
        pitch=mountain_slope(view.distance)
        arrow="↑" if pitch>.05 else "↓" if pitch<-.05 else "—"
        painter.setPen(QColor(237,221,176))
        painter.drawText(QRectF(max(4,w-116),max(4,h-61),108,25),
                         Qt.AlignmentFlag.AlignCenter,f"{arrow} {pitch:+.1f}°")
        painter.setPen(QColor(238,244,249))
        painter.drawText(QRectF(max(4,w-116),max(4,h-34),108,25),
                         Qt.AlignmentFlag.AlignCenter,f"{self.speed:.0f} km/h")
def shoreline(distance):
    return SHOULDER+7+5*math.sin(distance/140)+4*math.sin(distance/390)
def water_extent(distance):
    sea=smooth((math.sin(distance/950)+.35)/.8)
    return 55+sea*1900+14*math.sin(distance/240)
class SeasideHighway(ScenicHighway):
    kind= "seaside"
    def __init__(self):
        super().__init__()
        rng=random.Random(6521)
        self.birds=[(rng.uniform(-.03,.03),rng.uniform(-.018,.018),
                     rng.uniform(.72,1.22),rng.uniform(0,math.tau))
                    for _ in range(9)]
    def city_density(self,distance,side):
        return clamp(.40+.72*urban_density(distance)) if side<0 else urban_density(distance)
    def draw_sky(self,painter,view,day,warmth,sun_x,sun_y,haze):
        super().draw_sky(painter,view,day,warmth,sun_x,sun_y,haze)
        if day<.11:
            return
        w,h=view.width,view.horizon
        phase=(self.seconds*.026)%1.3-.15
        cx=w*(1-phase)
        cy=h*(.55+.10*math.sin(self.seconds*.19))
        for index,(dx,dy,size,offset) in enumerate(self.birds):
            x=cx+dx*w+index*w*.016
            y=cy+dy*h+h*.018*math.sin(self.seconds*.9+offset)
            span=max(1.7,view.height*.009*size)
            flap=.48+.45*math.sin(self.seconds*5.1+offset)
            painter.setPen(QPen(QColor(*mix((42,47,54),(68,74,78),day),
                                          round(190*day)),max(.55,span*.16)))
            painter.drawLine(QPointF(x-span,y-flap*span),QPointF(x,y))
            painter.drawLine(QPointF(x,y),QPointF(x+span,y-flap*span*.88))
    def draw_landscape(self,painter,view,day,haze):
        super().draw_landscape(painter,view,day,haze)
        w,h=view.width,view.height
        depth=[view.near]
        while depth[-1] < FAR:
            depth.append(min(FAR,depth[-1]*1.18+.3))
        for lo,hi in reversed(list(zip(depth,depth[1:]))):
            a,b=view.distance+lo,view.distance+hi
            shore_a,shore_b=shoreline(a),shoreline(b)
            outer_a,outer_b=shore_a+water_extent(a),shore_b+water_extent(b)
            fog=smooth(((lo+hi)/2-55)/540)
            water=mix(mix((8,23,39),(28,102,151),day),haze,fog)
            sand=mix(mix((37,36,31),(200,185,142),day),haze,fog)
            polygon(painter,(view.point(shore_a-1.6,lo),view.point(shore_a,lo),
                             view.point(shore_b,hi),view.point(shore_b-1.6,hi)),sand)
            polygon(painter,(view.point(shore_a,lo),view.point(outer_a,lo),
                             view.point(outer_b,hi),view.point(shore_b,hi)),water)
            if hi < 320:
                d=(lo+hi)*.5
                shore=shoreline(view.distance+d)
                for i in range(2):
                    x=shore+4+(i+1)*8+6*math.sin(view.distance*.014+i+d*.06)
                    if x < shore+water_extent(view.distance+d)-2:
                        painter.setPen(QPen(QColor(*mix((17,49,65),(122,184,199),day),
                                                       round(90*(1-fog))),.8))
                        painter.drawLine(view.point(x,d),view.point(x+3.5,d))
        painter.setPen(Qt.PenStyle.NoPen)
    def draw_tree(self,painter,view,d,lateral,height,variant,day,haze,fog):
        if lateral>0 and lateral>shoreline(view.distance+d)-2:
            index=round((view.distance+d)/29)
            if index%5==1 and d>25:
                self.draw_boat(painter,view,d,shoreline(view.distance+d)+13+(index%4)*4,
                               index,day,haze,fog)
            return
        if lateral>0:
            HighwayScene.draw_tree(self,painter,view,d,lateral,height,variant,day,haze,fog)
        else:
            density=self.city_density(view.distance+d,-1)
            if density>.65 and roadside_lake(view.distance+d,-1)<2 and d>15:
                index=round((view.distance+d)/29)
                _,bw,bh,setback,color,roof,seed=building_style(index+941,-1)
                self.draw_building(painter,view,d+10,-setback-25,bw*1.28,
                                   bh*(2.5+seed%5*.35),color,True,roof,seed,day,haze,fog)
            super().draw_tree(painter,view,d,lateral,height,variant,day,haze,fog)
    def draw_boat(self,painter,view,d,lateral,index,day,haze,fog):
        p=view.point(lateral,d)
        s=view.scale(d)
        x,y=p.x(),p.y()
        if x< -20 or x>view.width+20:
            return
        color=mix(mix((27,32,40),(226,225,206),day),haze,fog)
        hull=mix(mix((24,36,49),(67,98,122),day),haze,fog)
        polygon(painter,(QPointF(x-3*s,y-1*s),QPointF(x+3*s,y-1*s),
                         QPointF(x+1.9*s,y),QPointF(x-2.4*s,y)),hull)
        if index%2:
            polygon(painter,(QPointF(x,y-5*s),QPointF(x,y-1.1*s),
                             QPointF(x-2.5*s,y-1.1*s)),color)
        else:
            painter.setBrush(QColor(*color))
            painter.drawRect(QRectF(x-1.6*s,y-2.6*s,3.2*s,1.6*s))
        if day<.7:
            painter.setBrush(QColor(245,231,173,round(230*(1-day)*(1-fog))))
            painter.drawEllipse(QPointF(x,y-2*s),max(.9,s*.13),max(.9,s*.13))
class RainHighway(ScenicHighway):
    kind= "rain"
    def __init__(self):
        super().__init__()
        self.rain_travel=0.0
    def advance(self,elapsed,energy,beat):
        super().advance(elapsed,energy,beat)
        self.rain_travel += max(0,min(elapsed,.12)) * (.65 + self.speed/260)
    def road_colors(self,view,depth,day,haze):
        asphalt,shoulder,median,line=super().road_colors(view,depth,day,haze)
        return (mix(asphalt,(35,50,63),.4),mix(shoulder,(68,79,85),.3),
                mix(median,(42,65,56),.25),line)
    def draw(self,painter,width,height):
        super().draw(painter,width,height)
        if self.accident_remaining>0 or width<=0 or height<=0:
            return
        day,*_=self.light()
        painter.save()
        try:
            painter.setClipRect(QRectF(0,0,width,height))
            painter.fillRect(QRectF(0,0,width,height),QColor(46,66,82,round(30+18*day)))
            painter.setPen(QPen(QColor(216,231,244,round(85+45*day)),max(.5,height*.0013)))
            for x,y,size in self.rain_particles:
                yy=((y+self.rain_travel*size)%1.10-.05)*height
                xx=((x-self.seconds*.12*size)%1.10-.05)*width
                length=height*.034*size
                painter.drawLine(QPointF(xx,yy),QPointF(xx-length*.24,yy+length))
        finally:
            painter.restore()
        if self.overtake_active:
            self.draw_overtake(painter,self.projection(width,height))
