"""Traffic simulation, vehicle contacts, lights and drawing signals."""
import math
from PyQt6.QtCore import QRectF,Qt
from PyQt6.QtGui import QColor
from coubicals_driving_highway import (
    AMBULANCE_LENGTH,
    CAMERA_LANE,
    FAR,
    LANE_WIDTH,
    POLICE_ID,
    PoliceTraffic,
    ambulance_lights,
    clamp,
    smooth,
    straight_remaining,
    vehicle_sprite,
)
from coubicals_driving_universe import (
    CHANGE_SECONDS,
    EGO_LENGTH,
    MERGE_ID,
    WORK_ID,
    WORK_NOTICE,
    WORK_TAPER_STOP,
    rolling_speed_zone,
    work_ahead,
    work_closed,
    works_sites,
)
class RoadworksTraffic(PoliceTraffic):
    def __init__(self):
        super().__init__(False,True)
        self.work_merges=[]
        self.braking=set()
    def speed_snapshot(self):
        speeds={(lane,index):abs(speed) for lane,cars in enumerate(self.live)
                for _,speed,_,index in cars}
        speeds.update({(0,car["index"]):abs(car["v"]) for car in self.exit_cars})
        speeds.update({(1,car["index"]):abs(car["v"]) for car in self.work_merges})
        police=self.police_record()
        if police:speeds[(0,POLICE_ID)]=abs(police[1])
        return speeds
    def lane_seed_allowed(self,lane,position):
        return lane!=0 or not work_closed(position)
    def work_barriers(self,position,reach=1800.):
        return [(site-WORK_TAPER_STOP,0.,2.,WORK_ID) for site in works_sites(position,reach+WORK_TAPER_STOP)]
    @staticmethod
    def merge_record(car):
        return car["x"],car["v"],car["length"],car["index"]
    def vehicles(self,lane,position,seconds,reach=FAR):
        yield from super().vehicles(lane,position,seconds,reach)
        if lane<2:
            for car in self.work_merges:
                if abs(car["x"]-position)<=reach:
                    yield self.merge_record(car)
    def neighbours(self,lane,position,seconds):
        front,rear=super().neighbours(lane,position,seconds)
        if lane==0:
            for obstacle in self.work_barriers(position,750.):
                if obstacle[0]>=position and (front is None or obstacle[0]<front[0]):
                    front=obstacle
        return front,rear
    def safe_lane(self,lane,position,seconds,speed):
        if lane==0 and work_ahead(position,max(220.,speed*5.)) is not None:
            return False
        return super().safe_lane(lane,position,seconds,speed)
    def traffic_gaps(self,lane,x,position,ego_speed,occupied):
        f,r=super().traffic_gaps(lane,x,position,ego_speed,occupied)
        records=[self.merge_record(car) for car in self.work_merges] if lane<2 else []
        if lane==0:
            records.extend(self.work_barriers(x,750.))
        police=self.police_record()
        if police and lane in self.police_lanes() and abs(police[0]-x)>1.e-6:
            records.append(police)
        for car in records:
            if car[0]>=x and (f is None or car[0]<f[0]):
                f=car
            if car[3]!=WORK_ID and car[0]<x and (r is None or car[0]>r[0]):
                r=car
        return f,r
    def merge_clear(self,lane,x,speed,position,ego_speed,occupied):
        if lane==0 and work_ahead(x,max(220.,speed*5.)) is not None:
            return False
        return super().merge_clear(lane,x,speed,position,ego_speed,occupied)
    def advance_police(self,dt,position,ego_speed,occupied):
        p=self.police
        if p and p.get("service_site") is None and p["lane"]==p["to"]==0 and work_ahead(p["x"],WORK_NOTICE) is not None:
            if straight_remaining(p["x"])>p["v"]*(CHANGE_SECONDS+.3) and self.merge_clear(
                    1,p["x"],p["v"],position,ego_speed,occupied):
                p["to"]=1
                p["elapsed"]=0.
        super().advance_police(dt,position,ego_speed,occupied)
    def advance(self,dt,position,ego_speed,occupied,extra=None):
        if dt<=0:
            return
        previous=self.speed_snapshot()
        if self.live[0]:
            for record in list(reversed(self.live[0][1:-1])):
                x,v,length,index=record
                site=work_ahead(x,WORK_NOTICE)
                if site is None or x>=site or abs(x-position)>1050.:
                    continue
                if straight_remaining(x)<=v*(CHANGE_SECONDS+.3):
                    continue
                if not self.merge_clear(1,x,v,position,ego_speed,occupied):
                    continue
                if length>10.:
                    front,rear=self.traffic_gaps(1,x,position,ego_speed,occupied)
                    if front and front[0]-x-(front[2]+length)/2<max(25.,v*1.6):
                        continue
                    if rear and x-rear[0]-(rear[2]+length)/2<max(25.,rear[1]*1.6):
                        continue
                self.live[0].remove(record)
                self.work_merges.append(dict(x=x,v=v,length=length,index=MERGE_ID+index,
                                             elapsed=0.))
        barriers=self.work_barriers(position)
        done=[]
        for car in sorted(self.work_merges,key=lambda c:-c["x"]):
            x,v,length,index=self.merge_record(car)
            target=min(25. if length>10. or length==AMBULANCE_LENGTH else 35.,rolling_speed_zone(x)/3.6)
            leads=list(self.live[0])+list(self.live[1])+list(self.exit_records())+barriers
            leads.extend(self.merge_record(c) for c in self.work_merges if c is not car)
            police=self.police_record()
            if police:leads.append(police)
            if set(occupied)&{0,1}:leads.append((position,ego_speed,EGO_LENGTH,-1))
            head=min((c for c in leads if c[0]>=x),key=lambda c:c[0],default=None)
            boundary=float("inf")
            if head:
                gap=head[0]-x-(length+head[2])/2
                target=min(target,max(0.,head[1]+(gap-max(14.,v*1.6))/2))
                boundary=head[0]-(length+head[2])/2-8.
            v=max(0.,v+clamp(target-v,-5*dt,2.5*dt))
            nx=min(x+v*dt,max(x,boundary))
            car["x"],car["v"]=nx,(nx-x)/dt
            car["elapsed"]+=dt
            if car["elapsed"]>=CHANGE_SECONDS:
                done.append(car)
        extra=dict(extra or {})
        records=tuple(self.merge_record(c) for c in self.work_merges)
        extra[0]=tuple(extra.get(0,()))+records+tuple(barriers)
        extra[1]=tuple(extra.get(1,()))+records
        super().advance(dt,position,ego_speed,occupied,extra)
        for car in done:
            self.work_merges.remove(car)
            self.live[1].append(self.merge_record(car))
        self.live[1].sort(key=lambda c:c[0])
        self.work_merges=[c for c in self.work_merges if abs(c["x"]-position)<1500.]
        current=self.speed_snapshot()
        self.braking={index for index,speed in current.items()
                      if speed<.35 or index in previous and speed<previous[index]-.20*dt}
    def merge_lateral(self,car,side):
        return side*(CAMERA_LANE-LANE_WIDTH*smooth(car["elapsed"]/CHANGE_SECONDS))
class VehiclesMixin:
    """Traffic simulation, vehicle contacts, lights and drawing signals."""
    def following_distance(self):
        if getattr(self,"game_over",False):
            return None
        if self.drive_type=="city":
            return self.city.following_distance()
        if self.service_state=="pause":
            return None
        site=self.service_site
        lanes={self.lane}
        if self.changing:
            lanes.update((self.change_from,self.change_to))
        candidates=[]
        if site is None or self.exit_joining(self.distance,site):
            for lane in lanes:
                candidates.extend(self.traffic.vehicles(lane,self.distance,self.drive_clock,170.))
        if site is not None:
            candidates.extend((car["x"],car["v"],EGO_LENGTH,car["index"])
                              for car in self.traffic.exit_cars if car["site"]==site)
            police=self.traffic.police
            if police and police.get("service_site")==site:
                candidates.append(self.traffic.police_record())
        gaps=[max(0.,self.traffic.nose_gap(c,self.distance))
              for c in candidates if c is not None and c[3]!=WORK_ID and c[0]>self.distance]
        gap=round(min(gaps),6) if gaps else None
        return gap if gap is not None and gap<=150. else None
    @staticmethod
    def following_color(distance):
        if distance<=50.:return "#f87171"
        if distance<=100.:return "#facc15"
        return "#4ade80"
    def draw_following_distance(self,painter,view):
        return False
    def set_less_traffic(self,enabled):
        self.traffic.set_reduced(enabled,self.distance)
    def beam_mode(self):
        if self.headlights is None:
            if self.light()[0]>=.48:return "off"
            if self.drive_type=="city" or self.service_site is not None:return "low"
            close=any(abs(car[0]-self.distance)<100. for lane in range(4)
                      for car in self.traffic.vehicles(lane,self.distance,self.drive_clock,105.))
            return "low" if close else "high"
        if self.headlights is True:return "low"
        if self.headlights is False:return "off"
        return self.headlights
    def lights_on(self):
        return self.beam_mode()!="off"
    def emergency_contacts(self):
        if self.drive_type=="city":
            origin,f=self.city.ego.pose(self.side)
            out=[]
            for car in self.city.cars:
                if not car.emergency:continue
                pos,direction=car.pose(self.side);dx,dz=pos[0]-origin[0],pos[1]-origin[1]
                dist=math.hypot(dx,dz)
                if dist>260.:continue
                along=dx*f[0]+dz*f[1]
                side=1 if dx*f[1]-dz*f[0]>0 else -1
                relative=car.speed*(direction[0]*f[0]+direction[1]*f[1])-self.city.ego.speed
                out.append((math.copysign(dist,along),relative,side,car.kind,None))
            return out
        result=[]
        p=self.traffic.police
        if p and p.get("lights",True) and abs(p["x"]-self.distance)<300.:
            lateral=self.police_lateral()-self.camera_lane
            result.append((p["x"]-self.distance,p["v"]-self.speed/3.6,1 if lateral>0 else -1,"police",p["lane"]))
        for lane in (0,1,2,3):
            for pos,v,length,index in self.traffic.vehicles(lane,self.distance,self.drive_clock,300.):
                if length==AMBULANCE_LENGTH and ambulance_lights(index):
                    lateral=self.side*(1 if lane<2 else -1)*(CAMERA_LANE-(lane%2)*LANE_WIDTH)-self.camera_lane
                    result.append((pos-self.distance,v-self.speed/3.6,1 if lateral>0 else -1,"fire" if index%5==0 else "ambulance",lane))
        return result
    def police_lateral(self):
        p=self.traffic.police
        if p and p.get("service_site") is not None:
            q=p["x"]-p["service_site"]
            return self.exit_lateral(p["x"],p["service_site"])+self.side*9.5*smooth((q-145.)/55.)
        return self.side*(CAMERA_LANE-self.traffic.police_motion()*LANE_WIDTH)
    def ring_vehicle_signals(self,painter,view,item):
        depth,kind,lateral,lane,index=item
        if kind not in ("car","exit_car","bus","truck","ambulance"):return
        side=None
        if kind=="exit_car":side=self.side
        elif any(car["index"]==index for car in getattr(self.traffic,"work_merges",())):side=-self.side
        elif index==POLICE_ID and self.traffic.police:
            record=self.traffic.police
            if record["lane"]!=record["to"]:side=-self.side*(1 if record["to"]>record["lane"] else -1)
        braking=(lane,index) in getattr(self.traffic,"braking",())
        flash=side is not None and int(self.drive_clock*2.7)%2==0
        large=kind in ("truck","bus","ambulance")
        d=max(view.near,depth) if large else max(view.near if getattr(view,"camera_back",0.) else view.near*.20,depth+2.3)
        scale=view.scale(d)
        p=view.point(lateral,d)
        w=scale*(2.48 if large else 1.82)
        h=scale*(3.75 if kind=="truck" else 3.2 if kind=="bus" else 1.4)
        if p.x()+w<0 or p.x()-w>view.width or p.y()-h>view.height or p.y()<0:return
        if hasattr(self,"vehicle_hits"):
            label="Police" if index==POLICE_ID else "Firefighters" if kind=="ambulance" and index%5==0 else {"car":"Car","exit_car":"Car","bus":"Bus","truck":"Lorry","ambulance":"Ambulance"}[kind]
            self.vehicle_hits.append((QRectF(p.x()-w/2,p.y()-h,w,h),label))
        gap=max(0.,depth-2.3)
        if lane<2 and 0<depth and gap<=30. and scale>=.6 and hasattr(self,"vehicle_labels"):
            self.vehicle_labels.append((p.x(),p.y()-h,gap))
        if lane>=2:return
        for sign in (-1,1):
            if flash and side==sign:color=QColor(255,172,26)
            elif braking:color=QColor(255,33,25)
            else:continue
            y=p.y()-h*(.20 if large else .36)
            painter.fillRect(QRectF(p.x()+sign*w*.34-w*.11,y,w*.22,max(.8,h*.10)),color)
    def city_vehicle(self,painter,view,depth,lateral,car,rear,day,haze):
        pos=view.point(lateral,depth)
        kind=car["kind"];index=car["id"]
        if self.drive_type=="ring" and kind=="ambulance" and index%5==0:kind="fire"
        vehicle_sprite(painter,pos.x(),pos.y(),view.scale(depth),kind,index,day,haze,
                       self.depth_fog(depth),rear=rear,clock=self.drive_clock,
                       flashing=kind in ("ambulance","fire") and ambulance_lights(index))
