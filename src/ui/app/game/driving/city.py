"""Connected procedural city with shared intersection reservations and signals."""
import math
from bisect import bisect_right
import random
from functools import lru_cache
from PyQt6.QtCore import QPointF,QRectF,Qt
from PyQt6.QtGui import QBrush,QColor,QLinearGradient,QPen,QRadialGradient
from coubicals_driving_highway import clamp,mix,polygon,car_style,vehicle_sprite,emergency_on_duty
BLOCK=180.
DETAIL_LEVELS={"low":(170.,48.),"medium":(310.,100.),"high":(480.,165.),"far":(750.,230.)}
STREET_SPANS=((125.,190.,145.,240.),(205.,135.,260.,165.))
STREET_PREFIX=tuple(tuple(sum(spans[:i]) for i in range(len(spans)+1)) for spans in STREET_SPANS)
EMERGENCY={"police","ambulance","fire"}
LENGTHS={"car":4.3,"compact":3.6,"suv":4.9,"van":5.3,"bus":11.8,"truck":6.2,"police":4.7,"ambulance":6.1,"fire":8.3,"delivery":5.5}
CURB=4.5
JUNCTION=8.
LANE=1.8
DIAGONAL=math.sqrt(.5)
DIRS=((0,1),(1,0),(0,-1),(-1,0),(DIAGONAL,DIAGONAL),(-DIAGONAL,-DIAGONAL))
OPPOSITE=(2,3,0,1,5,4)
SPUR_LENGTH=86.
ROUND_RADIUS=40.
ROUND_ISLAND=25.
ROUND_ENTRY=41.
ROUND_LANE_RADIUS=32.
ROUND_SPEED=20./3.6
EMERGENCY_SPEED=65./3.6
EMERGENCY_RANGE=80.
ROUND_ENTRY_GAP=5.
ROUND_MERGE_DISTANCE=18.
ROUND_LOOKAHEAD=30.
DEAD_ENTRY=9.5
def opposite(heading):
    return OPPOSITE[heading]
def terminal(node):
    return len(node)==3
def main_node(node):
    return node[:2]
@lru_cache(maxsize=8192)
def junction_radius(node):
    return ROUND_ENTRY if roundabout(node) else DEAD_ENTRY if dead_end(node) else JUNCTION
@lru_cache(maxsize=8192)
def turn_angle(incoming,outgoing):
    f,g=DIRS[incoming],DIRS[outgoing]
    return math.atan2(g[0]*f[1]-g[1]*f[0],g[0]*f[0]+g[1]*f[1])
@lru_cache(maxsize=8192)
def exit_number(incoming,outgoing,side):
    arm=opposite(incoming)
    def angle(h):
        x,z=DIRS[h]
        start=math.atan2(DIRS[arm][1],DIRS[arm][0])
        return (side*(math.atan2(z,x)-start))%math.tau or math.tau
    order=sorted(range(6),key=angle)
    return order.index(outgoing)+1
def add(a,b,k=1.):
    return a[0]+b[0]*k,a[1]+b[1]*k
def right(v):
    return v[1],-v[0]
def axis_world(index,axis):
    prefix=STREET_PREFIX[axis]
    cycle,i=divmod(index,len(prefix)-1)
    return cycle*prefix[-1]+prefix[i]
def axis_cell(value,axis):
    prefix=STREET_PREFIX[axis]
    cycle=math.floor(value/prefix[-1])
    i=bisect_right(prefix,value-cycle*prefix[-1])-1
    return cycle*(len(prefix)-1)+min(i,len(prefix)-2)
def grid_cell(pos):
    return tuple(axis_cell(v,a) for a,v in enumerate(pos))
@lru_cache(maxsize=8192)
def node_world(node):
    pos=axis_world(node[0],0),axis_world(node[1],1)
    return add(pos,DIRS[node[2]],SPUR_LENGTH) if terminal(node) else pos
@lru_cache(maxsize=8192)
def street_length(node,heading):
    a,b=node_world(node),node_world(next_node(node,heading))
    return math.hypot(b[0]-a[0],b[1]-a[1])
def nearest_node(pos):
    cell=grid_cell(pos)
    return tuple(i+int(v-axis_world(i,a)>(axis_world(i+1,a)-axis_world(i,a))/2)
                 for a,(i,v) in enumerate(zip(cell,pos)))
@lru_cache(maxsize=8192)
def roadwork(node,heading):
    if heading>=4 or not road_exists(node,heading):return False
    axis=heading%2
    start=node if heading in (0,1) else next_node(node,heading)
    return (start[0]*17+start[1]*29+axis*7)%13==3
@lru_cache(maxsize=8192)
def next_node(node,heading):
    if terminal(node):return main_node(node)
    if heading>=4:return (*node,heading)
    dx,dz=DIRS[heading]
    return node[0]+dx,node[1]+dz
@lru_cache(maxsize=8192)
def roundabout(node):
    return not terminal(node) and node[0]%2==0 and node[1]%2==0 and (
        (node[0]//2*19+node[1]//2*31)%5==1)
@lru_cache(maxsize=8192)
def pedestrian_circle_centers(cell):
    ix,iz=cell
    return tuple(node_world((ix+dx,iz+dz)) for dx in (-1,0,1) for dz in (-1,0,1)
                 if roundabout((ix+dx,iz+dz)))
def pedestrian_clear(pos):
    for x,z in pedestrian_circle_centers(nearest_node(pos)):
        delta=pos[0]-x,pos[1]-z
        if math.hypot(*delta)<ROUND_RADIUS+1.5:return False
        for heading in (4,5):
            f=DIRS[heading];r=right(f)
            along=delta[0]*f[0]+delta[1]*f[1]
            lateral=delta[0]*r[0]+delta[1]*r[1]
            if 0<along<SPUR_LENGTH and abs(lateral)<CURB+1.2:return False
            if math.hypot(along-SPUR_LENGTH,lateral)<DEAD_ENTRY+1.5:return False
    return True
def sidewalk_limits(node,heading,length):
    dest=next_node(node,heading)
    start=max(13.,junction_radius(node)+3.) if roundabout(node) or dead_end(node) else 13.
    end=length-(max(13.,junction_radius(dest)+3.) if roundabout(dest) or dead_end(dest) else 13.)
    return start,max(start,end)
@lru_cache(maxsize=8192)
def local_arms(node):
    x,z=node
    code=(x*17+z*13)%11
    first=(x//2*7+z//2*3)%4
    if code<4:return (first,)
    if code<9:return tuple(h for h in range(4) if h!=first)
    return tuple(range(4))
@lru_cache(maxsize=8192)
def road_exists(node,heading):
    if terminal(node):return heading==opposite(node[2])
    if heading>=4:return roundabout(node)
    dest=next_node(node,heading)
    for endpoint,arm in ((node,heading),(dest,opposite(heading))):
        if endpoint[0]%2 and endpoint[1]%2 and arm not in local_arms(endpoint):
            return False
    return True
@lru_cache(maxsize=8192)
def road_arms(node):
    return tuple(h for h in range(6) if road_exists(node,h))
@lru_cache(maxsize=8192)
def dead_end(node):
    return terminal(node) or (not roundabout(node) and len(road_arms(node))==1)
@lru_cache(maxsize=8192)
def edge_allowed(node,heading):
    if not road_exists(node,heading):return False
    dest=next_node(node,heading)
    return not (heading in (0,1) and not roundabout(node) and not roundabout(dest)
                and len(road_arms(node))>=3 and len(road_arms(dest))>=3
                and (node[0]*19+node[1]*13+heading*7)%23==7)
@lru_cache(maxsize=8192)
def stop_control(node):
    return not terminal(node) and not dead_end(node) and not roundabout(node) and not signalised(node) and (node[0]+node[1]*3)%3==0
@lru_cache(maxsize=8192)
def signalised(node):
    return not terminal(node) and not roundabout(node) and len(road_arms(node))>=3 and (node[0]*13+node[1]*7)%5 in (0,2,4)
def phase(node,clock):
    return (clock+node[0]*7+node[1]*11)%48.
def signal(node,heading,clock):
    if not signalised(node):
        return 0
    p=phase(node,clock)-24.*(heading%2)
    return 0 if 0.<=p<18. else 1 if 18.<=p<21. else 2
class Crossing:
    def __init__(self,node,heading):
        self.node=node
        self.heading=heading
        self.direction=1
        self.walk=-1.
        self.fade=0.
    def position(self,progress):
        f=DIRS[self.heading]
        return add(add(node_world(self.node),f,-6.),right(f),self.direction*(2*progress-1)*(CURB+.65))
    def advance(self,dt,green,remaining):
        if self.walk>=0.:
            self.walk+=dt/7.
            if self.walk>=1.:
                self.walk=-1.
                self.fade=1.5
        elif self.fade>0.:
            self.fade=max(0.,self.fade-dt)
            if not self.fade:self.direction*=-1
        elif green and remaining>=7.:
            self.walk=0.
def bezier_join(a,b,fa,fb,ka,kb):
    length=math.dist(a,b)*1.24
    p1=add(a,fa,length/5)
    p2=add(add(p1,fa,length/5),ka,length*length/20)
    p4=add(b,fb,-length/5)
    p3=add(add(p4,fb,-length/5),kb,length*length/20)
    controls=(a,p1,p2,p3,p4,b)
    result=[]
    for i in range(49):
        t=i/48;u=1-t
        weights=(u**5,5*t*u**4,10*t*t*u**3,10*t**3*u*u,5*t**4*u,t**5)
        slopes=(u**4,4*t*u**3,6*t*t*u*u,4*t**3*u,t**4)
        pos=tuple(sum(w*p[k] for w,p in zip(weights,controls)) for k in (0,1))
        v=tuple(sum(w*(q[k]-p[k]) for w,p,q in zip(slopes,controls,controls[1:])) for k in (0,1))
        norm=max(1e-9,math.hypot(*v))
        result.append((pos,(v[0]/norm,v[1]/norm)))
    return result
@lru_cache(maxsize=128)
def roundabout_geometry(incoming,outgoing,side,small=False):
    f,g=DIRS[incoming],DIRS[outgoing]
    entry=DEAD_ENTRY if small else ROUND_ENTRY
    radius=5.45 if small else ROUND_LANE_RADIUS
    a=add((-f[0]*entry,-f[1]*entry),right(f),side*LANE)
    b=add((g[0]*entry,g[1]*entry),right(g),side*LANE)
    start=math.atan2(-f[1],-f[0])+side*.27
    end=math.atan2(g[1],g[0])-side*.27
    sweep=(side*(end-start))%math.tau
    def radial(t):return (radius*math.cos(t),radius*math.sin(t))
    def tangent(t):return (-side*math.sin(t),side*math.cos(t))
    def curvature(t):return (-math.cos(t)/radius,-math.sin(t)/radius)
    c,d=radial(start),radial(end)
    samples=bezier_join(a,c,f,tangent(start),(0.,0.),curvature(start))
    steps=max(8,int(math.ceil(sweep*radius/.20)))
    for i in range(1,steps+1):
        angle=start+side*sweep*i/steps
        samples.append((radial(angle),tangent(angle)))
    samples.extend(bezier_join(d,b,tangent(end),g,curvature(end),(0.,0.))[1:])
    points,tangents=zip(*samples)
    lengths=[0.]
    for p,q in zip(points,points[1:]):lengths.append(lengths[-1]+math.dist(p,q))
    return points,tuple(lengths),tangents
def roundabout_route(incoming,outgoing,side,small=False):
    points,lengths,_=roundabout_geometry(incoming,outgoing,side,small)
    return points,lengths
def roundabout_pose(node,incoming,outgoing,side,t):
    points,lengths,tangents=roundabout_geometry(incoming,outgoing,side,dead_end(node))
    distance=clamp(t)*lengths[-1]
    i=min(len(points)-2,max(0,bisect_right(lengths,distance)-1))
    a,b=points[i:i+2]
    fa,fb=tangents[i:i+2]
    size=lengths[i+1]-lengths[i]
    u=clamp((distance-lengths[i])/max(size,1e-9))
    u2=u*u;u3=u2*u
    pos=(0.,0.)
    pos=add(pos,a,2*u3-3*u2+1)
    pos=add(pos,fa,size*(u3-2*u2+u))
    pos=add(pos,b,-2*u3+3*u2)
    pos=add(pos,fb,size*(u3-u2))
    v=add((0.,0.),a,6*u2-6*u)
    v=add(v,fa,size*(3*u2-4*u+1))
    v=add(v,b,-6*u2+6*u)
    v=add(v,fb,size*(3*u2-2*u))
    norm=max(1e-9,math.hypot(*v))
    return add(node_world(node),pos),(v[0]/norm,v[1]/norm)
def curve(node,incoming,outgoing,side,t):
    if roundabout(node) or dead_end(node):return roundabout_pose(node,incoming,outgoing,side,t)
    f,g=DIRS[incoming],DIRS[outgoing]
    c=node_world(node)
    a=add(add(c,f,-JUNCTION),right(f),side*LANE)
    b=add(add(c,g,JUNCTION),right(g),side*LANE)
    p=add(a,f,JUNCTION*.85);q=add(b,g,-JUNCTION*.85)
    u=1.-t
    pos=tuple(u**3*a[i]+3*u*u*t*p[i]+3*u*t*t*q[i]+t**3*b[i] for i in (0,1))
    v=tuple(3*u*u*(p[i]-a[i])+6*u*t*(q[i]-p[i])+3*t*t*(b[i]-q[i]) for i in (0,1))
    norm=max(.001,math.hypot(*v))
    return pos,(v[0]/norm,v[1]/norm)
class CityCar:
    def __init__(self,node,heading,s,kind,index,ego=False):
        self.node=node
        self.heading=heading
        self.s=s
        self.kind=kind
        self.index=index
        self.ego=ego
        self.length=LENGTHS[kind]
        self.emergency=kind in EMERGENCY and not ego and emergency_on_duty(index)
        self.speed=8. if ego else 5.
        self.braking=False
        self.parked=False
        self.turn=None
        self.clearing=None
        self.choices=0
        self.stop_node=None
        self.stop_wait=0.
        self.lateral=0.
        self.yielding=False
    def pose(self,side):
        if self.turn:
            nxt,t=self.turn
            pos,f=curve(next_node(self.node,self.heading),self.heading,nxt,side,t)
            return add(pos,right(f),side*self.lateral),f
        f=DIRS[self.heading]
        return add(add(node_world(self.node),f,self.s),right(f),side*(LANE+self.lateral)),f
    def indicator(self):
        if self.parked:return None
        if self.yielding and not self.turn:
            return getattr(self,"yield_side",1)
        if self.turn:
            heading,t=self.turn
            if roundabout(self.destination()) and t>.70:return None if t>.96 else "exit"
        else:
            if street_length(self.node,self.heading)-self.s-junction_radius(self.destination())>28.:return None
            heading=self.choose()
        angle=turn_angle(self.heading,heading)
        if abs(angle)<.12:return None
        return 1 if angle>0 else -1
    def edge(self):
        return self.node,self.heading
    def destination(self):
        return next_node(self.node,self.heading)
    def choose(self):
        node=self.destination()
        arms=[h for h in road_arms(node) if edge_allowed(node,h)]
        if len(arms)==1:return arms[0]
        choices=[h for h in arms if h!=opposite(self.heading)]
        if not choices:return opposite(self.heading)
        if self.kind in EMERGENCY:
            through=[h for h in choices if not dead_end(next_node(node,h))]
            if through:choices=through
        if roundabout(node) and self.heading<4 and self.kind not in EMERGENCY and (self.choices+self.index)%4==2:
            return 4 if (self.choices+self.index)%8<4 else 5
        turns=(0,0,1,0,1,0,1,0,1,0,0,-1,0,-1,0,-1,0,-1) if self.ego else (0,0,1,-1)
        desired=turns[(self.choices if self.ego else self.index+self.choices*3)%len(turns)]*math.pi/2
        return min(choices,key=lambda h:abs(math.atan2(math.sin(turn_angle(self.heading,h)-desired),
                                                       math.cos(turn_angle(self.heading,h)-desired))))
class City:
    def __init__(self):
        self.clock=0.
        self.distance=0.
        self.side=1
        self.ego=self.create_ego()
        self.cars=[self.ego]
        self.reserved={}
        self.circle_reserved={}
        self.serial=0
        self.spawn_clock=0.
        self.turn_count=0
        self.crossings={0:0,1:0}
        self.red_passes=0
        self.yields=0
        self.hit_regions=[]
        self.inspected=None
        self.inspect_until=0.
        self.pedestrians={}
        self.emergency_approaches=set()
        self.emergency_entry_priority=set()
        self.update_pedestrians(0.)
        self.spawn()
    def create_ego(self):
        return CityCar((0,0),0,20.,"car",0,True)
    def ego_demand(self,energy,fast):
        return (50. if fast else 32.+12.*clamp(energy))/3.6
    def following_distance(self):
        ego=self.ego
        origin,_=ego.pose(self.side)
        candidates=[]
        for car in self.cars:
            if car is ego or car.parked:continue
            pos,forward=car.pose(self.side)
            if math.dist(origin,pos)<=165.:
                candidates.append((car,pos,forward))
        if not candidates:return None
        target=ego.destination()
        outgoing,t=ego.turn if ego.turn else (ego.choose(),0.)
        points=[origin]
        if not ego.turn:
            start,f=curve(target,ego.heading,outgoing,self.side,0.)
            points.append(add(start,right(f),self.side*ego.lateral))
        length=(roundabout_route(ego.heading,outgoing,self.side,dead_end(target))[1][-1]
                if roundabout(target) or dead_end(target) else 2*JUNCTION)
        steps=max(1,math.ceil((1.-t)*length/2.5))
        for i in range(1,steps+1):
            pos,f=curve(target,ego.heading,outgoing,self.side,t+(1.-t)*i/steps)
            points.append(add(pos,right(f),self.side*ego.lateral))
        f=DIRS[outgoing]
        end=add(node_world(target),f,street_length(target,outgoing)-junction_radius(next_node(target,outgoing)))
        points.append(add(end,right(f),self.side*(LANE+ego.lateral)))
        distance=0.
        gaps=[]
        for a,b in zip(points,points[1:]):
            length=math.dist(a,b)
            if length<1.e-6:continue
            f=((b[0]-a[0])/length,(b[1]-a[1])/length)
            for car,pos,forward in candidates:
                delta=(pos[0]-a[0],pos[1]-a[1])
                along=delta[0]*f[0]+delta[1]*f[1]
                lateral=abs(delta[0]*f[1]-delta[1]*f[0])
                if (0.<=along<=length and distance+along>0.
                        and lateral<self.half_width(ego)+self.half_width(car)
                        and f[0]*forward[0]+f[1]*forward[1]>.6):
                    gaps.append(max(0.,distance+along-(ego.length+car.length)/2))
            distance+=length
            if distance>165.:break
        gap=round(min(gaps),6) if gaps else None
        return gap if gap is not None and gap<=150. else None
    def ego_turn_floor(self):
        return 1.
    def inspect(self,x,y):
        for label,points in reversed(self.hit_regions):
            inside=False
            a=points[-1]
            for b in points:
                if (a[1]>y)!=(b[1]>y) and x<(b[0]-a[0])*(y-a[1])/(b[1]-a[1])+a[0]:
                    inside=not inside
                a=b
            if inside:
                self.inspected=label
                self.inspect_until=self.clock+3.
                self.inspect_pos=(x,y)
                return label
        self.inspected=None
        return None
    def draw_inspection(self,painter,width,height,fast=False):
        if not self.inspected or self.clock>=self.inspect_until:return
        label=translator()(self.inspected)
        if self.inspected.startswith("Building sign: "):
            label=translator()("Building sign")+": "+translator()(self.inspected.split(": ",1)[1])
        if self.inspected.startswith("Maximum speed "):
            label=translator()("Maximum speed")+" "+self.inspected.split()[-2]+" km/h"
        from coubicals_driving_view import draw_inspection_label
        x,y=getattr(self,"inspect_pos",(width/2,40.))
        draw_inspection_label(painter,width,height,x,y,label,(self.inspect_until-self.clock)/.6)
    def spawn(self,reduced=False):
        pos,_=self.ego.pose(self.side)
        cx,cz=nearest_node(pos)
        kept=[]
        for c in self.cars:
            cp,_=c.pose(self.side)
            if c.ego or math.hypot(cp[0]-pos[0],cp[1]-pos[1])<BLOCK*3.5:
                kept.append(c)
            else:
                for node in (c.destination(),c.clearing):
                    self.release(node,c)
        self.cars=kept
        rng=random.Random(31243+self.serial*397)
        occupied={c.edge() for c in self.cars if not c.turn}
        target={"low":21,"medium":45,"high":65}.get(getattr(self,"traffic_density",None),21 if reduced else 45)
        for _ in range(160):
            if len(self.cars)>=target:break
            node=(cx+rng.randrange(-2,3),cz+rng.randrange(-2,3))
            heading=rng.randrange(4)
            if (node,heading) in occupied or not edge_allowed(node,heading):continue
            s=rng.uniform(junction_radius(node)+10.,street_length(node,heading)-junction_radius(next_node(node,heading))-10.)
            pp=add(add(node_world(node),DIRS[heading],s),right(DIRS[heading]),self.side*LANE)
            if math.hypot(pp[0]-pos[0],pp[1]-pos[1])<25.:continue
            self.serial+=1
            kind=("police","ambulance","fire")[(self.serial//17)%3] if self.serial%17==0 else ("car","compact","suv","van","bus","truck","car","car")[self.serial%8]
            if kind in EMERGENCY and dead_end(next_node(node,heading)):continue
            self.cars.append(CityCar(node,heading,s,kind,self.serial))
            occupied.add((node,heading))
    @staticmethod
    def half_width(car):
        return 1.24 if car.kind in ("bus","fire","truck") else 1.10 if car.kind in ("ambulance","van","delivery") else 1.01
    def circle_arc(self,car):
        if not car.turn or not roundabout(car.destination()):return False
        pos,_=roundabout_pose(car.destination(),car.heading,car.turn[0],self.side,car.turn[1])
        return abs(math.dist(pos,node_world(car.destination()))-ROUND_LANE_RADIUS)<.8
    def independent_lanes(self,a,b):
        return (a.emergency!=b.emergency and
                abs(a.lateral-b.lateral)>self.half_width(a)+self.half_width(b)+.20)
    def update_emergency_priority(self,dt):
        active=[car for car in self.cars if car.emergency]
        self.emergency_approaches=set()
        targets={}
        yielding=set()
        for e in active:
            node=e.destination()
            if e.turn or street_length(e.node,e.heading)-junction_radius(node)-e.s<EMERGENCY_RANGE:
                self.emergency_approaches.add(node)
            if e.clearing is not None:self.emergency_approaches.add(e.clearing)
            ep,ef=e.pose(self.side)
            for car in self.cars:
                if car is e or car.emergency:continue
                if not car.turn and not e.turn and car.edge()==e.edge():
                    ahead=car.s-e.s
                    if -(car.length+e.length)/2-5.<ahead<EMERGENCY_RANGE:
                        targets[car]=max(targets.get(car,0.),1.4)
                        targets[e]=min(targets.get(e,0.),-1.35)
                        yielding.add(car)
                elif not car.turn and not e.turn and car.edge()==(e.destination(),opposite(e.heading)):
                    if math.dist(ep,car.pose(self.side)[0])<50.:
                        targets[car]=max(targets.get(car,0.),1.4)
                        yielding.add(car)
                elif (car.turn and e.turn and car.destination()==node and roundabout(node)
                      and self.circle_arc(car) and self.circle_arc(e)):
                    cp,cf=car.pose(self.side)
                    ahead=(cp[0]-ep[0])*ef[0]+(cp[1]-ep[1])*ef[1]
                    if -10.<ahead and math.dist(cp,ep)<45.:
                        targets[car]=max(targets.get(car,0.),2.2)
                        targets[e]=min(targets.get(e,0.),-2.2)
                        yielding.add(car)
        for car in self.cars:
            target=targets.get(car,0.)
            if car not in targets and abs(car.lateral)>.05:
                cp,cf=car.pose(self.side)
                for other in self.cars if car.emergency else active:
                    if other is car or other.emergency==car.emergency:continue
                    op,of=other.pose(self.side)
                    if cf[0]*of[0]+cf[1]*of[1]>.8 and math.dist(cp,op)<(car.length+other.length)/2+4.:
                        target=car.lateral;break
            car.lateral+=clamp(target-car.lateral,-1.05*dt,1.05*dt)
            car.yielding=car in yielding
            car.yield_side=self.side
    def emergency_junction_priority(self,groups):
        ready=set()
        for e in self.cars:
            if not e.emergency or e.turn:continue
            node=e.destination()
            if roundabout(node) or self.pedestrian_active(node):continue
            length=street_length(e.node,e.heading)
            line=length-junction_radius(node)
            if line-e.s>EMERGENCY_RANGE:continue
            if not self.entry_clear(node,e.choose(),e):continue
            if any(other is not e and not other.turn and
                   e.s<other.s<=line+.1 and not self.independent_lanes(e,other)
                   for other in groups.get(e.edge(),())):
                continue
            ready.add(node)
        self.emergency_entry_priority=ready
        for node,owner in tuple(self.reserved.items()):
            if owner.turn or owner.clearing==node:continue
            if owner not in self.cars or owner.destination()!=node:
                self.release(node,owner);continue
            stop=street_length(owner.node,owner.heading)-junction_radius(node)-owner.length/2
            if owner.s<=stop+.05 and (not self.entry_clear(node,owner.choose(),owner)
                    or (node in ready and not owner.emergency)):
                self.release(node,owner)
    def pedestrian_green(self,node,heading):
        return (node not in self.emergency_approaches and signalised(node)
                and signal(node,1-heading%2,self.clock)==0)
    def pedestrian_conflict(self,node,incoming,outgoing):
        return any(c.walk>=0. and c.heading in (incoming,opposite(outgoing))
                   for c in self.pedestrians.get(node,()))
    def pedestrian_active(self,node):
        return any(c.walk>=0. for c in self.pedestrians.get(node,()))
    def update_pedestrians(self,dt):
        pos,_=self.ego.pose(self.side)
        cx,cz=nearest_node(pos)
        nearby={(cx+i,cz+j) for i in range(-2,3) for j in range(-2,3)}
        for node in list(self.pedestrians):
            if node not in nearby and not self.pedestrian_active(node):
                del self.pedestrians[node]
        for node in nearby:
            if not signalised(node):continue
            if node not in self.pedestrians:
                self.pedestrians[node]=[Crossing(node,h) for h in range(4) if road_exists(node,opposite(h))]
        for node,cs in self.pedestrians.items():
            reserved=self.reserved.get(node)
            if reserved:
                incoming=reserved.heading if reserved.clearing!=node else None
                outgoing=reserved.turn[0] if reserved.turn else reserved.heading if reserved.clearing==node else reserved.choose()
                blocked=(incoming,opposite(outgoing))
            else:blocked=()
            for c in cs:
                green=self.pedestrian_green(node,c.heading)
                remaining=18.-(phase(node,self.clock)-24.*(1-c.heading%2))
                c.advance(dt,green and c.heading not in blocked,remaining)
    def release(self,node,c):
        if self.reserved.get(node) is c:self.reserved.pop(node,None)
        members=self.circle_reserved.get(node)
        if members is not None:
            members.discard(c)
            if not members:self.circle_reserved.pop(node,None)
    def reserve(self,node,c):
        if roundabout(node):self.circle_reserved.setdefault(node,set()).add(c)
        else:self.reserved[node]=c
    @staticmethod
    def circle_separation(c,other):
        return (c.length+other.length)/2+2.5
    def circle_future(self,node,c,lookahead):
        if c.clearing==node:
            pos,f=c.pose(self.side)
            return add(pos,f,lookahead)
        if c.turn and c.destination()==node:
            out,t=c.turn
            length=roundabout_route(c.heading,out,self.side)[1][-1]
            progress=t*length+lookahead
        else:
            remaining=street_length(c.node,c.heading)-ROUND_ENTRY-c.s
            if lookahead<=remaining:
                pos,f=c.pose(self.side)
                return add(pos,f,lookahead)
            out=c.choose()
            length=roundabout_route(c.heading,out,self.side)[1][-1]
            progress=lookahead-remaining
        pos,f=roundabout_pose(node,c.heading,out,self.side,progress/length)
        pos=add(pos,right(f),self.side*c.lateral)
        return add(pos,DIRS[out],max(0.,progress-length))
    def circle_entry_clear(self,node,c):
        members=self.circle_reserved.get(node,())
        if c in members:return True
        remaining=max(0.,street_length(c.node,c.heading)-ROUND_ENTRY-c.s)
        if remaining>c.length/2+ROUND_ENTRY_GAP+12.:return True
        if not c.emergency and any(o.emergency for o in members):return False
        out=c.choose()
        for other in members:
            if other.clearing==node:continue
            if not other.turn:return False
            length=roundabout_route(other.heading,other.turn[0],self.side)[1][-1]
            if other.turn[1]*length<ROUND_MERGE_DISTANCE:return False
            if other.turn[0]==out and other.turn[1]*length>length-ROUND_MERGE_DISTANCE:return False
        if out>=4:
            spur=next_node(node,out)
            if sum(o is not c and o.edge()==(node,out)
                   for o in self.cars)>=2:return False
        points=[self.circle_future(node,c,remaining+d)
                for d in (-c.length/2,0.,4.,8.,12.,16.,20.)]
        for other in members:
            margin=self.circle_separation(c,other)+1.5
            for d in range(0,int(ROUND_LOOKAHEAD)+1,3):
                op=self.circle_future(node,other,d)
                if any(math.hypot(p[0]-op[0],p[1]-op[1])<margin for p in points):
                    return False
        return True
    def circle_step(self,node,c,out,t,length,step):
        current,_=c.pose(self.side)
        members=[o for o in self.circle_reserved.get(node,()) if o.turn or o.clearing==node]
        members.extend(o for o in self.cars if o is not c and not o.turn
                       and o.edge()==(node,out)
                       and o.s<ROUND_ENTRY+25. and o not in members)
        guards=[]
        for other in members:
            if other is c:continue
            op,of=other.pose(self.side)
            distance=math.hypot(current[0]-op[0],current[1]-op[1])
            margin=self.circle_separation(c,other)
            if self.circle_arc(c) and self.circle_arc(other) and self.independent_lanes(c,other):
                _,cf=c.pose(self.side)
                if cf[0]*of[0]+cf[1]*of[1]>.80:
                    margin=self.half_width(c)+self.half_width(other)+.20
            if distance>margin+step+2.:continue
            guards.append((op,min(margin,distance)))
        if not guards:return step
        def clear(delta):
            pos,f=roundabout_pose(node,c.heading,out,self.side,t+delta/length)
            pos=add(pos,right(f),self.side*c.lateral)
            return all(math.hypot(pos[0]-op[0],pos[1]-op[1])>=margin-1e-7
                       for op,margin in guards)
        if clear(step):return step
        low,high=0.,step
        for _ in range(10):
            mid=(low+high)/2
            if clear(mid):low=mid
            else:high=mid
        return low
    def entry_clear(self,node,heading,c):
        if not edge_allowed(node,heading):return False
        for other in self.cars:
            if other is c:continue
            if (not other.turn and other.edge()==(node,heading)
                    and other.s<junction_radius(node)+(other.length+c.length)/2+5.):
                return False
        return True
    def advance(self,dt,energy,fast,side,reduced):
        if dt<=0:return
        self.side=side
        self.clock+=dt
        if self.clock>=self.spawn_clock:
            self.spawn(reduced);self.spawn_clock=self.clock+1.5
        self.update_emergency_priority(dt)
        self.update_pedestrians(dt)
        groups={}
        for car in self.cars:
            groups.setdefault(car.edge(),[]).append(car)
        self.emergency_junction_priority(groups)
        steps=sorted(self.cars,key=lambda c:(c.turn is None,c.clearing is None,not c.emergency,-c.s,c.index))
        for c in steps:
            oldpos,_=c.pose(self.side)
            old_speed=c.speed
            demand=self.ego_demand(energy,fast) if c.ego else EMERGENCY_SPEED if c.emergency else (38.+c.index%11)/3.6
            if c.yielding and not c.turn and c.clearing is None:
                demand=min(demand,4.0)
            if c.turn:
                nh,t=c.turn
                turning=nh!=c.heading
                circle=roundabout(c.destination())
                bulb=dead_end(c.destination())
                demand=min(demand,ROUND_SPEED if circle else 2.8 if bulb else (6.6 if c.emergency else 5.4) if turning else (10. if c.emergency else 8.))
                if circle and c.yielding and not c.emergency:demand=min(demand,3.)
                floor=0. if circle else self.ego_turn_floor() if c.ego else 1.
                c.speed=max(floor,c.speed+clamp(demand-c.speed,-3.0*dt,2.1*dt))
                length=roundabout_route(c.heading,nh,self.side,bulb)[1][-1] if circle or bulb else 16. if turning else 2*JUNCTION
                step=c.speed*dt
                if circle:
                    step=min(step,ROUND_SPEED*dt)
                    step=self.circle_step(c.destination(),c,nh,t,length,step)
                    c.speed=step/dt
                remaining_turn=(1.-t)*length
                t+=step/length
                if t>=1.:
                    node=c.destination()
                    old_edge=c.edge()
                    c.clearing=node
                    c.node=node;c.heading=nh;c.s=junction_radius(node);c.turn=None;c.choices+=1
                    step=min(step,remaining_turn)
                    if circle:
                        extra=max(0.,(t-1.)*length)
                        for leader in groups.get(c.edge(),()):
                            if leader is not c and leader.s>=c.s:
                                extra=min(extra,max(0.,leader.s-c.s-(leader.length+c.length)/2-3.))
                        c.s+=extra
                        step+=extra
                    c.speed=step/dt
                    groups[old_edge].remove(c)
                    groups.setdefault(c.edge(),[]).append(c)
                    if c.ego and turning:self.turn_count+=1
                else:c.turn=(nh,t)
            else:
                target=c.destination()
                nh=c.choose()
                length=street_length(c.node,c.heading)
                junction=junction_radius(target)
                if roundabout(target) or dead_end(target):
                    remaining=max(0.,length-junction-c.s)
                    demand=min(demand,math.sqrt((ROUND_SPEED if roundabout(target) else 2.8)**2+2*1.7*remaining))
                if c.heading>=4:demand=min(demand,25./3.6)
                conflict=self.pedestrian_active(target) if c.emergency else self.pedestrian_conflict(target,c.heading,nh)
                emergency_access=c.emergency or target not in self.emergency_entry_priority
                state=signal(target,c.heading,self.clock)
                priority=c.emergency and state!=0
                minor=not roundabout(target) and not dead_end(target) and not signalised(target) and c.heading%2!=(target[0]+target[1])%2
                yield_priority=minor and any(not o.turn and o.destination()==target and
                    o.heading%2!=(c.heading%2) and street_length(o.node,o.heading)-o.s<22.
                    and self.entry_clear(target,o.choose(),o)
                    and (not o.emergency or target in self.emergency_entry_priority)
                    for o in self.cars if o is not c)
                mandatory_stop=minor and stop_control(target) and not c.emergency
                if mandatory_stop:
                    if c.stop_node!=target:c.stop_node=target;c.stop_wait=0.
                    if length-junction-c.length/2-c.s<.18 and c.speed<.6:c.stop_wait+=dt
                stop_ready=not mandatory_stop or c.stop_wait>=.6
                if roundabout(target):
                    can_enter=(c in self.circle_reserved.get(target,()) or
                               (self.circle_entry_clear(target,c) and self.entry_clear(target,nh,c)))
                else:
                    can_enter=(self.reserved.get(target) is c or
                               (emergency_access and target not in self.reserved and not conflict and (state==0 or priority) and (not yield_priority or c.emergency) and stop_ready
                                and self.entry_clear(target,nh,c)))
                if conflict and length-junction-c.s<24.:self.yields+=1
                stop_gap=ROUND_ENTRY_GAP if roundabout(target) else 0.
                gap=length-junction-c.s if can_enter else length-junction-c.length/2-stop_gap-c.s
                if street_speed_limit(c.node,c.heading)==30 and not (c.ego and fast):
                    demand=min(demand,30./3.6)
                if roadwork(c.node,c.heading) and .30*length<c.s<.72*length and not (c.ego and fast):
                    demand=min(demand,25./3.6)
                if priority and length-junction-c.s<25.:
                    demand=min(demand,7.)
                for leader in groups.get(c.edge(),()):
                    if leader is c:continue
                    if not leader.turn and self.independent_lanes(c,leader):
                        continue
                    ahead=leader.s
                    if leader.turn:
                        if roundabout(target) or dead_end(target):
                            path_length=roundabout_route(leader.heading,leader.turn[0],self.side,dead_end(target))[1][-1]
                        else:path_length=2*JUNCTION
                        ahead+=leader.turn[1]*path_length
                    if ahead>=c.s:
                        following=ROUND_ENTRY_GAP if roundabout(target) else 3.
                        gap=min(gap,ahead-c.s-(leader.length+c.length)/2-following)
                if can_enter and not roundabout(target) and nh!=c.heading:
                    demand=min(demand,max(4.5,(length-junction-c.s)*.6))
                demand=min(demand,math.sqrt(max(0.,2*2.7*gap))) if not can_enter or gap<length-junction-c.s-.01 else demand
                c.speed=max(0.,c.speed+clamp(demand-c.speed,-3.6*dt,2.1*dt))
                step=min(c.speed*dt,max(0.,gap))
                c.s+=step
                if c.clearing is not None and c.s>=junction_radius(c.clearing)+c.length/2:
                    self.release(c.clearing,c)
                    c.clearing=None
                if can_enter and c.s>=length-junction-c.length/2-stop_gap-.025:
                    if step>1e-6:
                        self.reserve(target,c)
                if c.s>=length-junction-.025 and can_enter:
                    c.s=length-junction
                    self.reserve(target,c)
                    c.turn=(nh,0.)
                    if roundabout(target):c.speed=min(c.speed,ROUND_SPEED)
                    c.stop_node=None;c.stop_wait=0.
                    if state==2 and priority:self.red_passes+=1
                    self.crossings[c.heading%2]+=1
                elif step<c.speed*dt-1e-8:
                    c.speed=step/dt
            c.braking=c.speed<.35 or c.speed<old_speed-.12*dt
            if c.ego:
                self.distance+=step
    @property
    def steering(self):
        if not self.ego.turn:return 0.
        nh,t=self.ego.turn
        angle=turn_angle(self.ego.heading,nh)
        node=self.ego.destination()
        if roundabout(node) or dead_end(node):
            length=roundabout_route(self.ego.heading,nh,self.side,dead_end(node))[1][-1]
            lo=max(0.,t-.5/length);hi=min(1.,t+.5/length)
            _,a=roundabout_pose(node,self.ego.heading,nh,self.side,lo)
            _,b=roundabout_pose(node,self.ego.heading,nh,self.side,hi)
            bend=math.atan2(b[0]*a[1]-b[1]*a[0],a[0]*b[0]+a[1]*b[1])
            return clamp(bend/max(.001,(hi-lo)*length)*400.,-32.,32.)
        return clamp(angle/(math.pi/2),-1.,1.)*32.*math.sin(math.pi*t)
class Camera:
    def __init__(self,city,width,height,reverse=False,detail="medium",season="summer",chase=False):
        self.width=width;self.height=height
        self.reach,self.detail_range=DETAIL_LEVELS[detail]
        self.front_range={"low":10.,"medium":20.,"high":30.,"far":30.}[detail]
        if reverse:self.reach=min(220.,self.reach);self.detail_range=min(80.,self.detail_range)
        self.season=season
        self.city_side=city.side
        self.hits=None if reverse else city.hit_regions
        self.label=None
        self.origin,self.f=city.ego.pose(city.side)
        self.eye_height=2.6 if chase and not reverse else 1.65 if hasattr(city,"walk_pitch") else 1.48
        if chase and not reverse:self.origin=add(self.origin,self.f,-6.0)
        if reverse:self.f=(-self.f[0],-self.f[1])
        elif not hasattr(city,"walk_pitch"):
            yaw=getattr(city,"look_yaw",0.)
            c,s=math.cos(yaw),math.sin(yaw)
            self.f=(self.f[0]*c+self.f[1]*s,self.f[1]*c-self.f[0]*s)
        self.r=right(self.f)
        self.center_y=height*.42+getattr(city,"tire_shake",0.)*min(5.,height*.012)
        self.focal=height*(1.15 if not reverse else 1.4)
        pitch=getattr(city,"walk_pitch",getattr(city,"look_pitch",0.)) if not reverse else 0.
        self.pitch_sin,self.pitch_cos=math.sin(pitch),math.cos(pitch)
        self.horizon=self.center_y+self.focal*math.tan(pitch)
    def local(self,p):
        dx=p[0]-self.origin[0];dz=p[1]-self.origin[1]
        x=dx*self.r[0]+dz*self.r[1]
        z=dx*self.f[0]+dz*self.f[1]
        y=p[2]-self.eye_height
        return x,z*self.pitch_cos+y*self.pitch_sin,self.eye_height+y*self.pitch_cos-z*self.pitch_sin
    def project(self,p):
        x,z,y=p
        return QPointF(self.width*.5+self.focal*x/z,self.center_y+self.focal*(self.eye_height-y)/z)
    def hit(self,points):
        if self.hits is not None and self.label:
            self.hits.append((self.label,tuple((p.x(),p.y()) for p in points)))
    def hit_rect(self,x,y,w,h):
        self.hit((QPointF(x,y),QPointF(x+w,y),QPointF(x+w,y+h),QPointF(x,y+h)))
    def poly(self,painter,pts,color):
        local=[self.local(p) for p in pts]
        clipped=[]
        prev=local[-1]
        for cur in local:
            if (prev[1]>=.7)!=(cur[1]>=.7):
                t=(.7-prev[1])/(cur[1]-prev[1])
                clipped.append(tuple(prev[i]+(cur[i]-prev[i])*t for i in range(3)))
            if cur[1]>=.7:clipped.append(cur)
            prev=cur
        if len(clipped)<3:return
        points=[self.project(p) for p in clipped]
        if max(p.x() for p in points)<0 or min(p.x() for p in points)>self.width:return
        polygon(painter,points,color)
        self.hit(points)
    def wire(self,painter,pts,color):
        local=[self.local(p) for p in pts]
        painter.setPen(QPen(QColor(*color),1.2))
        for a,b in zip(local,local[1:]+local[:1]):
            if a[1]<.7 and b[1]<.7:continue
            if a[1]<.7 or b[1]<.7:
                t=(.7-a[1])/(b[1]-a[1])
                clipped=tuple(a[i]+t*(b[i]-a[i]) for i in range(3))
                if a[1]<.7:a=clipped
                else:b=clipped
            painter.drawLine(self.project(a),self.project(b))
    def depth(self,x,z):
        return self.local((x,z,0))[1]
    def visible(self,pos,radius=1.):
        x,z,_=self.local((*pos,0.))
        return z+radius>.7 and z-radius<self.reach and abs(x)<max(0.,z)*self.width/(2*self.focal)+radius*1.6
    def footprint_depth(self,points):
        local=[self.local((*pos,0.)) for pos in points]
        near=min(v[1] for v in local)
        far=max(v[1] for v in local)
        if far<.7 or near>self.reach:return None
        slope=self.width/(2*self.focal)
        if all(x>max(.7,z)*slope+2. for x,z,_ in local) or all(x<-max(.7,z)*slope-2. for x,z,_ in local):
            return None
        return max(.7,near)
    def vehicle_depth(self,car,pos,f):
        r=right(f);half=car.length/2
        points=[add(add(pos,f,d),r,e) for d,e in ((-half,-1.4),(half,-1.4),(half,1.4),(-half,1.4))]
        return self.footprint_depth(points)
    def close_near_plane(self,painter,footprint,bottom,top,color):
        local=[self.local((*pos,0.)) for pos in footprint]
        xs=[]
        for a,b in zip(local,local[1:]+local[:1]):
            if (a[1]<.7)!=(b[1]<.7):
                t=(.7-a[1])/(b[1]-a[1])
                xs.append(a[0]+(b[0]-a[0])*t)
        if len(xs)<2:return
        left,right_border=min(xs),max(xs)
        lo=-(self.width/2+2.)*.7/self.focal
        hi=-lo
        left=max(left,lo);right_border=min(right_border,hi)
        if left>=right_border:return
        pts=[self.project((x,.7,y)) for x,y in
             ((left,bottom),(right_border,bottom),(right_border,top),(left,top))]
        polygon(painter,pts,color)
        self.hit(pts)
    def ground(self,p,x0,z0,x1,z1,color):
        self.poly(p,((x0,z0,0),(x1,z0,0),(x1,z1,0),(x0,z1,0)),color)
    def box(self,p,x0,z0,x1,z1,h,color,windows=False,style=0,night=False,base=0.):
        v=((x0,z0),(x1,z0),(x1,z1),(x0,z1))
        faces=[]
        for i in range(4):
            a,b=v[i],v[(i+1)%4]
            dx,dz=b[0]-a[0],b[1]-a[1]
            if dx*(self.origin[1]-a[1])-dz*(self.origin[0]-a[0])>=0:continue
            faces.append(((self.depth(*a)+self.depth(*b))*.5,a,b,i))
        roof=mix(color,(78,65,57),.48)
        if windows and style in ("house","church","tower") and h<18.:
            ridge=(z0+z1)/2;peak=h+2.6
            self.poly(p,((x0,z0,h),(x1,z0,h),(x1,ridge,peak),(x0,ridge,peak)),roof)
            self.poly(p,((x0,z1,h),(x1,z1,h),(x1,ridge,peak),(x0,ridge,peak)),mix(roof,(40,40,44),.17))
            self.poly(p,((x0,z0,h),(x0,z1,h),(x0,ridge,peak)),color)
            self.poly(p,((x1,z0,h),(x1,z1,h),(x1,ridge,peak)),color)
        else:
            self.poly(p,tuple((x,z,h) for x,z in v),roof)
        for depth,a,b,i in sorted(faces,reverse=True):
            c=mix(color,(38,40,47),.13 if i%2 else .03)
            def face(l,r,y0,y1,tone):
                self.poly(p,((a[0]+(b[0]-a[0])*l,a[1]+(b[1]-a[1])*l,y0),
                             (a[0]+(b[0]-a[0])*r,a[1]+(b[1]-a[1])*r,y0),
                             (a[0]+(b[0]-a[0])*r,a[1]+(b[1]-a[1])*r,y1),
                             (a[0]+(b[0]-a[0])*l,a[1]+(b[1]-a[1])*l,y1)),tone)
            face(0,1,base,h,c)
            if not windows or depth>self.detail_range*.75:continue
            n=max(2,min(9,int(math.hypot(b[0]-a[0],b[1]-a[1])/6.5)))
            glass=mix((45,63,79),(88,110,121),.45)
            trim=mix(c,(240,232,218),.42)
            floors=range(1,int(h/3.2),2 if h>28. else 1)
            for floor in floors:
                y=floor*3.2
                for j in range(n):
                    l=(j+.21)/n;r=(j+.79)/n
                    face(l,r,y+.47,y+2.03,(151,125,83) if night and (j+floor+i+int(x0))%3==0 else glass)
            for j in range(n):
                l=(j+.14)/n;r=(j+.86)/n
                face(l,r,.32,2.55,glass)
            face(.45,.55,0,2.65,mix(c,(36,42,45),.65))
            face(0,1,h-.32,h,trim)
            if style in ("town hall","museum","bank"):
                for j in range(5):
                    t=.15+j*.175
                    face(t,t+.035,0.,min(h,6.),trim)
            if style=="church":
                face(.44,.56,1.1,5.5,(54,57,65))
            if style=="skyscraper":
                for j in range(1,6):face(j/6-.008,j/6+.008,0,h,(97,126,140))
        self.close_near_plane(p,v,base,h,color)
DISTRICTS=("residential","shops","park","town hall","museum","church","mall",
           "financial","hospital","school","residential","shops","lake","downtown")
@lru_cache(maxsize=8192)
def spur_block(ix,iz):
    return any(roundabout((ix+dx,iz+dz)) for dx in (0,1) for dz in (0,1))
@lru_cache(maxsize=8192)
def district(ix,iz):
    if spur_block(ix,iz):return "park"
    return DISTRICTS[(ix*5+iz*3)%len(DISTRICTS)]
def street_speed_limit(node,heading):
    return 30 if any(district(*main_node(n))=="school"
                     for n in (node,next_node(node,heading))) else 50
def speed_sign_offset(node):
    return max(13.,junction_radius(node)+3.)
@lru_cache(maxsize=300)
def buildings(ix,iz):
    rng=random.Random(ix*8191+iz*17123)
    x,z=node_world((ix,iz));xx,zz=node_world((ix+1,iz+1))
    w,d=xx-x,zz-z
    kind=district(ix,iz)
    result=[]
    if kind in ("park","lake"):return ()
    if kind=="mall":
        return ((x+13,z+16,x+w*.60,z+d*.68,13.,(185,192,196),"mall"),)
    palette=((186,166,141),(174,115,91),(213,203,186),(155,169,174),(188,181,160))
    if kind=="residential":
        for i in range(3):
            for j in range(2):
                a=x+12.+i*(w-20)/3;b=z+13.+j*(d-25)/2
                result.append((a,b,a+min(21.,(w-24)/3-7),b+min(24.,(d-25)/2-12),rng.uniform(6.,9.),rng.choice(palette),"house"))
        return tuple(result)
    if kind in ("town hall","museum","church","hospital","school","financial"):
        style="bank" if kind=="financial" else kind
        ht={"town hall":15.,"museum":12.,"church":14.,"hospital":22.,"school":12.,"financial":21.}[kind]
        result.append((x+15,z+15,x+min(w*.65,65),z+min(d*.58,70),ht,rng.choice(palette),style))
        if kind=="financial":
            result.append((x+w*.61,z+d*.52,x+w-12,z+d-18,52.,(126,157,174),"skyscraper"))
        return tuple(result)
    for a,b in ((.09,.09),(.53,.09),(.09,.53),(.53,.53)):
        if kind=="shops" and (a,b)==(.53,.53):continue
        w0=min(w*.38,58.);d0=min(d*.39,64.)
        height=rng.choice((12.8,16.,19.2,22.4)) if kind=="shops" else rng.choice((35.,48.,66.,78.))
        result.append((x+w*a,z+d*b,x+w*a+w0,z+d*b+d0,height,rng.choice(palette),"shop" if kind=="shops" else "skyscraper"))
    return tuple(result)
@lru_cache(maxsize=300)
def building_signs(ix,iz):
    labels={"shop":"Shop","town hall":"Town hall","museum":"Museum",
            "school":"School","bank":"Bank","hospital":"Hospital",
            "mall":"Mall","church":"Church"}
    x,z=node_world((ix,iz));xx,zz=node_world((ix+1,iz+1))
    candidates=[b for b in buildings(ix,iz) if b[-1] in labels]
    if not candidates:return ()
    x0,z0,x1,z1,_,_,style=candidates[0]
    offset=10.4
    if z0-z<(x0-x)+7:
        target=((x0+x1)/2,z+CURB+.6)
        positions=((x+offset,z+offset),(xx-offset,z+offset))
        f=(0,1)
    else:
        target=(x+CURB+.6,(z0+z1)/2)
        positions=((x+offset,z+offset),(x+offset,zz-offset))
        f=(1,0)
    return tuple((pos,f,target,labels[style]) for pos in positions)
@lru_cache(maxsize=1)
def translator():
    from i18n import I18nModel
    class CityI18n(I18nModel):
        translations={
            "Motorway":("Autoroute","Autobahn","Autostrada","Autopista"),
            "Dead end":("Impasse","Sackgasse","Strada senza uscita","Calle sin salida"),
            "Left":("Gauche","Links","Sinistra","Izquierda"),
            "Right":("Droite","Rechts","Destra","Derecha"),
            "Forward":("Tout droit","Geradeaus","Dritto","Recto"),
            "Exit":("Sortie","Ausfahrt","Uscita","Salida"),
            "Turn around":("Demi-tour","Wenden","Inversione","Cambio de sentido"),
            "Building sign":("Panneau de bâtiment","Gebäudewegweiser","Indicazione edificio","Señal de edificio"),
            "Shop":("Commerce","Geschäft","Negozio","Tienda"),
            "Town hall":("Mairie","Rathaus","Municipio","Ayuntamiento"),
            "Museum":("Musée","Museum","Museo","Museo"),
            "School":("École","Schule","Scuola","Escuela"),
            "Bank":("Banque","Bank","Banca","Banco"),
            "Mall":("Centre commercial","Einkaufszentrum","Centro commerciale","Centro comercial"),
            "Shop A":("Commerce A","Geschäft A","Negozio A","Tienda A"),
            "Roundabout":("Rond-point","Kreisverkehr","Rotatoria","Glorieta"),
            "Fountain":("Fontaine","Springbrunnen","Fontana","Fuente"),
            "Flowerbed":("Massif de fleurs","Blumenbeet","Aiuola","Parterre de flores"),
            "Parking":("Parking","Parkplatz","Parcheggio","Aparcamiento"),
            "Bus stop":("Arrêt de bus","Bushaltestelle","Fermata autobus","Parada de autobús"),
            "No entry":("Sens interdit","Einfahrt verboten","Divieto di accesso","Entrada prohibida"),
            "Airplane":("Avion","Flugzeug","Aereo","Avión"),
            "Centre":("Centre","Zentrum","Centro","Centro"),
            "Delivery":("Livraison","Lieferung","Consegna","Entrega"),
            "Pedestrian":("Piéton","Fußgänger","Pedone","Peatón"),
            "Car":("Voiture","Auto","Auto","Coche"),
            "Bus":("Autobus","Bus","Autobus","Autobús"),
            "Lorry":("Camion","Lkw","Camion","Camión"),
            "Ambulance":("Ambulance","Krankenwagen","Ambulanza","Ambulancia"),
            "Police":("Police","Polizei","Polizia","Policía"),
            "Firefighters":("Pompiers","Feuerwehr","Vigili del fuoco","Bomberos"),
            "Train":("Train","Zug","Treno","Tren"),
            "Church":("Église","Kirche","Chiesa","Iglesia"),
            "House":("Maison","Haus","Casa","Casa"),
            "Hospital":("Hôpital","Krankenhaus","Ospedale","Hospital"),
            "Skyscraper":("Gratte-ciel","Wolkenkratzer","Grattacielo","Rascacielos"),
            "Stop":("Stop","Stopp","Stop","Alto"),
            "Lane priority":("Priorité","Vorfahrt","Precedenza","Prioridad"),
            "Give way":("Cédez le passage","Vorfahrt gewähren","Dare precedenza","Ceda el paso"),
            "Maximum speed":("Vitesse maximale","Höchstgeschwindigkeit","Velocità massima","Velocidad máxima"),
            "Drive forward":("Tout droit","Geradeaus","Dritto","Recto"),
            "Traffic lights":("Feux de circulation","Ampel","Semaforo","Semáforo"),
            "Pedestrian lights":("Feux piétons","Fußgängerampel","Semaforo pedonale","Semáforo peatonal"),
            "Road works":("Travaux","Baustelle","Lavori","Obras"),
            "Tree":("Arbre","Baum","Albero","Árbol"),
            "Street light":("Lampadaire","Straßenlaterne","Lampione","Farola"),
            "Railway bridge":("Pont ferroviaire","Eisenbahnbrücke","Ponte ferroviario","Puente ferroviario"),
            "Park":("Parc","Park","Parco","Parque"),
            "Lake":("Lac","See","Lago","Lago"),
        }
    return CityI18n()
@lru_cache(maxsize=1)
def city_stars():
    rng=random.Random(74192)
    return tuple((rng.uniform(-math.pi,math.pi),rng.uniform(.04,.96),rng.uniform(.26,1.)) for _ in range(240))
def city_sky_landscape(cam,painter,day,haze,season):
    from coubicals_driving_highway_drive import LAUNCH_MOON_PHASE,draw_moon_disc
    angle=math.atan2(cam.f[0],cam.f[1])
    visibility=clamp((.60-day)/.60)
    if visibility:
        painter.setPen(Qt.PenStyle.NoPen)
        for az,elevation,brightness in city_stars():
            diff=(az-angle+math.pi)%math.tau-math.pi
            if abs(diff)>1.15:continue
            x=cam.width/2+math.tan(diff)*cam.focal
            y=cam.height*.43*(1-elevation)+cam.horizon-cam.center_y
            painter.setBrush(QColor(221,233,255,round(240*brightness*visibility)))
            radius=.45+brightness*.85
            painter.drawEllipse(QPointF(x,y),radius,radius)
        diff=(.85-angle+math.pi)%math.tau-math.pi
        if abs(diff)<1.15:
            draw_moon_disc(painter,cam.width/2+math.tan(diff)*cam.focal,cam.height*.105+cam.horizon-cam.center_y,max(4.,cam.height*.029),LAUNCH_MOON_PHASE,visibility)
    for layer in (0,1):
        tone=mix((45,54,71),(144,157,175) if season=="winter" else (162,136,113) if season=="desert" else (116,137,156),day)
        tone=mix(tone,haze,.56 if layer==0 else .30)
        points=[QPointF(0,cam.horizon+1)]
        for i in range(81):
            x=cam.width*i/80
            az=angle+math.atan((x-cam.width/2)/cam.focal)
            ridge=.022+.026*(1+math.sin(az*5+layer*2))+.021*abs(math.sin(az*11+layer*4))+.012*abs(math.sin(az*23))
            points.append(QPointF(x,cam.horizon-cam.height*ridge*(.90 if layer==0 else .62)))
        points.append(QPointF(cam.width,cam.horizon+1))
        polygon(painter,points,tone)
def sky_clouds(cam,painter,day,clock,cover="partial",season="summer"):
    from coubicals_driving_highway_drive import CLOUD_COVER,draw_cloud_deck
    level=CLOUD_COVER[cover]
    if not level:return
    draw_cloud_deck(painter,cam.width,cam.horizon,day,cover,season)
    angle=math.atan2(cam.f[0],cam.f[1])
    rng=random.Random(599)
    for i in range((8,19,32)[level-1]):
        az=rng.uniform(-math.pi,math.pi)+clock*.00045
        diff=(az-angle+math.pi)%math.tau-math.pi
        y=cam.height*.43*(.14+rng.random()*.61)+cam.horizon-cam.center_y
        size=cam.height*rng.uniform(.028,.075)*(1+.22*(level-1))
        if abs(diff)>1.05:continue
        x=cam.width/2+math.tan(diff)*cam.focal
        painter.setPen(Qt.PenStyle.NoPen)
        shade=mix((49,57,76),(226,235,244),day)
        for j in range(5):
            painter.setBrush(QColor(*shade,round((55+level*30)*(.4+.6*day))))
            painter.drawEllipse(QPointF(x+(j-2)*size*.62,y+math.sin(j*1.7)*size*.18),size*.88,size*.43)
def park_tree(cam,painter,pos,height,day,fog):
    x,z=pos
    if cam.season=="desert":
        palm=(int(x*7+z*13)%3)!=0
        if not palm:
            h=height*.55
            cam.box(painter,x-.24,z-.24,x+.24,z+.24,h,(65,118,73))
            for side in (-1,1):
                cam.box(painter,x+side*.7-.20,z-.20,x+side*.7+.20,z+.20,h*.76,(69,124,75))
                cam.box(painter,min(x,x+side*.7),z-.19,max(x,x+side*.7),z+.19,h*.43,(65,118,73))
            return
        cam.box(painter,x-.12,z-.12,x+.12,z+.12,height,mix((63,50,35),(143,107,65),day))
        loc=cam.local((x,z,height))
        if loc[1]<.7:return
        pt=cam.project(loc);sc=cam.focal/loc[1]
        for k in range(7):
            a=k*math.tau/7
            dx=math.cos(a)*height*.42*sc;dy=math.sin(a)*height*.15*sc
            polygon(painter,(pt,QPointF(pt.x()+dx*.58,pt.y()-height*.13*sc+dy*.3),
                QPointF(pt.x()+dx,pt.y()+dy),QPointF(pt.x()+dx*.52,pt.y()+dy*.5)),(72,113,62))
        return
    cam.box(painter,x-.16,z-.16,x+.16,z+.16,height*.65,mix((42,40,36),(112,79,49),day))
    loc=cam.local((x,z,height*.69))
    if loc[1]<.7:return
    pt=cam.project(loc);sc=cam.focal/loc[1]
    cam.hit_rect(pt.x()-sc*height*.46,pt.y()-sc*height*.45,sc*height*.92,sc*height*.9)
    painter.setPen(Qt.PenStyle.NoPen)
    if cam.season=="winter":
        for k in (-1,0,1):
            polygon(painter,(QPointF(pt.x(),pt.y()-height*.4*sc),QPointF(pt.x()+height*.34*sc,pt.y()+height*.22*sc),
                             QPointF(pt.x()-height*.34*sc,pt.y()+height*.22*sc)),mix((47,76,67),(215,230,238),day))
            break
    else:
        for k in (-1,0,1):
            leaf=(183+8*k,100+8*k,43) if cam.season=="autumn" else (63+8*k,112+8*k,61)
            painter.setBrush(QColor(*mix(mix((25,39,33),leaf,day),(171,189,193),fog)))
            painter.drawEllipse(QPointF(pt.x()+k*sc*height*.18,pt.y()-abs(k)*sc*height*.06),
                                sc*height*.27,sc*height*.38)
def distant_airplane(cam,painter,day,clock):
    az=(clock*.0035+.35+math.pi)%math.tau-math.pi
    bearing=math.atan2(cam.f[0],cam.f[1])
    angle=(az-bearing+math.pi)%math.tau-math.pi
    if abs(angle)>.9:return
    x=cam.width/2+math.tan(angle)*cam.focal
    y=cam.horizon*.27
    size=max(1.7,cam.height*.007)
    color=mix((68,77,91),(213,223,227),day)
    cam.label="Airplane"
    pts=tuple(QPointF(x+u*size,y+v*size) for u,v in ((-2.1,0),(-.55,-.16),(.12,-1),(.48,-.9),(.35,-.13),(1.6,-.1),(2.2,0),(1.6,.16),(.27,.2),(-.35,.8),(-.72,.8),(-.24,.15)))
    polygon(painter,pts,color);cam.hit(pts);cam.label=None
    if day<.48 and int(clock*2)%2==0:
        painter.setBrush(QColor(241,63,46));painter.setPen(Qt.PenStyle.NoPen)
        painter.drawEllipse(QPointF(x,y),size*.22,size*.22)
def oval_ground(cam,painter,x,z,rx,rz,color):
    cam.poly(painter,tuple((x+rx*math.cos(i*math.tau/28),z+rz*math.sin(i*math.tau/28),.012) for i in range(28)),color)
def circle_ring(x,z,radius,height,count=24):
    return tuple((x+radius*math.cos(i*math.tau/count),
                  z+radius*math.sin(i*math.tau/count),height) for i in range(count))
def draw_fountain(cam,painter,pos,day,haze,fog,clock):
    x,z=pos
    frozen=cam.season=="winter"
    def tone(night,light):return mix(mix(night,light,day),haze,fog)
    stone=tone((56,64,78),(183,191,184))
    stone_dark=mix(stone,(40,48,54),.18)
    water=tone((34,69,105),(176,216,231) if frozen else (65,153,196))
    rim=circle_ring(x,z,4.8,.85);base=circle_ring(x,z,4.8,0.)
    inner=circle_ring(x,z,4.25,.85)
    for i in range(len(rim)):
        j=(i+1)%len(rim)
        mx=(rim[i][0]+rim[j][0])/2; mz=(rim[i][1]+rim[j][1])/2
        if (mx-x)*(cam.origin[0]-mx)+(mz-z)*(cam.origin[1]-mz)>0:
            cam.poly(painter,(base[i],base[j],rim[j],rim[i]),stone_dark)
    cam.poly(painter,circle_ring(x,z,4.28,.59),water)
    for i in range(len(rim)):
        j=(i+1)%len(rim)
        cam.poly(painter,(rim[i],rim[j],inner[j],inner[i]),stone)
    cam.box(painter,x-.43,z-.43,x+.43,z+.43,1.3,stone)
    if frozen:return
    jet=tone((92,156,194),(184,226,240))
    for k in range(7):
        a=k*math.tau/7
        f=(math.cos(a),math.sin(a))
        for i in range(9):
            u=i/9;v=(i+1)/9
            def point(t):
                return (*add(pos,f,.35+3.45*t),1.25+(.59-1.25)*t+2.35*4*t*(1-t))
            p,q=point(u),point(v)
            w=.037 if (i-int(clock*11)+k)%3 else .065
            r=cam.r
            cam.poly(painter,((p[0]-r[0]*w,p[1]-r[1]*w,p[2]),
                              (p[0]+r[0]*w,p[1]+r[1]*w,p[2]),
                              (q[0]+r[0]*w,q[1]+r[1]*w,q[2]),
                              (q[0]-r[0]*w,q[1]-r[1]*w,q[2])),jet)
    cam.poly(painter,((x-cam.r[0]*.09,z-cam.r[1]*.09,1.3),
                      (x+cam.r[0]*.09,z+cam.r[1]*.09,1.3),
                      (x+cam.r[0]*.045,z+cam.r[1]*.045,3.8+.15*math.sin(clock*4)),
                      (x-cam.r[0]*.045,z-cam.r[1]*.045,3.8+.15*math.sin(clock*4))),jet)
def draw_flower_cluster(cam,painter,pos,size,variant,day,haze,fog):
    x,z=pos
    winter=cam.season=="winter"
    leaves=(181,202,198) if winter else (103,119,63) if cam.season=="desert" else (104,113,48) if cam.season=="autumn" else (58,128,58)
    palette=((236,92,95),(242,195,66),(176,109,221),(246,231,211))
    if cam.season=="autumn":palette=((222,91,46),(235,169,61),(170,74,79),(248,214,129))
    color=mix(mix((49,57,58),leaves,day),haze,fog)
    top=size*.62
    ring=circle_ring(x,z,size,top*.38,10)
    apex=(x,z,top)
    for i,a in enumerate(ring):
        b=ring[(i+1)%len(ring)]
        cam.poly(painter,(a,b,apex),mix(color,(27,41,40),.08*(i%2)))
    if winter:return
    flower=mix(mix((86,63,79),palette[variant%len(palette)],day),haze,fog)
    for i in range(5):
        a=i*math.tau/5
        px=x+size*.46*math.cos(a);pz=z+size*.46*math.sin(a)
        cam.poly(painter,circle_ring(px,pz,size*.19,top*.80,7),flower)
def landscape_circle(cam,painter,node,things,day):
    x,z=node_world(node)
    frozen=cam.season=="winter"
    soil=mix((49,44,42),(222,233,238) if frozen else (131,103,71),day)
    decoration=(node[0]//2+node[1]//2)%3
    fountain=decoration==1
    statue=decoration==2
    if fountain:
        oval_ground(cam,painter,x,z,5.9,5.9,mix((64,67,72),(186,184,171),day))
        if cam.visible((x,z),5.):
            things.append((max(.7,cam.depth(x,z)),14,(x,z)))
    else:
        oval_ground(cam,painter,x,z,7.,7.,soil)
        if statue and cam.visible((x,z),5.):
            things.append((max(.7,cam.depth(x,z)),16,(x,z)))
    rings=((10.8,14,.62),) if fountain or statue else ((4.7,9,.96),(10.8,14,.62))
    for radius,count,size in rings:
        for i in range(count):
            angle=(i+.17*(node[0]+node[1]))*math.tau/count
            pos=(x+radius*math.cos(angle),z+radius*math.sin(angle))
            depth=cam.depth(*pos)
            detailed=depth<cam.detail_range*1.6
            far_bed=mix(soil,(175,189,190) if frozen else
                        ((175,93,76),(211,166,63),(135,94,158),(194,185,158))[i%4],.65*day)
            oval_ground(cam,painter,*pos,size*1.35,size*1.35,soil if detailed else far_bed)
            if detailed and cam.visible(pos,size):
                things.append((max(.7,depth),15,(pos,size,i%4)))
def ray_box_entry(origin,pos,box):
    lo,hi=0.,float("inf")
    for start,end,minimum,maximum in zip(origin,pos,box[:2],box[2:4]):
        d=end-start
        if abs(d)<1e-9:
            if not minimum<=start<=maximum:return None
            continue
        a,b=sorted(((minimum-start)/d,(maximum-start)/d))
        lo=max(lo,a);hi=min(hi,b)
        if hi<lo:return None
    return lo
def pedestrian_paint_depth(cam,pos,depth,building_items):
    adjusted=depth
    for building_depth,box in building_items:
        if box[0]<=pos[0]<=box[2] and box[1]<=pos[1]<=box[3]:return None
        entry=ray_box_entry(cam.origin,pos,box)
        if entry is None:continue
        if entry<1.-1e-5:
            return None
        if entry>=1. and building_depth<=adjusted:
            adjusted=building_depth-.001
    return adjusted
def sign_position(node,heading,side,offset=-12.,lateral=6.):
    return add(add(node_world(node),DIRS[heading],offset),right(DIRS[heading]),side*lateral)
@lru_cache(maxsize=512)
def directions(node,heading):
    result=[]
    for turn,arrow in ((-1,"←"),(1,"→"),(0,"↑")):
        direction=(heading+turn)%4
        cur=node
        distance=12.
        for _ in range(5):
            if not edge_allowed(cur,direction):break
            nxt=next_node(cur,direction)
            distance+=street_length(cur,direction)
            ix,iz=min(cur[0],nxt[0]),min(cur[1],nxt[1])
            options=(district(ix,iz),district(ix-1,iz) if direction%2==0 else district(ix,iz-1))
            for area in options:
                name={"shops":"Shop A","mall":"Mall","hospital":"Hospital","town hall":"Town hall","school":"School"}.get(area)
                if name:
                    result.append((arrow,name,max(50,round(distance/50)*50)))
                    break
            else:
                cur=nxt
                continue
            break
    return tuple(result[:3])
def board(cam,painter,pos,f,h,w,height,color):
    r=right(f)
    pts=tuple((*add(pos,r,x),h+y) for x,y in ((-w/2,-height/2),(w/2,-height/2),(w/2,height/2),(-w/2,height/2)))
    cam.poly(painter,pts,color)
    return cam.local((*pos,h))
def faces_camera(cam,pos,f):
    return (cam.origin[0]-pos[0])*f[0]+(cam.origin[1]-pos[1])*f[1]<-.1
def sign_text(cam,painter,pos,f,h,w,height,text,color=(255,255,255)):
    loc=cam.local((*pos,h))
    if loc[1]<.7 or not faces_camera(cam,pos,f):return
    pt=cam.project(loc);sc=cam.focal/loc[1]
    alignment=abs((cam.origin[0]-pos[0])*f[0]+(cam.origin[1]-pos[1])*f[1])/max(.1,math.hypot(cam.origin[0]-pos[0],cam.origin[1]-pos[1]))
    pixels=w*sc*alignment
    if pixels<14 or height*sc<7:return
    painter.save()
    try:
        font=painter.font();font.setBold(True);font.setPixelSize(max(7,min(30,int(min(height*sc*.72,pixels/max(1.,len(text)))*1.5))))
        painter.setFont(font);painter.setPen(QColor(*color))
        painter.drawText(QRectF(pt.x()-pixels/2,pt.y()-height*sc/2,pixels,height*sc),Qt.AlignmentFlag.AlignCenter,text)
    finally:painter.restore()
def draw_building_sign(cam,painter,pos,f,target,label,day):
    if not faces_camera(cam,pos,f):f=(-f[0],-f[1])
    r=right(f)
    direction=(target[0]-pos[0])*r[0]+(target[1]-pos[1])*r[1]
    arrow="→" if direction>0 else "←"
    x,z=pos
    h=2.15
    cam.box(painter,x-.055,z-.055,x+.055,z+.055,h+.34,(87,94,99))
    board(cam,painter,pos,f,h,3.8,.66,(235,232,218))
    board(cam,painter,pos,f,h,3.69,.55,(31,66,100))
    sign_text(cam,painter,pos,f,h,3.6,.51,f"{arrow} {translator()(label)}")
def street_sign(cam,painter,pos,kind,heading,day,data=()):
    f=DIRS[heading];r=right(f);x,z=pos
    wide=kind=="direction"
    h=2.6 if not wide else 3.05
    cam.box(painter,x-.06,z-.06,x+.06,z+.06,h,(107,111,115))
    front=faces_camera(cam,pos,f)
    if wide:
        height=max(.65,len(data)*.57)
        board(cam,painter,pos,f,h,3.8,height,(30,79,137) if front else (100,103,106))
        if front:
            for i,(arrow,name,distance) in enumerate(data):
                sign_text(cam,painter,pos,f,h+height/2-.285-i*.57,3.65,.53,
                          f"{arrow} {translator()(name)} {distance} m")
        return
    if kind=="motorway":
        from i18n import i18n_culture
        background=(32,125,69) if i18n_culture()=="it" else (28,77,159)
        board(cam,painter,pos,f,h,1.8,1.75,background if front else (108,113,117))
        if front:
            for side in (-1,1):
                cam.poly(painter,tuple((*add(pos,r,side*l),h+y) for l,y in
                    ((.17,.54),(.29,.54),(.68,-.57),(.49,-.57))),(252,252,242))
            board(cam,painter,pos,f,h+.17,1.33,.16,(252,252,242))
        return
    if kind=="roundabout":
        cam.poly(painter,tuple((*add(pos,r,.49*math.cos(i*math.tau/28)),h+.49*math.sin(i*math.tau/28)) for i in range(28)),(37,94,164) if front else (110,113,117))
        if front:
            for i in range(3):
                angle=i*math.tau/3
                for j in range(7):
                    a=angle+j*.22;b=a+.22
                    cam.poly(painter,tuple((*add(pos,r,rr*math.cos(t)),h+rr*math.sin(t)) for rr,t in ((.25,a),(.32,a),(.32,b),(.25,b))),(250,250,242))
                a=angle+1.54
                cam.poly(painter,tuple((*add(pos,r,rr*math.cos(t)),h+rr*math.sin(t)) for rr,t in ((.16,a-.22),(.40,a-.22),(.28,a+.22))),(250,250,242))
        return
    if kind=="dead_end":
        board(cam,painter,pos,f,h,1.05,1.08,(29,82,158) if front else (108,113,117))
        if front:
            board(cam,painter,pos,f,h-.12,.17,.62,(250,248,241))
            board(cam,painter,pos,f,h+.27,.66,.23,(224,42,46))
        return
    if kind in ("parking","bus"):
        board(cam,painter,pos,f,h,.82,.92,(31,89,158) if front else (108,113,117))
        if front:sign_text(cam,painter,pos,f,h,.78,.85,"P" if kind=="parking" else "BUS")
        return
    if kind in ("school","works"):shape=((0.,.50),(-.49,-.40),(.49,-.40))
    elif kind=="yield":shape=((- .49,.40),(.49,.40),(0.,-.50))
    elif kind=="priority":shape=((0,.50),(-.50,0),(0,-.50),(.50,0))
    else:shape=tuple((.48*math.cos(i*math.tau/(8 if kind=="stop" else 24)+math.pi/8),.48*math.sin(i*math.tau/(8 if kind=="stop" else 24)+math.pi/8)) for i in range(8 if kind=="stop" else 24))
    def panel(scale,tone):
        cam.poly(painter,tuple((*add(pos,r,l*scale*1.55),h+v*scale*1.55) for l,v in shape),tone)
    panel(1.,(215,39,39) if front else (111,115,119))
    if not front:return
    if kind in ("30","50","school","works","yield"):panel(.78,(247,244,233))
    elif kind=="priority":panel(1.,(244,239,222));panel(.77,(241,184,39))
    if kind in ("30","50","stop"):
        sign_text(cam,painter,pos,f,h,1.21,1.0,"STOP" if kind=="stop" else kind,(255,255,255) if kind=="stop" else (20,24,29))
    elif kind=="no_entry":
        board(cam,painter,pos,f,h,.70,.15,(250,248,241))
    elif kind in ("school","works"):
        def silhouette(vertices):
            cam.poly(painter,tuple((*add(pos,r,l),h+y) for l,y in vertices),(30,35,39))
        if kind=="school":
            for center,scale in ((-.13,1.),(.13,.76)):
                silhouette(tuple((center+.065*scale*math.cos(i*math.tau/14),.12*scale+.065*scale*math.sin(i*math.tau/14)) for i in range(14)))
                silhouette(tuple((center+l*scale,y*scale) for l,y in ((-.045,.04),(.045,.04),(.07,-.12),(.02,-.12),(.10,-.27),(.04,-.29),(-.025,-.16),(-.08,-.29),(-.13,-.26),(-.06,-.12))))
        else:
            silhouette(tuple((.06+.06*math.cos(i*math.tau/14),.13+.06*math.sin(i*math.tau/14)) for i in range(14)))
            silhouette(((-.02,.08),(.10,.05),(.01,-.09),(.11,-.26),(.055,-.29),(-.06,-.13),(-.11,-.27),(-.17,-.26),(-.12,-.09)))
            silhouette(((-.04,-.04),(.00,-.025),(.23,-.27),(.18,-.29)))
            silhouette(((.08,-.29),(.34,-.29),(.27,-.17)))
def traffic_signal(cam,painter,pos,heading,state):
    f=DIRS[heading];x,z=pos;front=faces_camera(cam,pos,f)
    cam.box(painter,x-.07,z-.07,x+.07,z+.07,3.9,(80,84,86))
    board(cam,painter,pos,f,3.51,.49,1.34,(26,30,34) if front else (65,69,72))
    if not front:return
    r=right(f)
    for i,c in enumerate(((229,42,37),(248,176,35),(40,219,92))):
        y=3.51+(.43-i*.43)
        tone=c if 2-state==i else mix(c,(20,24,27),.87)
        cam.poly(painter,tuple((*add(pos,r,.17*math.cos(k*math.tau/16)),y+.17*math.sin(k*math.tau/16)) for k in range(16)),tone)
        cam.poly(painter,tuple((*add(add(pos,r,l),f,-q),y+.21) for l,q in ((-.23,0),(.23,0),(.23,.18),(-.23,.18))),(23,27,30))
def british_church(cam,painter,b,color,day,haze,fog):
    x,z,xx,zz,h,_,_=b
    stone=mix(color,(168,161,143),.30)
    slate=mix((45,54,67),haze,fog)
    nave=(x+7,z+5,min(xx,x+22),min(zz,z+39))
    a,c,e,g=nave
    tower=(x+3,z+2,x+13,z+12)
    def masonry(bounds,height,arches=True):
        x0,z0,x1,z1=bounds
        cam.box(painter,x0,z0,x1,z1,height,stone)
        corners=((x0,z0),(x1,z0),(x1,z1),(x0,z1))
        for i,u in enumerate(corners):
            v=corners[(i+1)%4]
            dx,dz=v[0]-u[0],v[1]-u[1]
            if dx*(cam.origin[1]-u[1])-dz*(cam.origin[0]-u[0])>=0:continue
            def face(shape,tone):
                cam.poly(painter,tuple((u[0]+dx*l,u[1]+dz*l,y) for l,y in shape),tone)
            if cam.depth((u[0]+v[0])/2,(u[1]+v[1])/2)<cam.detail_range*.75:
                for yy in range(4,int(height),4):face(((0,yy),(1,yy),(1,yy+.065),(0,yy+.065)),mix(stone,(79,76,71),.35))
            for n in range(1,4 if arches else 3):
                center=n/(4 if arches else 3)
                bottom=2.1 if arches else height-8.
                top=height-2. if not arches else min(height-1.,7.5)
                breadth=.065 if arches else .14
                face(((center-breadth,bottom),(center+breadth,bottom),(center+breadth,top-1.6),(center,top),(center-breadth,top-1.6)),mix(stone,(39,48,55),.66))
                if cam.depth((u[0]+v[0])/2,(u[1]+v[1])/2)<cam.detail_range*.45:
                    face(((center-.013,bottom),(center+.013,bottom),(center+.013,top-.7),(center-.013,top-.7)),stone)
    def nave_draw():
        masonry(nave,10.)
        ridge=(a+e)/2
        for edge in (a,e):cam.poly(painter,((edge,c,10.),(edge,g,10.),(ridge,g,15.),(ridge,c,15.)),slate)
        for end in (c,g):cam.poly(painter,((a,end,10.),(e,end,10.),(ridge,end,15.)),stone)
        for zz0 in (c+4.,c+14.,g-4.):
            for xx0 in (a-.35,e-.15):
                cam.box(painter,xx0-.35,zz0-.45,xx0+.35,zz0+.45,7.1,stone)
    def tower_draw():
        masonry(tower,23.,False)
        x0,z0,x1,z1=tower
        for j in range(4):
            q=j*(x1-x0)/4
            for z0a in (z0,z1-.65):cam.box(painter,x0+q,z0a,x0+q+1.35,z0a+.65,25.,stone,base=23.)
            for x0a in (x0,x1-.65):cam.box(painter,x0a,z0+q,x0a+.65,z0+q+1.35,25.,stone,base=23.)
    ordered=sorted(((cam.depth((a+e)/2,(c+g)/2),nave_draw),
                    (cam.depth((tower[0]+tower[2])/2,(tower[1]+tower[3])/2),tower_draw)),key=lambda t:-t[0])
    for _,draw in ordered:draw()
def emergency_beacon(painter,pt,radius,on,fire=False):
    bright=(220,37,35) if fire else (48,125,222)
    painter.setPen(Qt.PenStyle.NoPen)
    if on:
        glow=QRadialGradient(pt,radius*3.8)
        glow.setColorAt(0.,QColor(*bright,105))
        glow.setColorAt(.32,QColor(*bright,55))
        glow.setColorAt(1.,QColor(*bright,0))
        painter.setBrush(QBrush(glow))
        painter.drawEllipse(pt,radius*3.8,radius*3.8)
    painter.setBrush(QColor(*(bright if on else ((99,24,28) if fire else (24,56,110)))))
    painter.drawEllipse(pt,radius,radius*.73)
    if on:
        painter.setBrush(QColor(237,151,147) if fire else QColor(155,191,236))
        painter.drawEllipse(pt,radius*.48,radius*.40)
def indicator_side(car,cam,clock):
    if int(clock*2.7)%2!=0:return None
    side=car.indicator()
    return cam.city_side if side=="exit" else side
def lamp_color(car,forward,indicated,side,day):
    if indicated==side:return (221,151,34)
    if forward:return mix((205,194,163),(138,133,117),day*.50)
    return (224,35,29) if car.braking else mix((151,25,27),(106,40,39),day*.35)
def vehicle(cam,painter,car,pos,f,day,haze,fog,clock=0.):
    loc=cam.local((*pos,0.))
    if loc[1]<.7:return
    foot=cam.project(loc);scale=cam.focal/loc[1]
    alignment=f[0]*cam.f[0]+f[1]*cam.f[1]
    kind=car.kind if car.kind not in ("compact","suv") else "car"
    vehicle_sprite(painter,foot.x(),foot.y(),scale,kind,car.index,day,haze,fog,
                   rear=alignment>=0,ego=car.ego,ego_color=getattr(car,"paint_color",None),light_mode=getattr(car,"light_mode",None),flashing=car.emergency,
                   clock=clock,braking=car.braking,indicator=indicator_side(car,cam,clock))
    cam.hit_rect(foot.x()-scale*1.2,foot.y()-scale*1.8,scale*2.4,scale*1.8)
    gap=max(0.,loc[1]-car.length/2)
    if cam.hits is not None and not car.ego and alignment>.6 and gap<=cam.front_range:
        rect=QRectF(foot.x()-26.,foot.y()-scale*2.1-20.,52.,18.)
        painter.save()
        painter.setBrush(QColor(10,18,24,205));painter.setPen(Qt.PenStyle.NoPen)
        painter.drawRoundedRect(rect,3,3)
        font=painter.font();font.setBold(True);font.setPixelSize(12);painter.setFont(font)
        painter.setPen(QColor("#f87171" if gap<=cam.front_range/3 else "#facc15" if gap<=cam.front_range*2/3 else "#4ade80"))
        painter.drawText(rect,Qt.AlignmentFlag.AlignCenter,f"{math.ceil(gap)} m")
        painter.restore()
def passenger_vehicle(cam,painter,car,pos,f,day,haze,fog,clock):
    vehicle(cam,painter,car,pos,f,day,haze,fog,clock)
def person(cam,painter,pos,walking,age,opacity,day,color_index=0):
    loc=cam.local((*pos,0.))
    if loc[1]<.7:return
    foot=cam.project(loc);scale=cam.focal/loc[1]
    if foot.x()<-scale or foot.x()>cam.width+scale:return
    x,y=foot.x(),foot.y()
    cam.hit_rect(x-scale*.35,y-scale*1.7,scale*.70,scale*1.7)
    tone=mix(((54,104,181),(58,145,91),(172,65,66))[color_index%3],((39,86,165),(38,123,71),(156,49,53))[color_index%3],day)
    stride=math.sin(age*12.)*.24 if walking else .07
    painter.save()
    try:
        painter.setOpacity(1.)
        painter.setPen(QPen(QColor(*tone),max(.65,scale*.105)))
        def stroke(x0,y0,x1,y1):
            painter.drawLine(QPointF(x+x0*scale,y-y0*scale),QPointF(x+x1*scale,y-y1*scale))
        stroke(0,.76,0,1.36)
        stroke(0,.78,stride,0);stroke(0,.78,-stride,0)
        stroke(0,1.19,-stride-.11,.83);stroke(0,1.19,stride+.11,.83)
        painter.setBrush(QColor(*tone));painter.setPen(Qt.PenStyle.NoPen)
        painter.drawEllipse(QPointF(x,y-1.54*scale),.125*scale,.15*scale)
    finally:painter.restore()
def pedestrian_signal(cam,painter,pos,green,facing):
    x,z=pos
    cam.box(painter,x-.035,z-.035,x+.035,z+.035,2.25,(81,83,87))
    if not faces_camera(cam,pos,facing):
        board(cam,painter,pos,facing,2.15,.42,.55,(65,69,72))
        return
    loc=cam.local((x,z,2.15));sc=cam.focal/loc[1];pt=cam.project(loc)
    cam.hit_rect(pt.x()-.2*sc,pt.y()-.25*sc,.4*sc,.5*sc)
    painter.fillRect(QRectF(pt.x()-.16*sc,pt.y()-.21*sc,.32*sc,.42*sc),QColor(21,24,28))
    painter.setPen(QPen(QColor(*((49,240,111) if green else (247,49,48))),max(.6,.039*sc)))
    x,y=pt.x(),pt.y()
    painter.drawEllipse(QPointF(x,y-.10*sc),.036*sc,.036*sc)
    painter.drawLine(QPointF(x,y-.064*sc),QPointF(x,y+.045*sc))
    for sign in (-1,1):
        painter.drawLine(QPointF(x,y+.045*sc),QPointF(x+sign*(.09 if green else .035)*sc,y+.14*sc))
        painter.drawLine(QPointF(x,y-.035*sc),QPointF(x+sign*.085*sc,y+(.005 if green else .055)*sc))
def lamp_pool(cam,painter,pos):
    x,z=pos
    cam.poly(painter,tuple((x+4.*math.cos(i*math.tau/16),z+4.*math.sin(i*math.tau/16),.012)
                           for i in range(16)),QColor(238,205,136,35))
def oriented_ground(cam,painter,origin,f,a,b,l,rgt,tone):
    r=right(f)
    cam.poly(painter,tuple((*add(add(origin,f,q),r,e),.012) for q,e in ((a,l),(b,l),(b,rgt),(a,rgt))),tone)
def parking_area(cam,painter,node,area,things,day,asphalt,line):
    if area not in ("shops","mall","hospital","town hall","school","museum"):return
    x,z=node_world(node);xx,zz=node_world((node[0]+1,node[1]+1));w,d=xx-x,zz-z
    a,b=x+w*.64,xx-12.;c,e=z+d*.60,zz-12.
    if b-a<15 or e-c<15:return
    cam.label="Parking"
    cam.ground(painter,a,c,b,e,asphalt)
    cam.ground(painter,b,c+3,xx-CURB,c+10,asphalt)
    cam.label=None
    for row in (a+3.1,b-3.1):
        for j in range(int((e-c-4)//3.2)):
            z0=c+2.+j*3.2
            cam.ground(painter,row-2.8,z0,row+2.8,z0+.085,line)
            if (j*7+node[0]+node[1]+int(row))%4==0:continue
            pos=(row,z0+1.6);dep=cam.depth(*pos)
            if 1.<dep<cam.reach*.8 and cam.visible(pos,3):
                car=CityCar(node,1,0.,("car","compact","suv")[j%3],abs(int(row*13+z0*41))+100000)
                car.parked=True
                things.append((dep,1,(car,pos,DIRS[1] if row==a+3.1 else DIRS[3])))
    pos=(xx-7.,c+2.);dep=cam.depth(*pos)
    if 1.<dep<cam.reach*.8:things.append((dep,9,(pos,"parking",0 if cam.city_side==1 else 2)))
def bus_stop_mid(node,heading):
    if (node[0]*7+node[1]*11+heading)%6!=0 or not edge_allowed(node,heading) or roadwork(node,heading):
        return None
    length=street_length(node,heading)
    start=junction_radius(node)+20.
    end=length-junction_radius(next_node(node,heading))-20.
    if end<start:return None
    return clamp(length*.34,start,end)
def bus_stop(cam,painter,node,heading,length,things,city,day,asphalt,line):
    mid=bus_stop_mid(node,heading)
    if mid is None:return
    f=DIRS[heading];r=right(f);origin=node_world(node);side=city.side
    shelter=add(add(origin,f,mid),r,side*(CURB+4.5))
    if not cam.visible(shelter,24.):return
    edge=side*CURB
    outer=side*(CURB+3.4)
    cam.label="Bus stop"
    cam.poly(painter,tuple((*add(add(origin,f,q),r,l),.018) for q,l in
        ((mid-17,edge),(mid-11,outer),(mid+11,outer),(mid+17,edge))),asphalt)
    lo,hi=sorted((edge,outer))
    for q in (mid-10.7,mid+10.7):
        oriented_ground(cam,painter,origin,f,q,q+.09,lo,hi,line)
    lo,hi=sorted((side*(CURB+3.38),side*(CURB+3.48)))
    for q in range(-10,11,3):
        oriented_ground(cam,painter,origin,f,mid+q,mid+q+1.6,lo,hi,line)
    lo,hi=sorted((side*(CURB+3.45),side*(CURB+5.9)))
    oriented_ground(cam,painter,origin,f,mid-6,mid+8,lo,hi,mix((64,68,72),(172,175,171),day))
    cam.label=None
    pos=add(add(origin,f,mid),r,side*(CURB+1.75))
    dep=cam.depth(*pos)
    if -LENGTHS["bus"]/2<dep<cam.reach*.8 and cam.visible(pos,LENGTHS["bus"]/2+1.5):
        bus=CityCar(node,heading,mid,"bus",abs(node[0]*337+node[1]*67+heading)+200000)
        bus.parked=True
        things.append((dep,1,(bus,pos,f)))
    dep=cam.depth(*shelter)
    if 1.<dep<cam.reach*.8:things.append((dep,12,(shelter,heading,side)))
    sign=add(add(origin,f,mid-10.),r,side*(CURB+4.2))
    dep=cam.depth(*sign)
    if 1.<dep<cam.reach*.8:things.append((dep,9,(sign,"bus",heading)))
    for k in range(3):
        wait=add(shelter,f,3.8+k*.85);dep=cam.depth(*wait)
        if 1.<dep<cam.reach*.65:things.append((dep,3,(wait,False,0.,1.,k)))
def draw_shelter(cam,painter,pos,heading,side):
    f=DIRS[heading];r=right(f)
    def p(q,l,h):return (*add(add(pos,f,q),r,l),h)
    def slab(q0,q1,l0,l1,z0,z1,tone):
        corners=((q0,l0),(q0,l1),(q1,l1),(q1,l0))
        faces=[]
        for i,(q,l) in enumerate(corners):
            a=p(q,l,z0);b=p(*corners[(i+1)%4],z0)
            dx,dz=b[0]-a[0],b[1]-a[1]
            if dx*(cam.origin[1]-a[1])-dz*(cam.origin[0]-a[0])>=0:continue
            faces.append(((cam.depth(a[0],a[1])+cam.depth(b[0],b[1]))/2,
                (a,b,(b[0],b[1],z1),(a[0],a[1],z1)),tone))
        z=z0 if cam.eye_height<z0 else z1 if cam.eye_height>z1 else None
        if z is not None:
            cam.poly(painter,tuple(p(q,l,z) for q,l in corners),mix(tone,(35,40,44),.18) if z==z0 else tone)
        for _,pts,color in sorted(faces,key=lambda item:-item[0]):cam.poly(painter,pts,color)
    l0,l1=sorted((side*.70,side*.77))
    slab(-2.40,2.40,l0,l1,.25,2.58,(120,164,188))
    for q in (-2.4,2.4):
        slab(q-.045,q+.045,-.70,.70,.25,2.56,(102,143,169))
    for q in (-2.4,2.4):
        for l in (-.72,.72):
            slab(q-.055,q+.055,l-.055,l+.055,0.,2.65,(78,86,91))
    l0,l1=sorted((side*.12,side*.58))
    slab(-1.6,1.6,l0,l1,.45,.54,(132,101,64))
    for q in (-1.35,1.35):
        slab(q-.07,q+.07,l0,l1,.0,.45,(78,86,91))
    slab(-2.7,2.7,-.85,.85,2.62,2.79,(55,84,108))
def draw_route_hint(city,cam,painter):
    if cam.hits is None:return
    c=city.ego
    target=c.destination()
    radius=junction_radius(target)
    remaining=street_length(c.node,c.heading)-c.s-radius
    if c.turn:
        outgoing,progress=c.turn
        start=progress
        fade=clamp((1.-progress)/.28)
    else:
        if remaining>55.:return
        outgoing=c.choose()
        start=0.
        fade=clamp((55.-remaining)/15.)
    if fade<=0:return
    if getattr(painter,"wireframe",False) is True:
        color=QColor(*painter.wire_rgb,round(195*fade))
        painter=painter.raw
    else:color=QColor(45,235,112,round(195*fade))
    if not c.turn:
        f=DIRS[c.heading];r=right(f)
        for distance in (9.,18.,27.,36.):
            if distance>=remaining-2.:break
            pos=add(add(node_world(c.node),f,c.s+distance),r,city.side*LANE)
            route_chevron(cam,painter,pos,f,color)
    for i in range(1,13):
        t=i/13
        if t<=start:continue
        pos,f=curve(target,c.heading,outgoing,city.side,t)
        route_chevron(cam,painter,pos,f,color)
def route_chevron(cam,painter,pos,f,color):
    r=right(f)
    cam.poly(painter,tuple((*add(add(pos,f,d),r,l),.034) for d,l in
        ((-1.10,-.58),(-.38,-.58),(.72,0),(-.38,.58),(-1.10,.58),(-.10,0))),color)
def paint_city(city,painter,width,height,day,reverse=False,ego_lights=None,detail="low",season="summer",chase=False,birds=True,cloud_cover="partial",balloons=()):
    if not reverse:city.hit_regions.clear()
    cam=Camera(city,width,height,reverse,detail,season,chase)
    haze=mix((18,24,35),(176,195,207),day)
    sky=QLinearGradient(0,0,0,cam.horizon);sky.setColorAt(0,QColor(*mix((9,14,27),(107,157,203),day)));sky.setColorAt(1,QColor(*haze))
    painter.fillRect(QRectF(0,0,width,height),sky)
    painter.fillRect(QRectF(0,cam.horizon,width,height-cam.horizon),QColor(*haze))
    city_sky_landscape(cam,painter,day,haze,season)
    painter.save()
    try:
        painter.setClipRect(QRectF(0,0,width,max(0.,cam.horizon)),Qt.ClipOperation.IntersectClip)
        sky_clouds(cam,painter,day,city.clock,cloud_cover,season)
        from coubicals_driving_highway_drive import draw_balloon_field
        draw_balloon_field(painter,width,height,cam.horizon,city.clock,day,haze,balloons,
                           math.atan2(cam.f[0],cam.f[1]),cam.focal)
    finally:painter.restore()
    if birds:
        from coubicals_driving_highway_drive import draw_bird_flocks
        draw_bird_flocks(painter,width,height,cam.horizon,city.clock,day,math.atan2(cam.f[0],cam.f[1]),cam.focal)
    distant_airplane(cam,painter,day,city.clock)
    cx,cz=grid_cell(cam.origin)
    reach=cam.reach
    minx,minz=grid_cell((cam.origin[0]-reach,cam.origin[1]-reach))
    maxx,maxz=grid_cell((cam.origin[0]+reach,cam.origin[1]+reach))
    lowx=axis_world(minx,0);highx=axis_world(maxx+1,0)
    lowz=axis_world(minz,1);highz=axis_world(maxz+1,1)
    asphalt=mix((37,40,47),(79,83,86),day)
    pavement=mix((55,58,65),(230,237,243) if season=="winter" else (204,173,128) if season=="desert" else (174,167,155),day)
    line=mix((125,129,137),(242,238,222),day)
    cam.ground(painter,lowx,lowz,highx,highz,pavement)
    things=[]
    stops=[]
    for ix in range(minx,maxx+2):
        for iz in range(minz,maxz+2):
            node=(ix,iz)
            origin=node_world(node)
            if road_arms(node):
                cam.ground(painter,origin[0]-CURB,origin[1]-CURB,origin[0]+CURB,origin[1]+CURB,asphalt)
            for heading in (0,1):
                if heading==0 and iz>maxz or heading==1 and ix>maxx:continue
                length=street_length(node,heading)
                if road_exists(node,heading):
                    oriented_ground(cam,painter,origin,DIRS[heading],0.,length,-CURB,CURB,asphalt)
                else:
                    green=mix((42,53,43),(226,233,238) if season=="winter" else
                              (175,141,95) if season=="desert" else (104,144,82),day)
                    oriented_ground(cam,painter,origin,DIRS[heading],12.,length-12.,-CURB-1.8,CURB+1.8,green)
                    oriented_ground(cam,painter,origin,DIRS[heading],8.,length-8.,-.9,.9,pavement)
    for ix in range(minx,maxx+1):
        for iz in range(minz,maxz+1):
            node=(ix,iz)
            x,z=node_world(node);xx,zz=node_world((ix+1,iz+1))
            w,d=xx-x,zz-z
            if not cam.visible(((x+xx)/2,(z+zz)/2),math.hypot(w,d)*.58):continue
            area=district(ix,iz)
            for heading,length in ((0,d),(1,w)):
                if not road_exists(node,heading):continue
                f=DIRS[heading]
                for start in range(int(junction_radius(node))+3,int(length-junction_radius(next_node(node,heading)))-3,9):
                    oriented_ground(cam,painter,(x,z),f,start,start+4,-.07,.07,line)
            if not roundabout(node) and not dead_end(node):
                for heading in range(4):
                    if not road_exists(node,opposite(heading)):continue
                    f=DIRS[heading];r=right(f)
                    if signalised(node) or heading%2!=(ix+iz)%2:
                        center=add(add((x,z),f,-9.),r,city.side*LANE)
                        cam.label="Stop" if stop_control(node) else "Give way"
                        cam.poly(painter,tuple((*add(add(center,r,l),f,q),.018) for l,q in ((-1.6,-.13),(1.6,-.13),(1.6,.13),(-1.6,.13))),line)
                        cam.label=None
                    for k in range(-3,4):
                        oriented_ground(cam,painter,(x,z),f,-6.65,-5.35,k-.22,k+.22,line)
            if area in ("park","lake","residential","school"):
                cam.label="Park" if area in ("park","lake") else None
                cam.ground(painter,x+9,z+9,xx-9,zz-9,mix((35,48,42),(230,235,240) if season=="winter" else (208,172,111) if season=="desert" else (99,144,75),day))
                cam.label=None
                if area in ("lake","park"):
                    cam.ground(painter,x+8,z+d*.48,xx-8,z+d*.52,pavement)
                    cam.ground(painter,x+w*.48,z+8,x+w*.52,zz-8,pavement)
                    if area=="lake":
                        cam.label="Lake"
                        oval_ground(cam,painter,x+w*.5,z+d*.5,w*.32,d*.30,mix((19,43,60),(73,142,171),day))
                        cam.label=None
                    for i in range(5):
                        for px,pz in ((x+13.+(w-26)*i/4,z+14.),(x+13.+(w-26)*i/4,zz-14.)):
                            dep=cam.depth(px,pz)
                            if 1.<dep<reach*.78:things.append((dep,6,((px,pz),6.+i%3)))
            parking_area(cam,painter,node,area,things,day,asphalt,line)
            if area=="mall":
                cam.ground(painter,x+9,z+8,x+w*.60,z+16,mix(pavement,(183,173,153),.38))
                for j in range(24):
                    span=max(20.,w*.47)
                    px=x+12.+(city.clock*(1.1 if j%2 else -.85)+j*span/24)%span
                    pz=z+9.+(j%5)*1.12
                    dep=cam.depth(px,pz)
                    if 1.<dep<reach*.65:things.append((dep,3,((px,pz),True,city.clock+j,1.,j)))
            for b in buildings(ix,iz):
                x0,z0,x1,z1,ht,c,style=b
                center=(x0+x1)/2
                if z0-z< (x0-x)+7:
                    cam.ground(painter,center-1.25,z+CURB+.6,center+1.25,z0,pavement)
                else:
                    middle=(z0+z1)/2
                    cam.ground(painter,x+CURB+.6,middle-1.25,x0,middle+1.25,pavement)
                for pos in ((x0+2.,z0-2.4),(x1-2.,z0-2.4)):
                    dep=cam.depth(*pos)
                    if 1.<dep<reach*.6:things.append((dep,6,(pos,2.4)))
                depth=cam.footprint_depth(((x0,z0),(x1,z0),(x1,z1),(x0,z1)))
                if depth is not None:things.append((depth,0,b))
            for pos,f,target,label in building_signs(ix,iz):
                dep=cam.depth(*pos)
                if .7<dep<reach*.82 and cam.visible(pos,3.):
                    things.append((dep,13,(pos,f,target,label)))
            for heading,length in ((0,d),(1,w)):
                if not road_exists(node,heading):continue
                f=DIRS[heading];r=right(f)
                other_node=next_node(node,heading)
                reverse_heading=opposite(heading)
                forward_mid=bus_stop_mid(node,heading)
                reverse_mid=bus_stop_mid(other_node,reverse_heading)
                stop_by_side={city.side:forward_mid,-city.side:None if reverse_mid is None else length-reverse_mid}
                if forward_mid is not None:stops.append((node,heading,length))
                if reverse_mid is not None:stops.append((other_node,reverse_heading,length))
                for k in range(18,int(length)-12,36):
                    for side in (-1,1):
                        stop=stop_by_side[side]
                        blocked=stop is not None and abs(k-stop)<19.
                        pos=add(add((x,z),f,k),r,6.7*side)
                        dep=cam.depth(*pos)
                        if not blocked and 1.<dep<150 and (area not in ("residential","park","lake") or k%72==18):
                            if day<.48:lamp_pool(cam,painter,pos)
                            things.append((dep,5,pos))
                        if (ix+iz+k//36)%3!=0 and (stop is None or abs(k+9-stop)>=19.):
                            tree=add(add(pos,f,9),r,side*.8)
                            dep=cam.depth(*tree)
                            if 1.<dep<reach*.80:things.append((dep,6,(tree,5.+(ix+iz+k)%3)))
                for j in range(4):
                    side=1 if j%2 else -1
                    walk_start,walk_end=sidewalk_limits(node,heading,length)
                    span=max(1.,walk_end-walk_start)
                    offset=(city.clock*(1.15 if j<2 else -1.25)+j*span/4+ix*3+iz*7)%span
                    stop=stop_by_side[side]
                    gap=abs(walk_start+offset-stop) if stop is not None else 99.
                    blend=clamp((21.-gap)/5.)
                    sidewalk=5.7+4.9*blend
                    pos=add(add((x,z),f,walk_start+offset),r,side*sidewalk)
                    depth=cam.depth(*pos)
                    if 1.<depth<reach*.62:things.append((depth,3,(pos,True,city.clock+j,clamp(min(offset,span-offset)/2.),j)))
                if roadwork(node,heading):
                    pos=add(add((x,z),f,length*.35),r,5.5*city.side)
                    dep=cam.depth(*pos)
                    if 1.<dep<reach*.66:things.append((dep,9,(pos,"works",heading)))
                    for k in range(6):
                        pos=add(add((x,z),f,length*.42+k*2.7),r,3.8*city.side)
                        dep=cam.depth(*pos)
                        if 1.<dep<reach*.62:things.append((dep,8,pos))
                for sign_node,sign_heading in ((node,heading),(other_node,reverse_heading)):
                    direction=DIRS[sign_heading]
                    origin=node_world(sign_node)
                    pos=add(add(origin,direction,speed_sign_offset(sign_node)),right(direction),6.1*city.side)
                    dep=cam.depth(*pos)
                    if 1.<dep<reach*.66:
                        things.append((dep,9,(pos,str(street_speed_limit(sign_node,sign_heading)),sign_heading)))
                if area=="school":
                    pos=add(add((x,z),f,24.),r,6.1*city.side)
                    dep=cam.depth(*pos)
                    if 1.<dep<reach*.66:things.append((dep,9,(pos,"school",heading)))
            if not signalised(node) and not roundabout(node) and not dead_end(node):
                for heading in range(4):
                    if not road_exists(node,opposite(heading)):continue
                    f=DIRS[heading];r=right(f)
                    pos=add(add((x,z),f,-11.),r,5.7*city.side)
                    dep=cam.depth(*pos)
                    if 1.<dep<reach*.66:
                        kind="priority" if heading%2==(ix+iz)%2 else "stop" if stop_control(node) else "yield"
                        things.append((dep,9,(pos,kind,heading)))
            for heading in range(4):
                if road_exists(node,heading) and not edge_allowed(node,heading):
                    pos=sign_position(node,heading,city.side,12.)
                    dep=cam.depth(*pos)
                    if 1.<dep<reach*.8:things.append((dep,9,(pos,"no_entry",heading)))
                if road_exists(node,opposite(heading)) and (ix+iz)%3==0:
                    data=directions(node,heading)
                    pos=sign_position(node,heading,city.side,-25.,6.5)
                    dep=cam.depth(*pos)
                    if data and 1.<dep<reach*.82:things.append((dep,9,(pos,"direction",heading,data)))
            if area=="shops" and road_exists(node,0):
                heading=0 if city.side==1 else 2
                origin=node_world(node if heading==0 else (ix,iz+1))
                f=DIRS[heading];r=right(f);length=d
                mid=length*.74
                l,rgt=sorted((city.side*4.65,city.side*8.9))
                oriented_ground(cam,painter,origin,f,mid-5,mid+5,l,rgt,asphalt)
                van=CityCar(node,heading,mid,"delivery",abs(ix*103+iz*59)+92000)
                van.parked=True
                pos=add(add(origin,f,mid),r,city.side*6.8);dep=cam.depth(*pos)
                if 1.<dep<reach*.80:things.append((dep,1,(van,pos,f)))
                sign=add(pos,r,city.side*2.7);dep=cam.depth(*sign)
                if 1.<dep<reach*.66:things.append((dep,10,(sign,"Delivery")))
            for crossing in city.pedestrians.get((ix,iz),()):
                green=city.pedestrian_green((ix,iz),crossing.heading)
                start,end=crossing.position(0.),crossing.position(1.)
                cross=right(DIRS[crossing.heading])
                for pos,sign in ((start,-crossing.direction),(end,crossing.direction)):
                    depth=cam.depth(*pos)
                    facing=(cross[0]*sign,cross[1]*sign)
                    if 1.<depth<reach*.62:things.append((depth,4,(pos,green,facing)))
                people=[]
                if crossing.walk>=0.:people.append((crossing.position(crossing.walk),True,crossing.walk*7.,1.))
                if crossing.fade>0.:people.append((end,False,0.,crossing.fade/1.5))
                if not green or crossing.walk<0. and not crossing.fade:
                    wait=add(start,DIRS[crossing.heading],-1.)
                    people.append((wait,False,0.,1.))
                for pos,walking,age,alpha in people:
                    depth=cam.depth(*pos)
                    if 1.<depth<reach*.62:things.append((depth,3,(pos,walking,age,alpha,crossing.heading)))
            if signalised((ix,iz)):
                for heading in range(4):
                    if not road_exists(node,opposite(heading)):continue
                    f=DIRS[heading];r=right(f)
                    pos=sign_position(node,heading,city.side,-10.,5.25)
                    depth=cam.depth(*pos)
                    if 1.<depth<reach*.83:things.append((depth,2,(pos,heading,signal((ix,iz),heading,city.clock))))
    for node,heading,length in stops:
        bus_stop(cam,painter,node,heading,length,things,city,day,asphalt,line)
    for ix in range(minx,maxx+2):
        for iz in range(minz,maxz+2):
            node=(ix,iz)
            x,z=node_world(node)
            if dead_end(node):
                oval_ground(cam,painter,x,z,DEAD_ENTRY,DEAD_ENTRY,asphalt)
            for heading in road_arms(node):
                dest=next_node(node,heading)
                if dead_end(dest):
                    pos=sign_position(node,heading,city.side,junction_radius(node)+9.,6.1)
                    dep=cam.depth(*pos)
                    if .7<dep<reach*.8:things.append((dep,9,(pos,"dead_end",heading)))
            if not roundabout(node):continue
            if not cam.visible((x,z),SPUR_LENGTH+DEAD_ENTRY):continue
            for heading in (4,5):
                f=DIRS[heading]
                oriented_ground(cam,painter,(x,z),f,ROUND_RADIUS-1.,SPUR_LENGTH,-CURB-1.4,CURB+1.4,pavement)
                oriented_ground(cam,painter,(x,z),f,ROUND_RADIUS-1.,SPUR_LENGTH,-CURB,CURB,asphalt)
                end=node_world(next_node(node,heading))
                oval_ground(cam,painter,*end,DEAD_ENTRY+1.4,DEAD_ENTRY+1.4,pavement)
                oval_ground(cam,painter,*end,DEAD_ENTRY,DEAD_ENTRY,asphalt)
                for q in range(int(ROUND_ENTRY)+3,int(SPUR_LENGTH-DEAD_ENTRY),9):
                    oriented_ground(cam,painter,(x,z),f,q,q+4,-.06,.06,line)
            cam.label="Roundabout"
            oval_ground(cam,painter,x,z,ROUND_RADIUS,ROUND_RADIUS,asphalt)
            oval_ground(cam,painter,x,z,ROUND_ISLAND,ROUND_ISLAND,(171,170,155))
            oval_ground(cam,painter,x,z,ROUND_ISLAND-.55,ROUND_ISLAND-.55,mix((42,55,48),(221,228,237) if season=="winter" else (160,127,82) if season=="desert" else (79,130,65),day))
            landscape_circle(cam,painter,node,things,day)
            cam.label=None
            for heading in range(6):
                f=DIRS[heading];r=right(f)
                center=add(add((x,z),f,-ROUND_ENTRY-2.),r,city.side*LANE)
                for k in range(5):
                    a=-1.52+k*.69
                    cam.poly(painter,tuple((*add(add(center,r,l),f,q),.022) for l,q in ((a,0),(a+.48,0),(a+.24,-.35))),line)
                pos=sign_position(node,heading,city.side,-ROUND_ENTRY-4.,5.6)
                dep=cam.depth(*pos)
                if 1.<dep<reach*.8:
                    things.append((dep,9,(pos,"yield",heading)))
                    next_pos=add(pos,f,-2.5)
                    things.append((cam.depth(*next_pos),9,(next_pos,"roundabout",heading)))
    def keep(item):
        _,kind,payload=item
        if kind==3:return pedestrian_clear(payload[0])
        if kind not in (5,6,9,13):return True
        pos=payload if kind==5 else payload[0]
        ix,iz=nearest_node(pos)
        for dx in (-1,0,1):
            for dz in (-1,0,1):
                node=(ix+dx,iz+dz)
                if not roundabout(node):continue
                x,z=node_world(node)
                delta=pos[0]-x,pos[1]-z
                if math.hypot(*delta)<ROUND_RADIUS+1.5:return False
                for heading in (4,5):
                    f=DIRS[heading];r=right(f)
                    along=delta[0]*f[0]+delta[1]*f[1]
                    lateral=delta[0]*r[0]+delta[1]*r[1]
                    if 0<along<SPUR_LENGTH and abs(lateral)<(CURB if kind==9 else CURB+1.8):return False
                    if math.hypot(along-SPUR_LENGTH,lateral)<DEAD_ENTRY+1.8:return False
        return True
    things=[item for item in things if keep(item)]
    exit_edge=getattr(city.ego,"exit_edge",None)
    if exit_edge is not None:
        node,heading=exit_edge
        length=street_length(node,heading)
        pos=sign_position(node,heading,city.side,length*.32,7.)
        depth=cam.depth(*pos)
        if 1.<depth<reach:things.append((depth,9,(pos,"motorway",heading)))
    walking=getattr(city,"walking_route",None)
    if walking is None:
        draw_route_hint(city,cam,painter)
    else:
        start=getattr(city,"walking_start",cam.origin)
        for end in walking:
            length=math.dist(start,end)
            if length>.01:
                f=((end[0]-start[0])/length,(end[1]-start[1])/length)
                for i in range(1,int(length/3.)+1):
                    pos=add(start,f,i*3.)
                    if math.dist(cam.origin,pos)<reach:
                        route_chevron(cam,painter,pos,f,QColor(45,235,112,210))
            start=end
    for car in city.cars:
        pos,forward=car.pose(city.side)
        beam=ego_lights if car.ego and ego_lights is not None else "low" if day<.48 else "off"
        if beam in ("low","high",True):
            r=right(forward);a=add(pos,forward,car.length/2)
            for side in (-1,1):
                q=add(a,r,.65*side);b=add(q,forward,32. if beam=="high" else 13.)
                cam.poly(painter,tuple((*p,.025) for p in (add(q,r,-.15),add(q,r,.15),add(b,r,1.8),add(b,r,-1.8))),QColor(222,207,165,38 if beam=="high" else 23))
        if car.ego and (not chase or reverse):continue
        depth=cam.vehicle_depth(car,pos,forward)
        if depth is not None:things.append((depth,1,(car,pos,forward)))
    visible=[]
    building_items=[(depth,payload) for depth,kind,payload in things if kind==0]
    for depth,kind,payload in things:
        if kind==3:
            adjusted=pedestrian_paint_depth(cam,payload[0],depth,building_items)
            if adjusted is None:continue
            depth=adjusted
        if kind==1:
            car,pos,forward=payload
            adjusted=cam.vehicle_depth(car,pos,forward)
            if adjusted is None:continue
            depth=adjusted
        visible.append((depth,kind,payload))
    for depth,kind,payload in sorted(visible,key=lambda x:-x[0]):
        fog=clamp((depth-45)/max(70.,reach-45.))
        cam.label={2:"Traffic lights",3:"Pedestrian",4:"Pedestrian lights",5:"Street light",6:"Tree",7:"Market",
                   8:"Road works",10:"Delivery",12:"Bus stop",14:"Fountain",15:"Flowerbed",16:"Statue"}.get(kind)
        if kind==0:
            x0,z0,x1,z1,h,c,style=payload
            cam.label={"tower":"Church"}.get(style,style.capitalize())
            if season=="desert":c=mix(c,(220,185,132),.45)
            painter.save()
            try:
                painter.setOpacity(1.)
                if style=="church":british_church(cam,painter,payload,mix(mix((47,48,55),c,day),haze,fog),day,haze,fog)
                else:cam.box(painter,x0,z0,x1,z1,h,mix(mix((47,48,55),c,day),haze,fog),True,style=style,night=day<.48)
            finally:painter.restore()
        elif kind==1:
            car,pos,f=payload
            cam.label={"compact":"Car","suv":"Car","van":"Car","truck":"Lorry","fire":"Firefighters"}.get(car.kind,car.kind.capitalize())
            painter.save()
            try:
                painter.setOpacity(1.)
                vehicle(cam,painter,car,pos,f,day,haze,fog,city.clock)
            finally:painter.restore()
        elif kind==3:
            person(cam,painter,*payload[:4],day,payload[4] if len(payload)>4 else int(abs(payload[0][0]*3+payload[0][1])))
        elif kind==4:
            pedestrian_signal(cam,painter,*payload)
        elif kind==5:
            x,z=payload
            cam.box(painter,x-.065,z-.065,x+.065,z+.065,5.5,(75,78,83))
            loc=cam.local((x,z,5.5));scale=cam.focal/loc[1]
            painter.setBrush(QColor(255,228,163) if day<.48 else QColor(156,161,165));painter.setPen(Qt.PenStyle.NoPen)
            painter.drawEllipse(cam.project(loc),max(.5,scale*.23),max(.5,scale*.13))
        elif kind==6:
            park_tree(cam,painter,*payload,day,fog)
        elif kind==8:
            x,z=payload
            cam.box(painter,x-.24,z-.24,x+.24,z+.24,.08,(52,55,57))
            cam.poly(painter,((x-.19,z,.08),(x+.19,z,.08),(x,z,.80)),(230,110,31))
            cam.poly(painter,((x-.12,z,.36),(x+.12,z,.36),(x+.07,z,.53),(x-.07,z,.53)),(248,242,224))
        elif kind==9:
            cam.label={"30":"Maximum speed 30 km/h","50":"Maximum speed 50 km/h","school":"School","priority":"Lane priority","yield":"Give way","stop":"Stop","direction":"Centre","works":"Road works","no_entry":"No entry","parking":"Parking","bus":"Bus stop","roundabout":"Roundabout","dead_end":"Dead end","motorway":"Motorway"}[payload[1]]
            street_sign(cam,painter,*payload[:3],day,*(payload[3:]))
        elif kind==10:
            pos,label=payload
            cam.label=label
            loc=cam.local((*pos,2.0));pt=cam.project(loc);sc=cam.focal/loc[1]
            rect=QRectF(pt.x()-2*sc,pt.y()-.4*sc,4*sc,.8*sc)
            cam.hit_rect(pt.x()-2*sc,pt.y()-.4*sc,4*sc,.8*sc)
            painter.fillRect(rect,QColor(40,71,112));painter.setPen(QColor(252,252,242))
            if sc>2.5:painter.drawText(rect,Qt.AlignmentFlag.AlignCenter,translator()(label))
        elif kind==13:
            cam.label="Building sign: "+payload[-1]
            draw_building_sign(cam,painter,*payload,day)
        elif kind==12:
            draw_shelter(cam,painter,*payload)
        elif kind==14:
            draw_fountain(cam,painter,payload,day,haze,fog,city.clock)
        elif kind==15:
            draw_flower_cluster(cam,painter,*payload,day,haze,fog)
        elif kind==16:
            x,z=payload
            stone=mix((87,91,96),(183,176,154),day)
            bronze=mix((30,46,43),(83,115,98),day)
            cam.box(painter,x-1.6,z-1.6,x+1.6,z+1.6,.6,stone)
            cam.box(painter,x-1.1,z-1.1,x+1.1,z+1.1,2.0,stone,base=.6)
            cam.box(painter,x-.43,z-.4,x+.43,z+.4,4.3,bronze,base=2.)
            loc=cam.local((x,z,4.55))
            if loc[1]>.7:
                painter.setPen(Qt.PenStyle.NoPen);painter.setBrush(QColor(*bronze))
                pt=cam.project(loc);radius=max(.5,cam.focal/loc[1]*.32);painter.drawEllipse(pt,radius,radius)
        elif kind==2:
            traffic_signal(cam,painter,*payload)
