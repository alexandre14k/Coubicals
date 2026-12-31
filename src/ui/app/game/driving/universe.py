"""Circuit geometry, terrain, roads, landmarks and recharge areas."""
import math
import random
from PyQt6.QtCore import QPointF,QRectF,Qt
from PyQt6.QtGui import QBrush,QColor,QLinearGradient,QPainter,QPainterPath,QPen
from coubicals_driving_highway import (
    CAMERA_LANE,
    EXIT_LENGTH,
    FAR,
    HighwayScene,
    LANE_WIDTH,
    MAX_KMH,
    MEDIAN,
    POLICE_ID,
    ROAD_EDGE,
    SHOULDER,
    clamp,
    exit_offset,
    mix,
    polygon,
    small_lamp,
    smooth,
    solid_box,
    straight_remaining,
    strip,
    vehicle_sprite,
)
from functools import lru_cache
INNER=MEDIAN + LANE_WIDTH / 2
CHANGE_SECONDS=2.8
EGO_LENGTH=4.6
EXIT_HALF_WIDTH=2.1
EXIT_MARK_OFFSET=1.9
def exit_join_end():
    lo,hi=0.,EXIT_LENGTH
    for _ in range(32):
        mid=(lo + hi) / 2
        if CAMERA_LANE + exit_offset(mid,0.) - EXIT_HALF_WIDTH <= ROAD_EDGE:
            lo=mid
        else:
            hi=mid
    return hi
EXIT_JOIN_END=exit_join_end()
SERVICE_STOP=195.
SERVICE_REST=20.
SERVICE_FORECOURT_BEGIN=145.
SERVICE_FORECOURT_END=265.
SERVICE_FORECOURT_WIDTH=126.
SERVICE_MERGE=270.
SERVICE_OFFSET=14.
SERVICE_PARKING_EDGE=54.
SERVICE_BUILDING_MARGIN=2.
SERVICE_STRUCTURES=(
    (152.,180.,"charge_canopy",67.,6.4,0),
    (157.,159.,"charge_point",67.,.95,0),
    (170.,172.,"charge_point",67.,.95,1),
    (150.,168.,"charge_shop",90.,6.,0),
    (150.,151.,"charge_sign",58.,2.,0),
    (165.,191.,"charge_restaurant",108.,6.3,0),
)
def service_exit(site):
    return round((site-1100.)/2500.)%4==2
def service_offset(world,site):
    q=world-site
    return SERVICE_OFFSET*smooth(q/105.)*smooth((EXIT_LENGTH-q)/105.)
def service_joining(world,site):
    return CAMERA_LANE+service_offset(world,site)-EXIT_HALF_WIDTH<=ROAD_EDGE
ROLLING_ROUTE=100000.
TUNNEL_LENGTH=180.
TUNNEL_CLEARANCE=240.
TUNNEL_ANCHORS=(2800.,26800.,56800.,86800.)
ROLLING_LAKES=((7600.,10500.),(31400.,33700.),(71200.,73500.))
ROLLING_SHEEP_ZONES=((14100.,15800.),(40100.,41700.),(80200.,81800.))
FARM_HALF_LENGTH=180.
VALLEY_SITES=(5450.,61450.)
VALLEY_HALF=210.
VALLEY_WATER_HALF=120.
VALLEY_DROP=32.
VALLEY_TRANSITION=360.
WORK_SITES=(12450.,46450.,74450.,94450.)
WORK_LENGTH=280.
WORK_TAPER_STOP=42.
WORK_NOTICE=500.
WORK_LIMIT=70.
WORK_ID=-10**12
MERGE_ID=10**10
def route_sites(sites,position,reach):
    first=math.floor((position-reach)/ROLLING_ROUTE)
    last=math.floor((position+reach)/ROLLING_ROUTE)
    for cycle in range(first,last+1):
        for site in sites:
            world=cycle*ROLLING_ROUTE+site
            if abs(world-position)<=reach:
                yield world
def valley_sites(position,reach):
    return route_sites(VALLEY_SITES,position,reach)
def valley_at(world,padding=0.):
    return next(valley_sites(world,VALLEY_HALF+padding),None)
def valley_floor(world,site):
    q=abs(world-site)
    return -VALLEY_DROP*smooth((VALLEY_HALF-q)/(VALLEY_HALF-VALLEY_WATER_HALF))
def works_sites(position,reach):
    return route_sites(WORK_SITES,position,reach)
def work_ahead(world,reach=WORK_NOTICE):
    return next((site for site in works_sites(world,reach+WORK_LENGTH)
                 if site-reach<=world<site+WORK_LENGTH),None)
def work_closed(world):
    site=work_ahead(world,WORK_TAPER_STOP)
    return site is not None
def work_speed(world,direction=1):
    if direction<0:
        return float("inf")
    site=work_ahead(world,WORK_NOTICE+350.)
    if site is None:
        return float("inf")
    start=site-110.
    if world>=start:
        return WORK_LIMIT
    return 3.6*math.sqrt((WORK_LIMIT/3.6)**2+4.*(start-world))
def rolling_speed_zone(world,direction=1):
    return min(rolling_tunnel_speed(world,direction),work_speed(world,direction))
def signed_speed_limit(world):
    limits=[]
    if rolling_tunnel(world,TUNNEL_SIGN_OFFSET):
        limits.append(TUNNEL_SPEED)
    for site in works_sites(world,WORK_LENGTH+110.+12.):
        if site-110.<=world<site+WORK_LENGTH+12.:
            limits.append(WORK_LIMIT)
    return min(limits) if limits else None
@lru_cache(maxsize=128)
def rolling_tunnel_bounds(cycle):
    base=cycle*ROLLING_ROUTE
    bounds=[]
    for anchor in TUNNEL_ANCHORS:
        for shift in range(0,1001,25):
            for delta in ((0,) if shift==0 else (-shift,shift)):
                start=base+anchor+delta
                if straight_remaining(start-TUNNEL_CLEARANCE)>=TUNNEL_LENGTH+2*TUNNEL_CLEARANCE:
                    bounds.append((start,start+TUNNEL_LENGTH))
                    break
            else:
                continue
            break
    return tuple(bounds)
def rolling_tunnel(world,padding=0.):
    return any(a-padding<=world<b+padding
               for a,b in rolling_tunnel_bounds(math.floor(world/ROLLING_ROUTE)))
def rolling_lake(world):
    phase=world%ROLLING_ROUTE
    return max(175.*smooth((phase-a)/250)*smooth((b-phase)/250) for a,b in ROLLING_LAKES)
def rolling_coast(world):
    return max(165.,180.+45.*math.sin(world/800.),29.+rolling_lake(world)+30.)
def rolling_lake_breakpoints(start,end):
    for cycle in range(math.floor(start/ROLLING_ROUTE),math.floor(end/ROLLING_ROUTE)+1):
        for a,b in ROLLING_LAKES:
            for offset in (a,a+250.,b-250.,b):
                world=cycle*ROLLING_ROUTE+offset
                if start<world<end:
                    yield world
def rolling_sheep(world):
    phase=world%ROLLING_ROUTE
    return any(a<=phase<b for a,b in ROLLING_SHEEP_ZONES)
def rolling_portals(distance,near,far):
    for cycle in range(math.floor((distance+near)/ROLLING_ROUTE),math.floor((distance+far)/ROLLING_ROUTE)+1):
        for start,end in rolling_tunnel_bounds(cycle):
            for world in (start,end):
                d=world-distance
                if near<d<far:
                    yield d
TUNNEL_TRANSITION=360.
TUNNEL_SIGN_OFFSET=12.
TUNNEL_SPEED=90.
TUNNEL_BRAKING=2.0
def rolling_raw_profile(distance):
    q=distance%4000.
    g=.07
    if q<1000.:return -35.+g*q,g
    if q<2000.:
        t=(q-1000.)/1000.
        return 35.+g*1000./math.pi*math.sin(math.pi*t),g*math.cos(math.pi*t)
    if q<3000.:return 35.-g*(q-2000.),-g
    t=(q-3000.)/1000.
    return -35.-g*1000./math.pi*math.sin(math.pi*t),-g*math.cos(math.pi*t)
GRADE_STEP=5.
GRADE_CYCLE=4000.
GRADE_ORIGIN=3500.
MAX_GRADE=.07
@lru_cache(maxsize=1)
def rolling_grade_table():
    start=GRADE_ORIGIN
    count=round(ROLLING_ROUTE/GRADE_STEP)
    per_hill=round(GRADE_CYCLE/GRADE_STEP)
    intervals=[]
    for cycle in (0,1):
        base=cycle*ROLLING_ROUTE
        intervals.extend(rolling_tunnel_bounds(cycle))
        intervals.extend((base+a,base+b) for a,b in ROLLING_LAKES)
        intervals.extend((base+site-VALLEY_HALF,base+site+VALLEY_HALF)
                         for site in VALLEY_SITES)
    grades=[]
    for i in range(count+1):
        world=start+i*GRADE_STEP
        factor=1.
        for a,b in intervals:
            gap=max(a-world,world-b,0.)
            if gap<TUNNEL_TRANSITION:
                factor=min(factor,smooth(gap/TUNNEL_TRANSITION))
        grade=rolling_raw_profile(world)[1]*factor
        grades.append(grade if i%per_hill else 0.)
    heights=[rolling_raw_profile(start)[0]]
    for i in range(0,count,per_hill):
        stop=i+per_hill
        positive=math.fsum(max(0.,g) for g in grades[i:stop+1])
        negative=math.fsum(max(0.,-g) for g in grades[i:stop+1])
        up=min(1.,negative/positive) if positive else 0.
        down=min(1.,positive/negative) if negative else 0.
        for j in range(i+1,stop):
            grades[j]*=up if grades[j]>0. else down
        level=heights[-1]
        for j in range(i,stop):
            level+=GRADE_STEP*.5*(grades[j]+grades[j+1])
            heights.append(level)
        heights[-1]=heights[i]
    return tuple(heights),tuple(grades)
def rolling_profile(distance):
    heights,grades=rolling_grade_table()
    phase=(distance-GRADE_ORIGIN)%ROLLING_ROUTE
    index=min(len(grades)-2,int(phase/GRADE_STEP))
    offset=phase-index*GRADE_STEP
    g0,g1=grades[index:index+2]
    grade=g0+(g1-g0)*offset/GRADE_STEP
    height=heights[index]+offset*(g0+grade)*.5
    return height,grade
def rolling_elevation(distance):
    return rolling_profile(distance)[0]
def rolling_grade(distance):
    return rolling_profile(distance)[1]
SLOPE_LIMIT=90.
SLOPE_THRESHOLD=.01
SLOPE_DECELERATION=2.2
SLOPE_SAMPLE=5.
@lru_cache(maxsize=4096)
def slope_grid_grade(index):
    return abs(rolling_grade(index*SLOPE_SAMPLE))
@lru_cache(maxsize=4096)
def next_slope_grid(index):
    reach=math.ceil(((MAX_KMH/3.6)**2-(SLOPE_LIMIT/3.6)**2)/
                    (2*SLOPE_DECELERATION*SLOPE_SAMPLE))+2
    for i in range(index,index+reach+1):
        if slope_grid_grade(i)>=SLOPE_THRESHOLD:
            return (i-1)*SLOPE_SAMPLE
    return None
def slope_speed_limit(distance):
    if abs(rolling_grade(distance))>=SLOPE_THRESHOLD:
        return SLOPE_LIMIT
    next_slope=next_slope_grid(math.ceil(distance/SLOPE_SAMPLE))
    if next_slope is None:
        return MAX_KMH
    remaining=max(0.,next_slope-distance)
    target=3.6*math.sqrt((SLOPE_LIMIT/3.6)**2+2*SLOPE_DECELERATION*remaining)
    return min(MAX_KMH,target)
@lru_cache(maxsize=4096)
def grade_sign_at_grid(index):
    world=index*40.
    before,grade,after=(rolling_grade(world+offset) for offset in (-40.,0.,35.))
    if abs(grade)<.04 or abs(after)<.04 or grade*after<=0:
        return 0
    if abs(before)>=.04 and before*grade>0:
        return 0
    return (1 if grade>0 else -1)*max(1,round(abs((grade+after)/2)*100))
def rolling_tunnel_speed(world,direction=1):
    for start,end in rolling_tunnel_bounds(math.floor(world/ROLLING_ROUTE)):
        a,b=start-TUNNEL_SIGN_OFFSET,end+TUNNEL_SIGN_OFFSET
        if (a<=world<b if direction>0 else a<world<=b):
            return TUNNEL_SPEED
        remaining=a-world if direction>0 else world-b
        if 0.<remaining<=650.:
            return 3.6*math.sqrt((TUNNEL_SPEED/3.6)**2+2*TUNNEL_BRAKING*remaining)
    return float("inf")
@lru_cache(maxsize=256)
def winter_forest(index):
    trees=[]
    for side in (-1,1):
        for row in range(3):
            for slot in (0,1):
                seed=index*12+row*4+slot*2+(side==1)
                rng=random.Random(seed*73856093+421)
                world=index*29+slot*14.5+row*3.1+rng.uniform(-2.2,2.2)
                x=side*(15+row*15+rng.uniform(-2,6))
                h=rng.uniform(7,15)
                trees.append((world,x,h,0 if rng.random()<.85 else rng.randint(1,2)))
    return tuple(trees)
class UniverseMixin:
    """Circuit geometry, terrain, roads, landmarks and recharge areas."""
    def set_middle_separator(self,enabled):
        self.middle_separator=bool(enabled)
    def barrier_centers(self):
        return (0.,) if self.middle_separator else ()
    def barrier_height(self,center):
        return super().barrier_height(center)*.5
    def is_service_exit(self,site):
        return service_exit(site) or site in self.service_sites
    def barrier_near_depths(self,view):
        if getattr(view,"camera_back",0.)>0.:
            return [view.near]
        return super().barrier_near_depths(view)
    def road_depths(self,view):
        back=getattr(view,"camera_back",0.)
        depths=[view.near]
        while depths[-1]<FAR:
            depth=depths[-1]
            depths.append(min(FAR,(depth+back)*1.14+.15-back))
        if back:
            depths.append(0.)
        return sorted(set(depths))
    def draw_city_skyline(self,painter,view,day,haze):
        side=self.side
        rng=random.Random(471)
        for i in range(52):
            x=view.width*(.54+i*.009 if side>0 else .46-i*.009)
            width=view.width*rng.uniform(.005,.017)
            height=view.height*rng.uniform(.008,.045)
            color=mix(haze,mix((42,47,63),(111,126,133),day),.46)
            painter.fillRect(QRectF(x-width/2,view.horizon-height,width,height),QColor(*color))
    def draw_desert_tree(self,painter,view,d,x,height,variant,day,haze,fog):
        p=view.point(x,d)
        scale=view.scale(d)
        height=min(height,9.) if variant==1 else min(height*.55,4.7)
        if scale*height<1. or p.x()<-scale*height or p.x()>view.width+scale*height:
            return
        def tone(light,dark):
            return mix(mix(dark,light,day),haze,fog)
        green=tone((81,127,68),(28,43,38))
        shade=tone((55,96,56),(24,38,34))
        pale=tone((119,155,82),(36,52,43))
        if variant==1:
            trunk=tone((144,103,63),(47,37,32))
            lean=.36*height
            polygon(painter,(view.point(x-.24,d),view.point(x+.24,d),
                view.point(x+lean+.12,d,height),view.point(x+lean-.12,d,height)),trunk)
            crown=x+lean
            for i in range(9):
                angle=2*math.pi*i/9
                dx=math.cos(angle)*height*.52
                dz=math.sin(angle)*height*.24
                depth=max(view.near,d+dz)
                polygon(painter,(view.point(crown,d,height),
                    view.point(crown+dx*.42,max(view.near,d+dz*.45),height+height*.19),
                    view.point(crown+dx,depth,height-height*.18),
                    view.point(crown+dx*.62,max(view.near,d+dz*.68),height-height*.02)),green if i%2 else shade)
            return
        width=.23+height*.045
        def stem(cx,z0,z1,r,color):
            polygon(painter,(view.point(cx-r,d,z0),view.point(cx+r,d,z0),
                             view.point(cx+r,d,z1),view.point(cx-r,d,z1)),color)
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(*color))
            painter.drawEllipse(view.point(cx,d,z1),max(.4,r*scale),max(.4,r*scale*.72))
        stem(x,0.,height,width,green)
        for side in (-1,1):
            level=height*(.45 if side<0 else .60)
            arm=x+side*(width+height*.17)
            polygon(painter,(view.point(x,d,level-width*.55),view.point(arm,d,level-width*.55),
                             view.point(arm,d,level+width*.55),view.point(x,d,level+width*.55)),shade)
            stem(arm,level-width*.5,min(height*.96,level+height*.28),width*.65,green)
        painter.setPen(QPen(QColor(*pale),max(.45,scale*.035)))
        painter.drawLine(view.point(x-width*.35,d,.05),view.point(x-width*.35,d,height*.98))
    def draw_desert_house(self,painter,view,d,x,width,height,length,variant,day,haze,fog):
        far=d+length
        if far<=view.near:return
        front=max(d,view.near)
        palette=((221,185,132),(198,145,98),(230,209,171))
        wall=mix(mix((49,42,40),palette[variant%3],day),haze,fog)
        roof=mix(wall,(109,84,63),.28)
        dark=mix(mix((23,27,34),(68,53,43),day),haze,fog)
        l,r=x-width/2,x+width/2
        def box(x0,x1,a,b,z0,z1,tone):
            lo=max(view.near,a)
            if b>lo:solid_box(painter,view,x0,x1,lo,b,z0,z1,tone)
        box(l,r,d,far,0.,height,wall)
        box(l,r,d,d+.3,height,height+.6,roof)
        box(l,r,far-.3,far,height,height+.6,wall)
        for a,b in ((l,l+.30),(r-.30,r)):
            box(a,b,d,far,height,height+.6,wall)
        if variant%2==0:
            box(x-width*.22,x+width*.22,d+length*.48,d+length*.86,height,height+height*.45,wall)
        if d>=view.near:
            face=max(view.near,d-.02);door=width*.12;z=height*.64
            polygon(painter,tuple(view.point(xx,face,zz) for xx,zz in
                ((x-door,0),(x+door,0),(x+door,z*.72),(x+door*.7,z*.91),
                 (x,z),(x-door*.7,z*.91),(x-door,z*.72))),dark)
            for side in (-1,1):
                a=x+side*width*.32
                polygon(painter,tuple(view.point(xx,face,zz) for xx,zz in
                    ((a-.45,height*.49),(a+.45,height*.49),(a+.45,height*.78),(a-.45,height*.78))),dark)
        side_x=l-.015 if view.point(x,front).x()>=view.width*.5 else r+.015
        for i in range(2):
            a=d+length*(.20+i*.40);b=a+length*.17
            if b<=front:continue
            a=max(a,front)
            polygon(painter,tuple(view.point(side_x,dd,zz) for dd,zz in
                ((a,height*.45),(b,height*.45),(b,height*.77),(a,height*.77))),dark)
    def draw_landscape(self,painter,view,day,haze):
        if self.mode == "normal":
            super().draw_landscape(painter,view,day,haze)
            return
        colors={"winter":(246,249,252), "desert":(210,162,100),
                  "rolling":(94,125,69), "night":(51,62,54)}
        color=colors["winter" if self.winter else "desert" if self.desert_season else self.mode]
        dark=(142,157,175) if self.winter else (53,43,40) if self.desert_season else (35,43,42)
        if self.mode=="rolling" and not self.reduced_visibility:
            horizon=view.horizon
            for layer in (0,1):
                points=[QPointF(0,horizon)]
                for i in range(65):
                    x=i*view.width/64
                    phase=i*.19+layer*2.7
                    height=view.height*(.004+(.020+.006*layer)*
                        (.5+.5*math.sin(phase+.32*math.sin(phase*2.3))))
                    points.append(QPointF(x,horizon-height))
                points.append(QPointF(view.width,horizon))
                ridge=mix((47,42,45),(169,137,102),day) if self.desert_season else mix((42,54,62),(102,128,112),day)
                polygon(painter,points,mix(haze,ridge,.19+.13*layer))
            self.draw_city_skyline(painter,view,day,haze)
        ground=QLinearGradient(0,view.horizon,0,view.height)
        ground.setColorAt(0,QColor(*haze))
        near=mix(dark,color,day)
        bottom=mix(dark,color,max(.1,day))
        if self.winter:
            near=self.winter_color(near,day,.22)
            bottom=self.winter_color(bottom,day,.16)
        ground.setColorAt(.38,QColor(*near))
        ground.setColorAt(1,QColor(*bottom))
        painter.fillRect(QRectF(0,view.horizon,view.width,view.height-view.horizon),QBrush(ground))
    def road_colors(self,view,depth,day,haze):
        fog=self.depth_fog(depth)
        dim=max(day,.12)
        asphalt=mix((27,32,40),(76,80,85),dim)
        shoulder=mix((42,48,51),(109,112,108),dim)
        median=mix((39,49,42),(86,108,56),day)
        if self.winter:
            shoulder=self.winter_color(mix((103,126,161),(250,252,255),day),day,.22)
            median=shoulder
            asphalt=self.winter_color(asphalt,day,.12)
        elif self.desert_season:
            shoulder=mix((68,54,41),(213,165,99),day)
            median=shoulder
        line=mix((100,108,119),(242,240,218),dim)
        return tuple(mix(color,haze,fog) for color in (asphalt,shoulder,median,line))
    def draw_road(self,painter,view,day,haze):
        depths=self.road_depths(view)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing,False)
        beams=[]
        if day < .85:
            for lane in range(4):
                x=(self.side if lane<2 else -self.side)*(CAMERA_LANE if lane%2==0 else INNER)
                for center,_,length,index in self.traffic.vehicles(lane,self.distance,self.drive_clock):
                    if index==POLICE_ID:
                        continue
                    d=center-self.distance+(length/2 if lane<2 else -length/2)
                    if -42<d<FAR:
                        beams.append((x,d,lane<2,42.,1.))
        police=self.traffic.police_record()
        if police and day<.85:
            depth=police[0]-self.distance+police[2]/2
            if -42<depth<FAR:
                beams.append((self.police_lateral(),depth,True,42.,1.))
        mode=self.beam_mode()
        if mode in ("low","high"):
            gain={"low":.65,"medium":1.,"high":1.35}[self.light_intensity]
            beams.append((self.camera_lane,0,True,92. if mode=="high" else 42.,gain*(1.45 if mode=="high" else 1.)))
        objects=self.scene_objects(view) if self.mode=="rolling" else []
        if self.mode=="rolling" and self.chase_view:
            objects.append((0.,"ego",self.camera_lane,0,0))
            objects.sort(key=lambda item:-item[0])
        banks=list(self.bridge_worlds(view.distance,FAR+180)) if self.mode=="rolling" else []
        exits=list(self.exit_worlds(view.distance,FAR)) if self.mode=="rolling" else []
        farms=list(self.farm_worlds(view.distance+FAR/2,FAR/2+FARM_HALF_LENGTH)) if self.mode=="rolling" else []
        portals=set(rolling_portals(view.distance,view.near,FAR)) if self.mode=="rolling" else set()
        depths=sorted(set(depths)|portals|({self.forward_range} if self.reduced_visibility else set()))
        valleys=list(valley_sites(view.distance+FAR/2,FAR/2+VALLEY_HALF)) if self.mode=="rolling" else []
        for site in valleys:
            depths.extend(w-view.distance for w in (site-VALLEY_HALF,site-VALLEY_WATER_HALF,
                site+VALLEY_WATER_HALF,site+VALLEY_HALF,
                *(site+i for i in range(-200,201,15)),
                *(site+i for i in (-152.,-148.,-77.,-73.,-2.,2.,73.,77.,148.,152.,-131.,-129.,129.,131.))) if view.near<w-view.distance<FAR)
        if banks:
            for site in banks:
                depths.extend(z-view.distance for z in (site-145,site-45,site,site+8,site+55,site+155)
                              if view.near<z-view.distance<FAR)
            depths=sorted(set(depths))
        for site in exits:
            breakpoints=(*range(0,int(EXIT_LENGTH)+1,15),EXIT_JOIN_END,EXIT_LENGTH,SERVICE_FORECOURT_BEGIN,187.,203.,245.,SERVICE_FORECOURT_END)
            depths.extend(site+d-view.distance for d in breakpoints
                          if view.near<site+d-view.distance<FAR)
        if self.mode=="rolling":
            depths.extend(w-view.distance for w in rolling_lake_breakpoints(
                view.distance+view.near,view.distance+FAR))
        for site,_,_ in farms:
            depths.extend(w-view.distance for w in (site-FARM_HALF_LENGTH,site+FARM_HALF_LENGTH)
                          if view.near<w-view.distance<FAR)
        depths=sorted(set(depths))
        view._barrier_depths=self.barrier_near_depths(view)[:-1]+[d for d in depths if d<=self.forward_range]
        view._barrier_visibility={}
        extent=max(1600.,view.width/max(1.,view.focal)*(FAR+100)+180.)
        cursor=0
        for lo,hi in reversed(list(zip(depths,depths[1:]))):
            d=(lo+hi)/2
            inside=self.mode=="rolling" and rolling_tunnel(view.distance+d)
            if self.reduced_visibility and lo>=self.forward_range and not inside:
                strip(painter,view,lo,hi,-extent,extent,haze)
                continue
            asphalt,shoulder,median,line=self.road_colors(view,d,day,haze)
            if inside:
                asphalt,shoulder,median,line=tuple(mix(color,haze,self.visibility_fade(d)) for color in
                    ((46,46,49),(64,64,62),(68,67,65),(189,183,165)))
            valley=next((site for site in valleys if abs(view.distance+d-site)<VALLEY_HALF),None)
            if valley is not None:
                self.draw_valley_slice(painter,view,lo,hi,valley,extent,day,haze)
            elif self.mode != "normal":
                land={"winter":(248,251,254), "desert":(209,159,94),
                        "rolling":(89,121,62), "night":(50,62,54)}["winter" if self.winter else "desert" if self.desert_season else self.mode]
                dark=(145,161,182) if self.winter else (48,40,36) if self.desert_season else (35,42,42)
                ground=mix(dark,land,day)
                if self.winter:
                    ground=self.winter_color(ground,day,.18)
                ground=mix(ground,haze,self.depth_fog(d))
                outer=extent if self.mode=="rolling" else 260
                strip(painter,view,lo,hi,-outer,outer,ground)
            if self.mode=="rolling":
                for site in banks:
                    self.draw_bridge_banks(painter,view,lo,hi,site,extent,day,haze)
            if self.mode=="rolling" and not inside and valley is None:
                self.draw_seaside(painter,view,lo,hi,day,haze,extent)
                self.draw_rolling_lake(painter,view,lo,hi,day,haze)
                self.draw_farm_fields(painter,view,lo,hi,farms,day,haze)
            strip(painter,view,lo,hi,-SHOULDER,SHOULDER,shoulder)
            strip(painter,view,lo,hi,-ROAD_EDGE,ROAD_EDGE,asphalt)
            open_exit=False
            for site in exits:
                if site<=view.distance+d<=site+EXIT_LENGTH:
                    joining=self.exit_joining(view.distance+d,site)
                    open_exit=open_exit or joining
                    a=self.exit_lateral(view.distance+lo,site)
                    b=self.exit_lateral(view.distance+hi,site)
                    al,ar=sorted((max(ROAD_EDGE,abs(a)-EXIT_HALF_WIDTH),max(ROAD_EDGE,abs(a)+EXIT_HALF_WIDTH)))
                    bl,br=sorted((max(ROAD_EDGE,abs(b)-EXIT_HALF_WIDTH),max(ROAD_EDGE,abs(b)+EXIT_HALF_WIDTH)))
                    polygon(painter,(view.point(self.side*al,lo),view.point(self.side*ar,lo),
                                     view.point(self.side*br,hi),view.point(self.side*bl,hi)),asphalt)
                    for edge in ((EXIT_MARK_OFFSET,) if joining else
                                 (-EXIT_MARK_OFFSET,EXIT_MARK_OFFSET)):
                        aa=max(ROAD_EDGE,abs(a)+edge);bb=max(ROAD_EDGE,abs(b)+edge)
                        if aa>ROAD_EDGE or bb>ROAD_EDGE:
                            polygon(painter,(view.point(self.side*(aa-.06),lo),view.point(self.side*(aa+.06),lo),
                                view.point(self.side*(bb+.06),hi),view.point(self.side*(bb-.06),hi)),line)
                    if self.is_service_exit(site):
                        self.draw_service_ground(painter,view,lo,hi,site,asphalt,line)
            strip(painter,view,lo,hi,-MEDIAN,MEDIAN,median)
            for x,z,forward,beam_range,strength in beams:
                travel=d-z if forward else z-d
                if not 0<travel<beam_range:
                    continue
                alpha=round(44*max(.04,1-day)*(1-travel/beam_range)**1.6*strength)
                left,right=(MEDIAN,ROAD_EDGE) if x>0 else (-ROAD_EDGE,-MEDIAN)
                spread=.35+travel*.045
                for lamp in (-.64,.64):
                    for spread_factor,intensity in ((1.35,.20),(1.0,.38),(.65,.42)):
                        l=max(left,x+lamp-spread*spread_factor)
                        r=min(right,x+lamp+spread*spread_factor)
                        if r>l:
                            strip(painter,view,lo,hi,l,r,QColor(255,244,204,round(alpha*intensity)))
            for x in (-ROAD_EDGE,-MEDIAN,MEDIAN,ROAD_EDGE):
                if open_exit and x==self.side*ROAD_EDGE:
                    continue
                strip(painter,view,lo,hi,x-.065,x+.065,line)
            for n in range(math.floor((view.distance+lo)/12),math.floor((view.distance+hi)/12)+1):
                a=max(lo,n*12-view.distance)
                b=min(hi,n*12+5-view.distance)
                if b>a:
                    for x in (-MEDIAN-LANE_WIDTH,MEDIAN+LANE_WIDTH):
                        strip(painter,view,a,b,x-.07,x+.07,line)
            self.median_barrier(painter,view,lo,hi,day,haze)
            if valley is not None:
                self.draw_valley_rails(painter,view,lo,hi,day,haze)
            if inside:
                self.rolling_tunnel_slice(painter,view,lo,hi,day,haze,extent)
            if lo in portals:
                self.rolling_portal(painter,view,lo,day,haze,extent)
            if self.mode=="rolling":
                painter.setRenderHint(QPainter.RenderHint.Antialiasing,True)
                while cursor<len(objects) and objects[cursor][0]>=lo:
                    item=objects[cursor]
                    if not inside or item[1] in ("car","ego"):
                        self.draw_scene_object(painter,view,item,.18 if inside else day,haze)
                    cursor+=1
                painter.setRenderHint(QPainter.RenderHint.Antialiasing,False)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        if self.mode=="rolling":
            for item in objects[cursor:]:
                if item[1] in ("car","exit_car","truck","bus","ambulance"):
                    self.draw_scene_object(painter,view,item,day,haze)
        self.draw_barrier_foreground(painter,view,day,haze)
    def draw_autumn_tree(self,painter,view,d,lateral,height,variant,day,haze,fog):
        from coubicals_driving_view import RearProjection
        if variant==0:
            return HighwayScene.draw_tree(self,painter,view,d,lateral,height,variant,day,haze,fog)
        p=view.point(lateral,d);h=height*view.scale(d)
        if h<1. or p.x()<-h or p.x()>view.width+h:
            return
        x,y=p.x(),p.y()
        world=view.world(d) if isinstance(view,RearProjection) else view.distance+d
        seed=int(round(world))*73856093+int(lateral*10)
        rng=random.Random(seed)
        trunk=mix(mix((29,25,24),(99,74,51),day),haze,fog)
        painter.setPen(QPen(QColor(*trunk),max(.5,h*.045)))
        painter.drawLine(QPointF(x,y),QPointF(x,y-h*.85))
        for side in (-1,1):
            for level in (.42,.59,.72):
                painter.drawLine(QPointF(x,y-h*level),QPointF(x+side*h*(.30-level*.18),y-h*(level+.19)))
        if rng.random()<.30:
            return
        palette=((190,88,35),(213,127,40),(158,63,34),(193,151,63))
        for dx,dy,rx,ry in ((-.14,.54,.24,.25),(.12,.58,.25,.27),(0,.77,.24,.23)):
            color=mix(mix((58,35,27),rng.choice(palette),day),haze,fog)
            painter.setBrush(QColor(*color));painter.setPen(Qt.PenStyle.NoPen)
            painter.drawEllipse(QPointF(x+dx*h,y-dy*h),rx*h,ry*h)
    def draw_winter_tree(self,painter,view,d,lateral,height,variant,day,haze,fog):
        p=view.point(lateral,d)
        h=height*view.scale(d)
        if p.x()<-h or p.x()>view.width+h:
            return
        x,y=p.x(),p.y()
        trunk=mix(self.winter_color(mix((28,45,65),(142,137,129),day),day,.2),haze,fog)
        shade=mix(self.winter_color(mix((63,85,117),(211,222,230),day),day,.30),haze,fog)
        snow=mix(self.winter_color(mix((104,129,161),(250,252,255),day),day,.23),haze,fog)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(*trunk))
        painter.drawRect(QRectF(x-.037*h,y-.62*h,.074*h,.62*h))
        if variant==0:
            for level in range(3):
                bottom=y-h*(.24+level*.19)
                half=h*(.29-level*.057)
                top=bottom-.44*h
                polygon(painter,(QPointF(x,top),QPointF(x-half,bottom),QPointF(x+half,bottom)),shade)
                polygon(painter,(QPointF(x,top),QPointF(x-half*.88,bottom-.035*h),
                                 QPointF(x+half*.77,bottom-.075*h)),snow)
        else:
            for dx,dy,rx,ry in ((-.14,.54,.24,.25),(.12,.58,.25,.27),(0,.77,.24,.23)):
                painter.setBrush(QColor(*shade))
                painter.drawEllipse(QPointF(x+dx*h,y-dy*h),rx*h,ry*h)
                painter.setBrush(QColor(*snow))
                painter.drawEllipse(QPointF(x+dx*h,y-(dy+.055)*h),rx*h*.89,ry*h*.83)
    @staticmethod
    def tunnel_arch(outer=False):
        radius,spring,rise=(12.5,3.8,5.7) if outer else (11.,3.4,5.1)
        return tuple((radius*math.cos(math.pi-i*math.pi/14),
                      spring+rise*math.sin(math.pi-i*math.pi/14)) for i in range(15))
    def tunnel_hill_profile(self,extent):
        arch=self.tunnel_arch(True)
        side=[(12.5,18.),(30.,22.),(62.,26.),(115.,19.),(210.,10.),
              (min(extent,430.),4.),(extent,0.)]
        side=[(x,z) for x,z in side[:-2] if x<extent]+([(430.,4.)] if extent>430. else [])+[(extent,0.)]
        crown=[(x,18.+5.*(1.-(x/12.5)**2)) for x,_ in arch]
        return tuple([(-x,z) for x,z in reversed(side[1:])]+crown+side[1:])
    def rolling_tunnel_slice(self,painter,view,lo,hi,day,haze,extent):
        depth=(lo+hi)/2
        fog=self.depth_fog(depth)
        fade=self.visibility_fade(depth)
        wall=mix(mix((87,87,82),(117,119,117),day*.32),haze,max(fog*.42,fade))
        ceiling=mix(mix((53,56,59),(90,94,93),day*.25),haze,fade)
        rock=mix(mix((42,54,46),(110,119,83),day),haze,fog)
        if self.winter:
            rock=mix(rock,self.winter_tint(day),.62)
        elif self.desert_season:
            rock=mix(rock,mix((53,43,38),(183,138,88),day),.74)
        arch=self.tunnel_arch()
        for x,z in (arch[0],arch[-1]):
            polygon(painter,(view.point(x,lo),view.point(x,hi),
                view.point(x,hi,z),view.point(x,lo,z)),wall)
        for (x,z),(q,t) in zip(arch,arch[1:]):
            polygon(painter,(view.point(x,lo,z),view.point(q,lo,t),
                             view.point(q,hi,t),view.point(x,hi,z)),ceiling)
        if not rolling_tunnel(view.distance):
            profile=self.tunnel_hill_profile(extent)
            for i,((x,z),(q,t)) in enumerate(zip(profile,profile[1:])):
                color=mix(rock,(72,87,61),.065*(i%3))
                polygon(painter,(view.point(x,lo,z),view.point(q,lo,t),
                    view.point(q,hi,t),view.point(x,hi,z)),color)
            return
        if hasattr(view,"world"):
            return
        for n in range(math.ceil((view.distance+lo)/18),math.ceil((view.distance+hi)/18)):
            d=n*18-view.distance
            for x in (-5.0,5.0):
                z=3.4+5.1*math.sqrt(1-(x/11.)**2)-.08
                c=view.point(x,d,z)
                radius=max(.6,view.scale(d)*.22)
                painter.setPen(Qt.PenStyle.NoPen)
                painter.setBrush(QColor(*mix((255,230,174),haze,fade)))
                painter.drawEllipse(c,radius*2,radius*.62)
    def rolling_portal(self,painter,view,d,day,haze,extent):
        fog=self.depth_fog(d)
        concrete=mix(mix((100,104,108),(170,172,168),day),haze,fog)
        terrain=mix(mix((42,54,46),(110,119,83),day),haze,fog)
        if self.winter:
            terrain=mix(terrain,self.winter_tint(day),.62)
        elif self.desert_season:
            terrain=mix(terrain,mix((53,43,38),(183,138,88),day),.74)
        inner,outer=self.tunnel_arch(),self.tunnel_arch(True)
        profile=self.tunnel_hill_profile(extent)
        for (a,z),(b,t),(c,u),(e,v) in zip(inner,inner[1:],outer,outer[1:]):
            polygon(painter,(view.point(a,d,z),view.point(b,d,t),
                             view.point(e,d,v),view.point(c,d,u)),concrete)
        for a,b in ((inner[0],outer[0]),(inner[-1],outer[-1])):
            x,z=a;q,t=b
            polygon(painter,(view.point(x,d),view.point(q,d),
                             view.point(q,d,t),view.point(x,d,z)),concrete)
        for (x,z),(q,t) in zip(profile,profile[1:]):
            if x>=-12.5-1e-6 and q<=12.5+1e-6:
                low=3.8+5.7*math.sqrt(max(0.,1-(x/12.5)**2))
                high=3.8+5.7*math.sqrt(max(0.,1-(q/12.5)**2))
                polygon(painter,(view.point(x,d,low),view.point(q,d,high),
                                 view.point(q,d,t),view.point(x,d,z)),terrain)
            else:
                polygon(painter,(view.point(x,d),view.point(q,d),
                                 view.point(q,d,t),view.point(x,d,z)),terrain)
    def draw_valley_slice(self,painter,view,lo,hi,site,extent,day,haze,reverse=False):
        world=view.world if reverse else lambda d:view.distance+d
        a,b=valley_floor(world(lo),site),valley_floor(world(hi),site)
        fog=self.depth_fog((lo+hi)/2)
        ground=mix(mix((41,49,43),(106,126,77),day),haze,fog)
        water=mix(mix((10,26,43),(38,106,143),day),haze,fog)
        if self.desert_season:
            ground=mix(ground,mix((55,44,40),(182,139,92),day),.80)
        if self.winter:
            ground=self.winter_color(mix(ground,(230,238,248),day*.68),day,.25)
            water=self.winter_color(water,day,.22)
        river=abs(world((lo+hi)/2)-site)<=VALLEY_WATER_HALF
        color=water if river else ground
        polygon(painter,(view.point(-extent,lo,a),view.point(extent,lo,a),
                         view.point(extent,hi,b),view.point(-extent,hi,b)),color)
        concrete=mix(mix((56,62,64),(153,153,146),day),haze,fog)
        for offset in (-150.,-75.,0.,75.,150.):
            depth=(view.distance-(site+offset)) if reverse else (site+offset-view.distance)
            left,right=max(lo,depth-2.),min(hi,depth+2.)
            if right>left:
                z=valley_floor(site+offset,site)-1.
                for side in (-1,1):
                    solid_box(painter,view,side*5.-1.4,side*5.+1.4,left,right,z,-1.2,concrete)
        solid_box(painter,view,-SHOULDER,SHOULDER,lo,hi,-1.2,0.,concrete)
    def draw_valley_rails(self,painter,view,lo,hi,day,haze):
        from coubicals_driving_view import RearProjection
        world=view.world if isinstance(view,RearProjection) else lambda d:view.distance+d
        site=valley_at(world((lo+hi)/2),2.)
        if site is not None:
            steel=mix(mix((48,55,64),(175,183,187),day),haze,self.depth_fog((lo+hi)/2))
            def cable(w):
                q=abs(w-site)
                if q<=130.:return 7.+19.*(q/130.)**2
                return 26.*max(0.,(VALLEY_HALF-q)/(VALLEY_HALF-130.))
            for x in (-SHOULDER,SHOULDER):
                painter.setPen(QPen(QColor(*steel),max(.65,view.scale((lo+hi)/2)*.24)))
                painter.drawLine(view.point(x,lo,cable(world(lo))),view.point(x,hi,cable(world(hi))))
                for n in range(math.ceil(min(world(lo),world(hi))/12),math.floor(max(world(lo),world(hi))/12)+1):
                    w=n*12
                    d=view.distance-w if isinstance(view,RearProjection) else w-view.distance
                    if not lo<=d<hi:
                        continue
                    painter.drawLine(view.point(x,d,.8),view.point(x,d,cable(w)))
                for offset in (-130.,130.):
                    d=view.distance-(site+offset) if isinstance(view,RearProjection) else site+offset-view.distance
                    a,b=max(lo,d-1.),min(hi,d+1.)
                    if b>a:
                        solid_box(painter,view,x-.8,x+.8,a,b,0.,27.,steel)
        color=mix(mix((59,64,69),(163,167,158),day),haze,self.depth_fog((lo+hi)/2))
        for x in (-SHOULDER,SHOULDER):
            solid_box(painter,view,x-.18,x+.18,lo,hi,0.,.78,color)
    def ship_items(self,position,reach,reverse=False):
        for site in valley_sites(position,reach+VALLEY_HALF):
            for i,offset in enumerate((-48.,48.)):
                world=site+offset
                d=position-world if reverse else world-position
                if 2.<d<reach:
                    direction=1 if i==0 else -1
                    x=direction*(-310.+(self.drive_clock*4.2+155+i*235)%620.)
                    yield d,"ship",x,site,i
    def draw_ship(self,painter,view,d,x,day,haze,index):
        fog=self.depth_fog(d)
        z=-VALLEY_DROP
        direction=1 if index==0 else -1
        color=mix(mix((40,49,60),(34,77,107),day),haze,fog)
        white=mix(mix((68,77,88),(214,221,219),day),haze,fog)
        for side in (-1,1):
            l=max(x-21.,SHOULDER+1.) if side>0 else x-21.
            r=x+21. if side>0 else min(x+21.,-SHOULDER-1.)
            if r<=l:
                continue
            hull_l,hull_r=max(l,x-18.),min(r,x+18.)
            if hull_r>hull_l:
                solid_box(painter,view,hull_l,hull_r,max(view.near,d-3.5),d+3.5,z,z+2.7,color)
            bow=x+direction*18.;tip=x+direction*23.
            if l<=bow<=r and l<=tip<=r and d-3.5>view.near:
                polygon(painter,(view.point(bow,d-3.5,z),view.point(tip,d,z),
                                 view.point(tip,d,z+2.7),view.point(bow,d-3.5,z+2.7)),color)
                polygon(painter,(view.point(bow,d-3.5,z+2.7),view.point(tip,d,z+2.7),
                                 view.point(bow,d+3.5,z+2.7)),mix(color,white,.28))
            for start in (-15.,-5.,5.):
                a=max(l,x+start);b=min(r,x+start+8.)
                if b>a:
                    solid_box(painter,view,a,b,max(view.near,d-2.7),d+2.7,z+2.7,z+5.3,
                              mix(color,(155,93,56),.48))
            a=max(l,x-direction*14.-4.);b=min(r,x-direction*14.+4.)
            if b>a:
                solid_box(painter,view,a,b,max(view.near,d-2.6),d+2.6,z+2.7,z+8.,white)
                if day<.6:
                    small_lamp(painter,view.point((a+b)/2,d,z+7.),view.scale(d),(255,237,182),day,fog,.25)
        stern=x-direction*21.
        if abs(stern)>SHOULDER+2:
            painter.setPen(QPen(QColor(*mix((122,173,187),haze,fog)),max(.5,view.scale(d)*.14)))
            for sign in (-1,1):
                painter.drawLine(view.point(stern,d+sign*2,z+.02),
                                 view.point(stern-direction*26,d+sign*7,z+.02))
    def draw_seaside(self,painter,view,lo,hi,day,haze,extent,reverse=False):
        side=-self.side
        world=view.world if reverse else lambda d:view.distance+d
        def shore(d):return rolling_coast(world(d))
        color=mix(mix((13,29,44),(51,126,159),day),haze,self.depth_fog((lo+hi)/2))
        polygon(painter,(view.point(side*shore(lo),lo),view.point(side*extent,lo),
                         view.point(side*extent,hi),view.point(side*shore(hi),hi)),color)
    def draw_rolling_lake(self,painter,view,lo,hi,day,haze):
        a,b=rolling_lake(view.distance+lo),rolling_lake(view.distance+hi)
        if max(a,b)<=0:
            return
        fog=self.depth_fog((lo+hi)/2)
        water=mix(mix((10,26,40),(42,122,166),day),haze,fog)
        shore=mix(mix((54,58,56),(155,159,117),day),haze,fog)
        if self.winter:
            shore=mix(shore,self.winter_tint(day),.8)
            water=self.winter_color(water,day,.30)
        fade=self.visibility_fade((lo+hi)/2)
        water,shore=mix(water,haze,fade),mix(shore,haze,fade)
        x=29.
        side=-self.side
        polygon(painter,(view.point(side*x,lo),view.point(side*(x+a),lo),
            view.point(side*(x+b),hi),view.point(side*x,hi)),water)
        strip(painter,view,lo,hi,*sorted((side*(x+1.6),side*x)),shore)
        if lo<180 and min(a,b)>12:
            d=(lo+hi)/2
            for n in range(3):
                x=side*(35+min(a,b)*(.16+.27*n))
                painter.setPen(QPen(QColor(*mix(water,(180,213,225),day*.27)),.8))
                painter.drawLine(view.point(x,d),view.point(x+side*4,d))
    def draw_sheep(self,painter,view,d,x,index,day,haze,fog):
        wool=mix(mix((106,110,117),(239,234,216),day),haze,fog)
        leg=mix((49,45,43),haze,fog)
        for dx in (-.35,.35):
            for dz in (-.31,.31):
                solid_box(painter,view,x+dx-.06,x+dx+.06,d+dz,d+dz+.12,0,.54,leg)
        solid_box(painter,view,x-.55,x+.55,d-.38,d+.38,.42,1.08,wool)
        p=view.point(x+(.65 if index%2 else -.65),d,.83)
        r=max(.45,view.scale(d)*.23)
        painter.setBrush(QColor(*leg));painter.setPen(Qt.PenStyle.NoPen)
        painter.drawEllipse(p,r,r*1.1)
    def city_access(self,world):
        return self.mode=="normal" and super().city_access(world)
    def exit_worlds(self,position,reach):
        first=math.floor((position-EXIT_LENGTH-1100.)/2500.)
        last=math.floor((position+reach-1100.)/2500.)
        for k in range(first,last+1):
            site=k*2500.+1100.
            if self.exit_site_allowed(site,self.rail_seed):
                yield site
    @lru_cache(maxsize=256)
    def exit_site_allowed(self,site,rail_seed):
        if any(rolling_tunnel(site+d,40) or rolling_lake(site+d) or rolling_sheep(site+d)
               or valley_at(site+d,45) is not None or work_ahead(site+d,WORK_NOTICE+70) is not None
               for d in range(0,int(EXIT_LENGTH)+1,30)):
            return False
        if any(site-170.<b<site+EXIT_LENGTH+170.
               for b in self.bridge_worlds(site+EXIT_LENGTH/2,EXIT_LENGTH+200.)):
            return False
        if any(site-80.<v<site+EXIT_LENGTH+80.
               for v in self.village_worlds(site+EXIT_LENGTH/2,EXIT_LENGTH+200.)):
            return False
        return self.exit_notice_distance(site,rail_seed) is not None
    def exit_lateral(self,world,site):
        offset=service_offset(world,site) if self.is_service_exit(site) else exit_offset(world,site)
        return self.side*(CAMERA_LANE+offset)
    def exit_joining(self,world,site):
        return service_joining(world,site) if self.is_service_exit(site) else world<site+EXIT_JOIN_END
    @lru_cache(maxsize=32)
    def farm_layout(self,cycle,rail_seed):
        base=cycle*ROLLING_ROUTE
        farms=[]
        for i,anchor in enumerate(range(1800,int(ROLLING_ROUTE)-1000,4000)):
            side=-1 if i%2==0 else 1
            for shift in range(0,961,120):
                for delta in ((0,) if not shift else (-shift,shift)):
                    site=base+anchor+delta
                    if not base+FARM_HALF_LENGTH<site<base+ROLLING_ROUTE-FARM_HALF_LENGTH:
                        continue
                    if (rolling_tunnel(site,FARM_HALF_LENGTH+150) or valley_at(site,FARM_HALF_LENGTH+30) is not None
                            or work_ahead(site,FARM_HALF_LENGTH) is not None):
                        continue
                    if any(base+a<site+FARM_HALF_LENGTH and base+b>site-FARM_HALF_LENGTH
                           for a,b in ROLLING_LAKES) or any(
                               rolling_sheep(site+x) for x in (-FARM_HALF_LENGTH,0,FARM_HALF_LENGTH)):
                        continue
                    if any(self.bridge_worlds(site,FARM_HALF_LENGTH+175)):
                        continue
                    if any(self.village_worlds(site,FARM_HALF_LENGTH+90)):
                        continue
                    if any(e-FARM_HALF_LENGTH<site<e+EXIT_LENGTH+FARM_HALF_LENGTH
                           for e in self.exit_worlds(site-FARM_HALF_LENGTH-EXIT_LENGTH,
                                                     2*FARM_HALF_LENGTH+EXIT_LENGTH)):
                        continue
                    farms.append((site,side,(rail_seed+i+cycle)%3))
                    break
                else:
                    continue
                break
        return tuple(sorted(farms))
    def farm_worlds(self,position,reach):
        first=math.floor((position-reach)/ROLLING_ROUTE)
        last=math.floor((position+reach)/ROLLING_ROUTE)
        for cycle in range(first,last+1):
            for site,side,variant in self.farm_layout(cycle,self.rail_seed):
                if abs(site-position)<=reach:
                    yield site,side,variant
    @staticmethod
    def in_farm(farms,world,side):
        return any(s==side and abs(site-world)<=FARM_HALF_LENGTH
                   for site,s,_ in farms)
    def draw_farm_fields(self,painter,view,lo,hi,farms,day,haze,reverse=False):
        depth=(lo+hi)/2
        world=view.distance-depth if reverse else view.distance+depth
        fog=self.depth_fog(depth)
        for site,side,variant in farms:
            if abs(site-world)>FARM_HALF_LENGTH:
                continue
            palette=((154,130,77),(192,151,98),(103,126,69)) if self.desert_season else ((130,148,69),(176,150,82),(119,90,58))
            for n,(a,b) in enumerate(((17.,51.),(53.,96.),(98.,145.))):
                color=mix((38,42,37),palette[(n+variant)%3],day)
                if self.winter:
                    color=self.winter_color(mix(color,(225,236,246),.75),day,.27)
                color=mix(color,haze,fog)
                left,right=sorted((side*a,side*b))
                strip(painter,view,lo,hi,left,right,color)
                for x in (a+5.,(a+b)/2,b-5.):
                    l,r=sorted((side*(x-.35),side*(x+.35)))
                    strip(painter,view,lo,hi,l,r,mix(color,haze,.12))
    def draw_gabled_house(self,painter,view,near,x,width,height,length,color,day,haze,barn=False,seed=0):
        far=near+length
        if far<=view.near:return
        front=max(view.near,near)
        left,right=x-width/2,x+width/2
        corners=(view.point(left,front),view.point(right,front),
                 view.point(left,far),view.point(right,far))
        if max(p.x() for p in corners)<0 or min(p.x() for p in corners)>view.width:return
        fog=self.depth_fog(front)
        wall=mix(mix((30,34,41),color,day),haze,fog)
        solid_box(painter,view,left,right,front,far,0,height,wall)
        roof=mix((34,39,45),(86,82,72) if barn else (135,74,52),day)
        if self.winter:roof=self.winter_color(mix(roof,(235,242,250),.8),day,.30)
        roof=mix(roof,haze,fog)
        crown=height+width*.24
        ra,rb=view.point(x,front,crown),view.point(x,far,crown)
        lf,lb=view.point(left,front,height),view.point(left,far,height)
        rf,rbb=view.point(right,front,height),view.point(right,far,height)
        visible_left=view.point(x,front).x()>=view.width*.5
        slopes=((lf,ra,rb,lb),(ra,rf,rbb,rb))
        for i in ((1,0) if visible_left else (0,1)):
            polygon(painter,slopes[i],mix(roof,(35,40,44),.15 if i==0 else .03))
        polygon(painter,(lf,rf,ra),wall)
        glass=mix(mix((82,92,108),(54,77,91),day),haze,fog)
        if day<.48 and seed%3!=0:glass=mix(glass,(245,192,103),.55*(1-fog))
        door=width*(.28 if barn else .10)
        if near>=view.near:
            face=max(view.near,near-.015)
            polygon(painter,tuple(view.point(xx,face,zz) for xx,zz in
                ((x-door,0),(x+door,0),(x+door,height*.68 if barn else height*.46),(x-door,height*.68 if barn else height*.46))),mix(wall,(40,49,54),.65))
            if not barn:
                for off in (-.31,.31):
                    center=x+width*off
                    polygon(painter,tuple(view.point(xx,face,zz) for xx,zz in
                        ((center-width*.085,height*.35),(center+width*.085,height*.35),(center+width*.085,height*.68),(center-width*.085,height*.68))),glass)
        if not barn:
            side_x=left-.015 if visible_left else right+.015
            for i in range(3):
                d0=near+length*(.15+i*.30);d1=d0+length*.14
                if d1<=front:continue
                d0=max(front,d0)
                polygon(painter,tuple(view.point(side_x,dd,zz) for dd,zz in
                    ((d0,height*.35),(d1,height*.35),(d1,height*.68),(d0,height*.68))),glass)
    def draw_farm_buildings(self,painter,view,d,side,variant,day,haze,reverse=False):
        barn=((144,76,56),(184,169,130),(120,136,145))[variant%3]
        buildings=((75.,28.,14.,6.,22.,(179,173,148),False),
                   (53.,0.,18.,7.,24.,barn,True),
                   (96.,-9.,9.,5.,12.,(148,145,128),True))
        placements=[]
        for x,offset,width,height,length,color,is_barn in buildings:
            near=d-offset-length if reverse else d+offset
            if near+length>view.near:placements.append((near,side*x,width,height,length,color,is_barn))
        for near,x,width,height,length,color,is_barn in sorted(placements,reverse=True):
            if self.desert_season:
                self.draw_desert_house(painter,view,near,x,width,height,length,variant,day,haze,self.depth_fog(max(view.near,near)))
            else:
                self.draw_gabled_house(painter,view,near,x,width,height,length,color,day,haze,is_barn,variant)
    def draw_service_ground(self,painter,view,lo,hi,site,asphalt,line,reverse=False):
        world=lambda d:view.distance-d if reverse else view.distance+d
        if not SERVICE_FORECOURT_BEGIN<=world((lo+hi)/2)-site<=SERVICE_FORECOURT_END:
            return
        base=CAMERA_LANE+SERVICE_OFFSET
        edge=base+EXIT_HALF_WIDTH-.08
        outer=base+SERVICE_FORECOURT_WIDTH
        parking_edge=base+SERVICE_PARKING_EDGE
        strip(painter,view,lo,hi,*sorted((self.side*edge,self.side*parking_edge)),mix(asphalt,(137,139,139),.22))
        strip(painter,view,lo,hi,*sorted((self.side*parking_edge,self.side*outer)),mix(asphalt,(180,175,161),.65))
        strip(painter,view,lo,hi,*sorted((self.side*(parking_edge-.12),self.side*(parking_edge+.12))),mix(line,(177,178,171),.45))
        strip(painter,view,lo,hi,*sorted((self.side*(outer-.07),self.side*(outer+.07))),line)
        for offset in (177.,187.,203.,211.,221.,231.,241.):
            depth=site+offset-view.distance
            if reverse:depth=-depth
            if lo<=depth<hi:
                a,b=(edge,base+5.0) if offset in (187.,203.) else (base+46.,base+53.)
                painter.setPen(QPen(QColor(*line),max(.55,view.scale(depth)*.065)))
                painter.drawLine(view.point(self.side*a,depth),view.point(self.side*b,depth))
    def service_items(self,view,sites,reach,reverse=False):
        items=[]
        for site in sites:
            if not self.is_service_exit(site):continue
            base=CAMERA_LANE+SERVICE_OFFSET
            rng=random.Random(int(site)*37+539)
            parts=[]
            for q0,q1,kind,offset,halfwidth,index in SERVICE_STRUCTURES:
                if (offset-halfwidth < SERVICE_PARKING_EDGE+SERVICE_BUILDING_MARGIN
                        or offset+halfwidth> SERVICE_FORECOURT_WIDTH):
                    continue
                parts.append((q0,q1,kind,base+offset,index))
            for q in (150.,183.,209.,249.,263.):
                parts.append((q,q+.4,"charge_lamp",base+123.,0))
            for q in (149.,176.,193.,213.,241.,264.):
                parts.append((q,q+.6,"charge_tree",base+130.+rng.uniform(0.,2.),rng.randrange(3)))
            for person in range(6):
                q=165.+(getattr(self,"service_animation",self.drive_clock)*(.55+person*.07)+person*4.2)%25.
                x=base+99.+person%2*.65
                parts.append((q,q+.35,"charge_person",x,person))
            for q,x in ((160.,62.),(174.,72.),(221.,50.),(233.,50.),(180.,50.)):
                parts.append((q-2.3,q+2.3,"charge_car",base+x,rng.randrange(1000,90000)))
            for q0,q1,kind,x,index in parts:
                near,far=(view.distance-site-q1,view.distance-site-q0) if reverse else (site+q0-view.distance,site+q1-view.distance)
                if far>view.near and near<reach:
                    items.append((max(view.near,near),kind,self.side*x,(near,far),index))
        return items
    def draw_service_item(self,painter,view,item,day,haze,reverse=False):
        from coubicals_driving_signs import rolling_translator
        depth,kind,x,span,index=item
        near,far=span
        lo=max(view.near,near)
        if far<=lo:return
        fog=self.depth_fog(depth)
        def shade(color):
            return mix(mix((35,40,49),color,max(.24,day)),haze,fog)
        def box(x0,x1,d0,d1,z0,z1,color):
            solid_box(painter,view,x0,x1,max(lo,d0),min(far,d1),z0,z1,color)
        if kind=="charge_car":
            d=max(lo,(near+far)/2);pos=view.point(x,d)
            vehicle_sprite(painter,pos.x(),pos.y(),view.scale(d),"car",index,day,haze,fog)
            return
        if kind=="charge_tree":
            if self.season=="autumn":
                self.draw_autumn_tree(painter,view,depth,x,5.4+index*.8,index,day,haze,fog)
            elif self.winter:
                self.draw_winter_tree(painter,view,depth,x,5.4+index*.8,index,day,haze,fog)
            elif self.desert_season:
                self.draw_desert_tree(painter,view,depth,x,5.4+index*.8,index,day,haze,fog)
            else:
                HighwayScene.draw_tree(self,painter,view,depth,x,5.4+index*.8,index,day,haze,fog)
            return
        if kind=="charge_lamp":
            self.draw_lamp(painter,view,depth,x,day,haze,fog)
            return
        if kind=="charge_person":
            d=max(lo,(near+far)/2)
            p=view.point(x,d)
            unit=view.scale(d)
            col=shade(((50,98,161),(49,132,73),(160,57,51))[index%3])
            stride=math.sin(getattr(self,"service_animation",self.drive_clock)*5.+index)*unit*.13
            painter.setPen(QPen(QColor(*col),max(.7,unit*.12)))
            for sign in (-1,1):
                painter.drawLine(QPointF(p.x(),p.y()-unit*.75),QPointF(p.x()+sign*(unit*.13+stride),p.y()))
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(*col))
            painter.drawRoundedRect(QRectF(p.x()-unit*.19,p.y()-unit*1.44,unit*.38,unit*.78),1.,1.)
            painter.setBrush(QColor(*shade((177,139,112))))
            painter.drawEllipse(QPointF(p.x(),p.y()-unit*1.58),unit*.13,unit*.13)
            return
        white=shade((229,231,225))
        blue=shade((34,97,163))
        if kind=="charge_canopy":
            for d in (near+.65,far-1.10):
                for off in (-5.1,5.1):
                    box(x+off-.16,x+off+.16,d,d+.45,0.,4.35,white)
            box(x-6.3,x+6.3,near,far,4.2,4.53,white)
            box(x-6.4,x+6.4,near,far,4.53,4.95,blue)
            if day<.48:
                for d in (near+3.,far-3.):
                    if d>=lo:
                        for off in (-3.5,3.5):
                            small_lamp(painter,view.point(x+off,d,4.18),view.scale(d),(255,241,199),day,fog,.32)
        elif kind=="charge_point":
            box(x-.8,x+.8,near,far,0.,.17,shade((162,164,162)))
            box(x-.32,x+.32,near+.30,far-.30,.17,1.76,white)
            box(x-.30,x+.30,near+.24,near+.35,1.02,1.66,shade((36,139,92)))
            box(x-.23,x+.23,near+.20,near+.25,1.22,1.53,shade((22,40,47)))
            if near>=view.near:
                cable=QPainterPath(view.point(x+.30,near+.36,1.15))
                cable.cubicTo(view.point(x+.9,near+.36,.60),view.point(x+.85,near+.36,.14),
                              view.point(x+.32,near+.36,.62))
                painter.setPen(QPen(QColor(*shade((25,29,30))),max(.75,view.scale(near)*.047)))
                painter.drawPath(cable)
        elif kind=="charge_shop":
            box(x-5.8,x+5.8,near,far,0.,3.55,white)
            box(x-6.,x+6.,near,far,3.55,3.95,blue)
            if near>=view.near:
                for offset in (-3.6,0.,3.6):
                    box(x+offset-1.3,x+offset+1.3,near,near+.07,.4,2.7,
                        mix(shade((52,79,91)),(225,193,118),.62*(1-day)))
        elif kind=="charge_restaurant":
            box(x-6.,x+6.,near,far,0.,4.,shade((211,188,153)))
            box(x-6.3,x+6.3,near,far,4.,4.45,shade((113,62,47)))
            for d in (near+2.,near+7.,far-3.):
                box(x-self.side*5.99-.05,x-self.side*5.99+.05,d,d+1.8,.7,2.7,
                    mix(shade((64,87,108)),(240,197,108),.8*(1-day)))
            if near>=view.near:
                a,b=view.point(x-4.8,near,3.8),view.point(x+4.8,near,2.9)
                rect=QRectF(min(a.x(),b.x()),min(a.y(),b.y()),abs(a.x()-b.x()),abs(a.y()-b.y()))
                painter.fillRect(rect,QColor(*shade((112,49,39))))
                painter.setPen(QColor(*shade((255,244,218))))
                if view.scale(near)>3.:
                    painter.drawText(rect,Qt.AlignmentFlag.AlignCenter,rolling_translator()("Restaurant"))
        elif kind=="charge_sign":
            box(x-.12,x+.12,near,far,0.,3.6,white)
            if near>=view.near:
                a,b=view.point(x-2.0,near,4.7),view.point(x+2.0,near,3.1)
                rect=QRectF(min(a.x(),b.x()),min(a.y(),b.y()),abs(a.x()-b.x()),abs(a.y()-b.y()))
                painter.setPen(Qt.PenStyle.NoPen)
                painter.setBrush(QColor(*blue));painter.drawRoundedRect(rect,2.,2.)
                painter.setPen(QColor(255,255,255))
                if view.scale(near)>3.:
                    label=rolling_translator()("Recharge station")
                    font=painter.font();font.setBold(True)
                    font.setPixelSize(max(4,min(40,round(rect.width()/max(1.,len(label)*.62)))))
                    painter.setFont(font)
                    painter.drawText(rect,Qt.AlignmentFlag.AlignCenter,label)
    @staticmethod
    @lru_cache(maxsize=256)
    def bridge_site(seed,group):
        return group*4000+random.Random(seed+(group%25)*18719).uniform(550,3350)
    def bridge_worlds(self,position,reach):
        center=math.floor(position/4000)
        for group in range(center-1,center+2):
            site=self.bridge_site(self.rail_seed,group)
            if (abs(site-position)<=reach and not rolling_tunnel(site,220)
                    and not rolling_lake(site) and not rolling_sheep(site)
                    and valley_at(site,180) is None and work_ahead(site,WORK_NOTICE+180) is None):
                yield site
    def bridge_items(self,view):
        items=[]
        reach=self.forward_range
        for world in self.bridge_worlds(view.distance,reach+10):
            d=world-view.distance
            if d+8>view.near and d<(reach if self.reduced_visibility else reach-8):
                items.append((max(view.near,d),"bridge",0,world,0))
        return items
    @staticmethod
    def bank_strength(world,site):
        if world<site-45:
            return smooth((world-site+145)/100)
        if world>site+55:
            return smooth((site+155-world)/100)
        return 1.
    def draw_bridge_banks(self,painter,view,lo,hi,site,extent,day,haze):
        a=self.bank_strength(view.distance+lo,site)
        b=self.bank_strength(view.distance+hi,site)
        if max(a,b)<=0:
            return
        fog=min(.97,self.depth_fog((lo+hi)/2))
        rock=mix(mix((40,46,49),(137,128,100),day),haze,fog)
        if self.winter:
            rock=mix(rock,self.winter_tint(day),.62)
        elif self.desert_season:
            rock=mix(rock,mix((53,43,38),(183,138,88),day),.74)
        profile=((38.,0.),(46.,8.5),(61.,9.2),(85.,17.),(120.,22.),
                 (180.,27.),(260.,24.),(400.,33.),(650.,29.),(1000.,37.),(extent,34.))
        for side in (-1,1):
            for j,((x0,z0),(x1,z1)) in enumerate(zip(profile,profile[1:])):
                color=mix(mix(rock,(99,112,78),.12+.05*(j%3)),haze,self.visibility_fade((lo+hi)/2))
                polygon(painter,(view.point(side*x0,lo,z0*a),view.point(side*x1,lo,z1*a),
                                 view.point(side*x1,hi,z1*b),view.point(side*x0,hi,z0*b)),color)
    def bridge_train(self,world,d,detailed=False):
        group=math.floor(world/4000)
        if group%2==0:
            return []
        rng=random.Random(self.rail_seed+group*713)
        count=rng.randint(4,7)
        if not 135.<d<450.:
            return []
        direction=1
        center=-155+310*clamp((450.-d)/315.)
        engine=center+13*(count-1)/2
        cars=[]
        for i in range(count):
            x=direction*(engine-13*i)
            l,r=max(-64,x-5.5),min(64,x+5.5)
            if r-l>.2:
                cars.append((l,r,i==0,i==count-1,direction) if detailed else (l,r,i==0))
        return cars
    def draw_bridge(self,painter,view,d,world,day,haze):
        fog=min(.97,self.depth_fog(d))
        deck=mix(mix((58,64,70),(171,170,161),day),haze,fog)
        def box(x0,x1,a,b,z0,z1,color):
            lo,hi=max(view.near,d+a),d+b
            if hi>lo:
                solid_box(painter,view,x0,x1,lo,hi,z0,z1,color)
        for side in (-1,1):
            l,r=sorted((side*45.,side*65.))
            box(l,r,0,8,0,8.5,deck)
            x=side*34
            box(x-1.,x+1.,0,7,0,8.5,deck)
        box(-65,65,0,8,7.2,8.5,deck)
        box(-65,65,.25,.55,8.5,8.74,(95,96,96))
        box(-65,65,7.4,7.7,8.5,8.74,(95,96,96))
        rail=mix(mix((53,58,66),(118,126,133),day),haze,fog)
        for offset in (3.23,4.77):
            box(-65,65,offset-.06,offset+.06,8.5,8.61,rail)
        for l,r,engine,tail,direction in self.bridge_train(world,d,True):
            self.rail_car(painter,view,l,r,d+2,d+6,8.5,day,haze,engine,int(world),tail,direction,across=True)
    def village_worlds(self,position,reach):
        center=math.floor(position/4000)
        for group in range(center-1,center+2):
            rng=random.Random(self.rail_seed+(group%25)*18719)
            bridge=rng.uniform(550,3350)
            site=group*4000+(3000 if bridge<2000 else 900)
            if (abs(site-position)<=reach and not rolling_tunnel(site,220)
                    and not rolling_lake(site) and not rolling_sheep(site)
                    and valley_at(site,180) is None and work_ahead(site,WORK_NOTICE+180) is None):
                yield site
    def draw_village(self,painter,view,d,world,day,haze,reverse=False):
        rng=random.Random(self.rail_seed+int(world))
        houses=[]
        for row in range(3):
            for col in range(3):
                offset=5.+row*16.+rng.uniform(-1.5,1.5)
                x=self.side*(82.+col*23.+rng.uniform(-2.,2.))
                width=rng.uniform(6.,10.);height=rng.uniform(4.5,7.)
                length=rng.uniform(9.,12.)
                near=d-offset-length if reverse else d+offset
                houses.append((near,x,width,height,length,row*3+col))
        for near,x,width,height,length,i in sorted(houses,reverse=True):
            if near+length<=view.near:continue
            if self.desert_season:
                self.draw_desert_house(painter,view,near,x,width,height,length,i,day,haze,self.depth_fog(max(view.near,near)))
            else:
                self.draw_gabled_house(painter,view,near,x,width,height,length,
                    ((179,161,139),(190,175,157),(155,150,143))[i%3],day,haze,False,i)
        if self.desert_season:return
        x=self.side*145.
        near=d-14. if reverse else d
        self.draw_gabled_house(painter,view,near,x,16.,7.,14.,(165,157,137),day,haze,False,7)
        start=d-4. if not reverse else d-4.
        end=start+8.
        if end<=view.near:return
        lo=max(view.near,start)
        stone=mix(mix((44,47,51),(165,157,137),day),haze,self.depth_fog(lo))
        tower=x+self.side*8.
        solid_box(painter,view,tower-4.,tower+4.,lo,end,0,18,stone)
        for offset in (-3.5,-.7,2.1):
            for a,b in ((lo,min(end,lo+.7)),(max(lo,end-.7),end)):
                if b>a:solid_box(painter,view,tower+offset,tower+offset+1.4,a,b,18,19.5,stone)
        if start>=view.near:
            dark=mix(stone,(33,37,42),.63)
            for z,w,h in ((1.,1.25,4.),(12.,.9,3.8)):
                polygon(painter,(view.point(tower-w,start,z),view.point(tower+w,start,z),
                    view.point(tower+w,start,z+h*.66),view.point(tower,start,z+h),
                    view.point(tower-w,start,z+h*.66)),dark)
    def rail_car(self,painter,view,x1,x2,d1,d2,z,day,haze,engine=False,seed=0,tail=False,direction=-1,across=None):
        fog=min(.97,self.depth_fog(d1))
        def shade(c):return mix(mix((37,43,52),c,day),haze,fog)
        solid_box(painter,view,x1,x2,d1,d2,z+.12,z+.72,shade((28,31,34)))
        color=((36,89,166),(187,40,36))[seed%2] if engine else (199,203,207)
        solid_box(painter,view,x1,x2,d1,d2,z+.72,z+3.45,shade(color))
        solid_box(painter,view,x1,x2,d1,d1+.05,z+.74,z+1.05,shade((38,39,42)))
        glass=shade((43,53,64)) if day>=.8 else mix(shade((43,53,64)),(239,205,127),(.8-day)*(1-fog))
        if across is None:
            across=x2-x1>d2-d1
        if across:
            count=max(1,int((x2-x1)/2.6))
            for i in range(count):
                left=x1+(i+.18)*(x2-x1)/count
                right=x1+(i+.77)*(x2-x1)/count
                solid_box(painter,view,left,right,d1,d1+.04,z+2.05,z+2.85,glass)
        else:
            for i in range(4):
                a=d1+.8+i*(d2-d1-1.6)/4
                b=min(d2,a+1.7)
                side=x2 if view.point((x1+x2)/2,d1).x()<view.width/2 else x1
                polygon(painter,[view.point(side,a,z+2.0),view.point(side,b,z+2.0),
                                 view.point(side,b,z+2.83),view.point(side,a,z+2.83)],glass)
            if engine:
                front=d2 if direction>0 else d1
                polygon(painter,[view.point(x1+.4,front,z+2),view.point(x2-.4,front,z+2),
                                 view.point(x2-.4,front,z+2.85),view.point(x1+.4,front,z+2.85)],shade((44,66,79)))
        if day<.85 and (engine or tail):
            tone=(255,245,206) if engine else (255,50,38)
            if across:
                end=x2 if (direction>0)==engine else x1
                for depth in (d1+.45,d2-.45):
                    small_lamp(painter,view.point(end,depth,z+1.25),view.scale(depth),tone,day,fog,.19)
            else:
                depth=d2 if (direction>0)==engine else d1
                for lateral in (x1+.38,x2-.38):
                    small_lamp(painter,view.point(lateral,depth,z+1.35),view.scale(depth),tone,day,fog,.19)
