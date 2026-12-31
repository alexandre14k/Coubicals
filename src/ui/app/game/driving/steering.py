"""Driving control, speed regulation, lane changes and parking."""
import math
from coubicals_driving_highway import (
    AMBULANCE_LENGTH,
    CAMERA_LANE,
    EXIT_LENGTH,
    LANE_WIDTH,
    MAX_KMH,
    MIN_KMH,
    ambulance_lights,
    clamp,
    road_tangent,
    smooth,
)
from coubicals_driving_universe import (
    CHANGE_SECONDS,
    EGO_LENGTH,
    SERVICE_FORECOURT_BEGIN,
    SERVICE_MERGE,
    SERVICE_REST,
    SERVICE_STOP,
    WORK_NOTICE,
    rolling_speed_zone,
    service_offset,
    slope_speed_limit,
    work_ahead,
)
class SteeringMixin:
    """Driving control, speed regulation, lane changes and parking."""
    @property
    def camera_lane(self):
        if self.service_site is not None:
            q=self.distance-self.service_site
            extra=3.1*smooth((q-145.)/43.)*smooth((245.-q)/43.)
            return self.exit_lateral(self.distance,self.service_site)+self.side*extra+self.wind_offset
        return self.side * (CAMERA_LANE - self.motion * LANE_WIDTH)+self.wind_offset
    @property
    def changing(self):
        return self.change_from != self.change_to
    def steering_target(self):
        lane_angle=0.
        if self.service_site is not None:
            site=self.service_site
            def parking_offset(world):
                q=world-site
                return service_offset(world,site)+3.1*smooth((q-145.)/43.)*smooth((245.-q)/43.)
            lateral=parking_offset(self.distance+8.)-parking_offset(self.distance)
            lane_angle=self.side*clamp(lateral*8.,-45.,45.)
        elif self.changing:
            p=clamp(self.change_elapsed/CHANGE_SECONDS)
            lane_angle=-self.side*(self.change_to-self.change_from)*42*math.sin(2*math.pi*p)
        if self.drive_type=="city":
            return clamp(getattr(self,"city_turn_steering",0.)+self.wind_steering(),-55.,55.)
        if self.mode=="desert":
            curve=0.
        else:
            ahead=max(8.,self.speed/3.6*.7)
            curve=math.degrees(math.atan(road_tangent(self.distance+ahead))-
                               math.atan(road_tangent(self.distance)))*3.2
        return clamp(lane_angle+curve+self.wind_steering(),-55.,55.)
    def advance_steering(self,dt):
        self.steering_angle+=(self.steering_target()-self.steering_angle)*(1-math.exp(-max(0.,dt)*12))
        if abs(self.steering_angle)<.03:
            self.steering_angle=0.
    def mandatory_speed_limit(self,distance):
        if self.drive_type=="ring" and self.mode=="rolling":
            return slope_speed_limit(distance)
        return MAX_KMH
    def speed_limit(self,distance):
        limit=self.mandatory_speed_limit(distance)
        if self.winter:
            limit=min(limit,MIN_KMH if self.drive_clock<self.slow_until else 105.)
        if self.mode=="rolling":
            limit=min(limit,rolling_speed_zone(distance))
        if self.parking_slow:
            limit=min(limit,90.)
        return limit
    def set_overtake(self,enabled):
        super().set_overtake(enabled)
        if self.parking_slow:
            self.overtake_recovering=True
    def choose_parking_target(self):
        lead=max(80.,self.speed/3.6*8.) if self.lane or self.changing else max(15.,(self.speed/3.6)**2/(2*3.0)-300.)
        self.parking_target=next((site for site in self.exit_worlds(self.distance,30000.)
                                  if site>=self.distance+lead),None)
        if self.parking_target is not None:
            self.service_sites.add(self.parking_target)
        self.parking_retry=self.drive_clock+5.
    def request_parking(self):
        if self.drive_type=="city" or self.mode!="rolling":
            return False
        if self.service_site is None and not self.parking_requested:
            self.parking_requested=True
            self.choose_parking_target()
        return True
    def emergency_merge_clear(self,site):
        end=site+EXIT_LENGTH
        start=site+SERVICE_MERGE
        def approaching(x,v,length):
            return start-max(180.,v*18.)<=x<=end+length/2+20.
        p=self.traffic.police
        if p and p.get("lights",True) and p.get("service_site") is None and approaching(p["x"],p["v"],EGO_LENGTH):
            return False
        for lane in (0,1):
            for x,v,length,index in self.traffic.vehicles(lane,start,self.drive_clock,900.):
                if length==AMBULANCE_LENGTH and ambulance_lights(index) and approaching(x,v,length):
                    return False
        return True
    def advance_service(self,dt):
        site=self.service_site
        q=self.distance-site
        v=self.speed/3.6
        if self.service_state!="wait_merge":
            self.cancel_lane_look()
        if self.service_state=="approach":
            destination=site+SERVICE_STOP
            forecourt=math.sqrt(max(8.33**2,8.33**2+2*2.2*(SERVICE_FORECOURT_BEGIN-q)))
            target=min(25.,forecourt,math.sqrt(max(0.,2*2.2*(destination-self.distance))))
            occupied={0} if self.exit_joining(self.distance,site) else set()
        elif self.service_state=="pause":
            self.traffic.advance(dt,self.distance,0.,set())
            self.speed=0.
            self.service_pause=max(0.,self.service_pause-dt)
            if self.service_pause<=1e-8:
                self.service_state="depart"
            return
        elif self.service_state=="depart":
            destination=site+SERVICE_MERGE
            target=min(8.33,math.sqrt(max(0.,2*2.2*(destination-self.distance))))
            occupied=set()
        elif self.service_state=="wait_merge":
            self.traffic.advance(dt,self.distance,0.,set())
            self.speed=0.
            if self.check_lane_change(0,self.emergency_merge_clear(site) and
                                      self.traffic.safe_lane(0,site+EXIT_LENGTH-45.,self.drive_clock,18.)):
                self.cancel_lane_look()
                self.service_state="merge"
            return
        else:
            destination=site+EXIT_LENGTH
            target=min(25.,self.demand/3.6)
            occupied={0} if self.exit_joining(self.distance,site) else set()
            if not occupied and not self.emergency_merge_clear(site):
                boundary=next((site+q for q in range(int(self.distance-site)+1,int(EXIT_LENGTH)+1)
                               if self.exit_joining(site+q,site)),destination)
                target=min(target,math.sqrt(max(0.,2*4.0*(boundary-8.-self.distance))))
                if target<.1 and v<.4:
                    self.speed=0.
                    self.service_state="wait_merge"
                    self.traffic.advance(dt,self.distance,0.,set())
                    return
        self.traffic.advance(dt,self.distance,v,occupied)
        if occupied:
            front,_=self.traffic.neighbours(0,self.distance,self.drive_clock)
            if front:
                gap=self.traffic.nose_gap(front,self.distance)
                target=min(target,max(0.,front[1]+(gap-max(13.,v*1.5))/2))
        v=self.longitudinal_speed(v,target,dt,occupied and front is not None and gap<max(12.,v))
        step=v*dt if self.service_state=="merge" else min(v*dt,max(0.,destination-self.distance))
        if occupied and front:
            step=min(step,max(0.,front[0]-(front[2]+EGO_LENGTH)/2-8.-self.distance))
        self.distance+=step
        self.speed=step/dt*3.6
        if destination-self.distance<=.025:
            if self.service_state!="merge":self.distance=destination
            if self.service_state=="approach":
                self.service_state="pause"
                self.service_pause=SERVICE_REST
                self.speed=0.
                self.longitudinal_accel=0.
            elif self.service_state=="depart":
                self.service_state="wait_merge"
                self.speed=0.
                self.longitudinal_accel=0.
            else:
                self.service_site=self.service_state=None
                self.parking_requested=False
                self.parking_target=None
                self.parking_slow=False
                self.parking_preparing=False
                self.next_service=self.drive_clock+240.
    def request_lane_change(self,direction):
        if self.drive_type!="ring" or direction not in (-1,1):
            return False
        lane=1 if direction==-self.side else 0
        if self.manual_lane!=lane:
            self.cancel_lane_look()
        self.manual_lane=lane
        return True
    def manual_lane_control(self,speed,straight):
        if self.drive_type!="ring":
            return False
        if self.service_site is not None or self.parking_preparing:
            return False
        if self.manual_lane is not None:
            if self.changing:
                return True
            lane=self.manual_lane
            if lane==self.lane:
                self.manual_lane=None
                self.manual_lane_hold=self.drive_clock+12.
                return True
            fast=self.overtake_active and getattr(self,"ticket",None) not in ("escort","fine")
            if fast or (straight>max(10.,speed*(CHANGE_SECONDS+.3))
                    and self.check_lane_change(lane,self.traffic.safe_lane(lane,self.distance,self.drive_clock,speed))):
                if fast:self.cancel_lane_look()
                self.start_change(lane)
                self.manual_lane=None
                self.manual_lane_hold=self.drive_clock+CHANGE_SECONDS+12.
            return True
        return self.drive_clock<self.manual_lane_hold
    def manual_lane_speed_target(self,speed,straight,target):
        lane=self.manual_lane
        if self.overtake_active or lane is None or self.changing or self.parking_preparing or self.service_site is not None:
            return target
        if straight<=max(10.,speed*(CHANGE_SECONDS+.3)):
            return target
        if self.traffic.safe_lane(lane,self.distance,self.drive_clock,speed):
            return target
        front,rear=self.traffic.neighbours(lane,self.distance,self.drive_clock)
        if rear:
            rear_gap=self.distance-rear[0]-(rear[2]+EGO_LENGTH)/2
            if rear_gap<max(24.,rear[1]*1.6)+max(0.,rear[1]-max(0.,speed-9))*CHANGE_SECONDS:
                return min(target,max(75./3.6,rear[1]-3.5))
        if front:
            gap=self.traffic.nose_gap(front,self.distance)
            if gap<max(24.,speed*1.6)+max(0.,speed+5-front[1])*CHANGE_SECONDS:
                return min(target,max(75./3.6,front[1]-3.5))
        return target
    def advance_traffic(self,dt):
        if self.mode=="rolling":
            if self.service_site is None:
                if self.parking_requested:
                    if (self.parking_target is not None and self.distance>self.parking_target+8.
                            or self.parking_target is None and self.drive_clock>=self.parking_retry):
                        self.choose_parking_target()
                    slow=(self.parking_target is not None and
                          self.parking_target-self.distance<=max(500.,self.speed/3.6*18.))
                    if slow and not self.parking_slow:
                        self.overtake_recovering=True
                    self.parking_slow=slow
                    self.parking_preparing=(self.parking_target is not None and self.parking_target-self.distance<=1200.)
                auto=(self.drive_clock>=self.next_service and not self.overtake_active and not self.parking_requested
                      and self.manual_lane is None and self.drive_clock>=self.manual_lane_hold)
                site=self.parking_target if self.parking_requested else math.floor((self.distance-1100.)/2500.)*2500.+1100.
                if (site is not None and (self.parking_requested or auto)
                        and not self.changing and self.lane==0 and self.speed<=115.
                        and 0.<=self.distance-site<=8.
                        and self.is_service_exit(site)
                        and site in self.exit_worlds(self.distance,8.)):
                    self.service_site=site
                    self.service_state="approach"
                    self.parking_slow=True
            if self.service_site is not None:
                self.advance_service(dt)
                return
        super().advance_traffic(dt)
    def mandatory_lane_control(self,v,straight):
        if self.overtake_active or self.mode!="rolling" or self.changing or self.lane!=0:
            return False
        if work_ahead(self.distance,WORK_NOTICE) is None:
            return False
        if straight>v*(CHANGE_SECONDS+.3):
            if self.check_lane_change(1,self.traffic.safe_lane(1,self.distance,self.drive_clock,v)):
                self.start_change(1)
        return True
    def city_maneuver(self):
        c=self.city.ego
        module=self.city_module
        target=c.destination()
        if c.turn:
            heading,t=c.turn
        else:
            remaining=module.street_length(c.node,c.heading)-c.s-module.junction_radius(target)
            if remaining>65.:return None
            heading=c.choose()
        angle=module.turn_angle(c.heading,heading)
        direction=3 if abs(angle)>math.pi*.8 else 1 if angle>.12 else -1 if angle<-.12 else 2
        tr=module.translator()
        if module.roundabout(target):
            number=module.exit_number(c.heading,heading,self.side)
            return direction,f"{tr('Exit')} {number}"
        return direction,tr("Turn around" if direction==3 else "Forward" if direction==2 else "Left" if direction<0 else "Right")
    def pending_direction(self):
        if self.drive_type=="city":
            maneuver=self.city_maneuver()
            return maneuver[0] if maneuver else 0
        if self.changing:
            return -self.side*(1 if self.change_to>self.change_from else -1)
        if self.service_site is not None:
            if self.service_state=="approach":return self.side
            if self.service_state in ("depart","wait_merge","merge"):return -self.side
        if self.lane_look is not None and self.side_mirror_direction():
            return self.side_mirror_direction()
        if self.parking_target is not None and 0<=self.parking_target-self.distance<=180.:
            return self.side
        if self.manual_lane is not None and self.manual_lane!=self.lane:
            return -self.side*(1 if self.manual_lane>self.lane else -1)
        return 0
