"""Autonomous driving with player-triggered events and steering requests."""
import heapq
import importlib.util
import math
import sys
from pathlib import Path
DIRECTORY=Path(__file__).resolve().parent
def game_module(name):
    key= "coubicals_driving_" + name
    if key not in sys.modules:
        spec=importlib.util.spec_from_file_location(key,DIRECTORY / (name + ".py"))
        if spec is None or spec.loader is None:
            raise ImportError(name)
        module=importlib.util.module_from_spec(spec)
        sys.modules[key]=module
        try:
            spec.loader.exec_module(module)
        except Exception:
            sys.modules.pop(key,None)
            raise
    return sys.modules[key]
road=game_module("highway")
game_module("highway_variants")
drive=game_module("highway_drive")
city=game_module("city")
BATTERY_CAPACITY_KWH=50.
LOW_BATTERY_FRACTION=.05
CHARGE_REQUEST_FRACTION=.12
def battery_energy_kwh(distance,before_speed,speed,grade,dt):
    v0=max(0.,before_speed)/3.6
    v1=max(0.,speed)/3.6
    rolling=1650.*9.81*.0105
    drag=.5*1.225*.66*((v0+v1)*.5)**2
    work=(rolling+drag+1650.*9.81*grade)*max(0.,distance)
    work+=.5*1650.*(v1*v1-v0*v0)
    electrical=work/.90 if work>=0. else max(work*.65,-45000.*dt)
    return (electrical+500.*dt)/3600000.
def walking_routes(target_node,radius=7):
    tx,tz=target_node
    nodes={(x,z) for x in range(tx-radius,tx+radius+1)
           for z in range(tz-radius,tz+radius+1) if not city.roundabout((x,z))}
    def point(key):
        x,z,a,b=key
        px,pz=city.node_world((x,z))
        return px+6.*a,pz+6.*b
    def adjacent(key):
        x,z,a,b=key
        yield x,z,-a,b
        yield x,z,a,-b
        for heading,dest,corner in ((1 if a>0 else 3,(x+a,z),(-a,b)),
                                    (0 if b>0 else 2,(x,z+b),(a,-b))):
            if dest in nodes and city.road_exists((x,z),heading):
                yield (*dest,*corner)
    goal=(*target_node,1,1)
    distances={goal:0.};next_steps={};pending=[(0.,goal)]
    while pending:
        cost,key=heapq.heappop(pending)
        if cost!=distances[key]:continue
        for other in adjacent(key):
            distance=cost+math.dist(point(key),point(other))
            if distance<distances.get(other,math.inf):
                distances[other]=distance;next_steps[other]=key
                heapq.heappush(pending,(distance,other))
    return point,goal,distances,next_steps
class InteractiveCityCar(city.CityCar):
    def __init__(self):
        super().__init__((0,0),0,20., "car",0,True)
        self.ring_chase=True
        self.intent=None
        self.next_intent=None
        self.exit_turns={}
        self.exit_edge=None
    def pose(self,side):
        pos,heading=super().pose(side)
        return city.add(pos,city.right(heading),getattr(self,"wind_offset",0.)),heading
    @staticmethod
    def matches(incoming,outgoing,intent):
        angle=city.turn_angle(incoming,outgoing)
        if intent==2:
            return outgoing==city.opposite(incoming)
        if intent==0:
            return abs(angle)<.12
        return .12<angle*intent<math.pi-.12
    def choose(self):
        planned=self.exit_turns.get(self.edge())
        if planned is not None:return planned
        if self.intent is None:
            return super().choose()
        target=self.destination()
        arms=[h for h in city.road_arms(target) if city.edge_allowed(target,h)
              and self.matches(self.heading,h,self.intent)]
        if not arms:
            return super().choose()
        desired=self.intent*math.pi/2
        return min(arms,key=lambda h:abs(city.turn_angle(self.heading,h)-desired))
class InteractiveCity(city.City):
    def create_ego(self):
        return InteractiveCityCar()
    def ego_demand(self,energy,fast):
        return 72./3.6 if fast else super().ego_demand(energy,fast)
    def request_exit(self):
        car=self.ego
        if car.exit_edge is not None:return True
        start=car.edge()
        queue=[(start,[])];seen={start}
        for edge,path in queue:
            node,heading=edge
            dest=city.next_node(node,heading)
            if len(path)>=3 and heading<4 and not city.roundabout(node) and not city.roundabout(dest) and city.street_length(node,heading)>100.:
                car.exit_turns=dict(path)
                car.exit_edge=edge
                car.intent=car.next_intent=None
                return True
            if len(path)>=7:continue
            arms=[h for h in city.road_arms(dest) if city.edge_allowed(dest,h)]
            if edge==start and (car.turn or self.reserved.get(dest) is car or car in self.circle_reserved.get(dest,())):
                arms=[car.turn[0] if car.turn else car.choose()]
            elif len(arms)>1:
                arms=[h for h in arms if h!=city.opposite(heading)]
            for h in sorted(arms,key=lambda h:abs(city.turn_angle(heading,h))):
                nxt=(dest,h)
                if nxt in seen:continue
                seen.add(nxt);queue.append((nxt,[*path,(edge,h)]))
        return False
    def steer(self,intent):
        car=self.ego
        car.exit_turns.clear();car.exit_edge=None
        target=car.destination()
        if car.turn or self.reserved.get(target) is car or car in self.circle_reserved.get(target,()):
            car.next_intent=intent
        else:
            car.intent=intent
            car.next_intent=None
        return True
    def advance(self,dt,energy,fast,side,reduced):
        car=self.ego
        before=car.choices
        incoming=car.heading
        super().advance(dt,energy,fast,side,reduced)
        if car.choices!=before:
            if car.next_intent is not None:
                car.intent,car.next_intent=car.next_intent,None
            elif car.intent is not None and car.matches(incoming,car.heading,car.intent):
                car.intent=None
class Driving(drive.TrafficHighway):
    """Self-contained former visualiser, using simulated audio intensity."""
    shared_cockpit=True
    def __init__(self,side=1,mode="rolling",scenario=None):
        super().__init__(side,mode,scenario)
        self.drive_look_yaw=self.drive_look_pitch=0.
        self.drive_acceleration=0.
        self.city_speed=self.city.ego.speed*3.6
        self.city.side=side
        self.set_view_mode("cockpit")
        self.sound_enabled=True
        self.audio_tire_volume="medium"
        self.set_car_color((224,68,155))
        self.set_reduced_visibility(True)
        self.set_birds(False)
        self.set_balloons(False)
        self.odometer=0.
        self.battery_capacity_kwh=BATTERY_CAPACITY_KWH
        self.battery_kwh=self.battery_capacity_kwh
        self.ambient_clock=0.
        self.ambient_phase=0.
        self.service_animation=0.
        self.balance=200
        self.game_over=False
        self.walking=False
        self.walk_keys=set()
        self.walk_yaw=0.
        self.walk_complete=False
        self.laps=0
        self.lap_distance=0.
        self.lap_clean=True
        self.lap_reward=0
        self.section_clean=True
        self.overtake_requested=False
        self.busted_remaining=0.
        self.busted_notice=''
        self.fines=0
        self.ticket=None
        self.speeding_seen=0.
        self.camera_notice_until=0.
        self.start_parked()
    def start_parked(self):
        self.choose_parking_target()
        site=self.parking_target
        if site is None:
            site=next((x for x in self.exit_worlds(0.,drive.ROLLING_ROUTE) if x>=0.),None)
        if site is None:
            raise RuntimeError("No accessible service area on the route")
        self.service_sites.add(site)
        self.parking_target=self.service_site=site
        self.distance=site+drive.SERVICE_STOP
        self.speed=0.
        self.demand=road.MIN_KMH
        self.service_state="pause"
        self.service_pause=0.
        self.parking_requested=self.parking_preparing=self.parking_slow=True
        self.awaiting_stop_choice=True
        self.initial_parking=True
        self.recharge_selected=False
        self.traffic.advance(.001,self.distance,0.,set())
    def choose_stop(self,recharge=False):
        if self.game_over or not self.awaiting_stop_choice:
            return False
        self.awaiting_stop_choice=False
        self.recharge_selected=bool(recharge)
        if self.initial_parking or self.ticket=="fine":
            self.initial_parking=False
            if self.ticket=="fine":
                self.ticket=None
                police=self.traffic.police
                if police:
                    police.pop("escort",None)
                    police.pop("escort_site",None)
                    police["released"]=True
                    police["lights"]=False
            if recharge and self.battery_kwh < self.battery_capacity_kwh:
                self.service_state="pause"
                self.service_pause=drive.SERVICE_REST
            else:
                self.recharge_selected=False
                self.service_state="depart"
        return True
    def set_traffic_density(self,value):
        self.traffic.set_density(value,self.distance)
        self.city.traffic_density=value
    def set_car_color(self,color):
        self.car_color=tuple(max(0,min(255,int(c))) for c in color[:3])
        self.city.ego.paint_color=self.car_color
    def city_reset(self):
        self.city_module=city
        self.city=InteractiveCity()
        self.city.side=self.side
        self.city.traffic_density=getattr(self.traffic,"density","medium")
        self.city.ego.paint_color=getattr(self,"car_color",(224,68,155))
        self.city_distance=0.
        self.city_speed=self.city.ego.speed*3.6
        self.city_turn_steering=0.
    def steer(self,direction):
        if self.game_over or self.ticket in ("escort","fine"):
            return False
        if self.drive_type == "city":
            return self.city.steer(direction)
        if direction not in (-1,1):
            self.manual_lane=None
            self.cancel_lane_look()
            self.manual_lane_hold=0.
            return True
        return self.request_lane_change(direction)
    def request_city_exit(self):
        if self.game_over or self.awaiting_stop_choice or self.busted_remaining:return False
        if self.drive_type=="ring":
            self.ring_exit_requested=True
            self.set_overtake(False)
            if self.service_site is None:self.request_parking()
            return True
        if getattr(self,"city_exit_wait",0.)>0.:return True
        self.city_exit_wait=0.
        return self.city.request_exit()
    def advance_city_exit(self,dt):
        car=self.city.ego
        if car.exit_edge is None:return False
        if car.edge()!=car.exit_edge or car.turn or car.s<city.street_length(*car.exit_edge)*.55:return False
        self.city_exit_wait=5.
        car.exit_turns.clear();car.exit_edge=None
        return True
    def speed_limit(self,distance):
        signed=drive.signed_speed_limit(distance)
        return min(130.,super().speed_limit(distance),signed if signed is not None else 130.)
    def mandatory_speed_limit(self,distance):
        if (getattr(self,"overtake_active",False) or getattr(self,"overtake_recovering",False)) and not getattr(self,"parking_slow",False):
            return road.MAX_KMH
        return super().mandatory_speed_limit(distance)
    def set_overtake(self,enabled):
        super().set_overtake(bool(enabled) and not self.game_over and not self.busted_remaining and (self.overtake_active or self.ticket not in ("escort","fine")))
        if self.overtake_active:
            self.overtake_requested=False
    def posted_limit(self,world=None):
        world=self.distance if world is None else world
        if self.drive_type=="city":
            return float(self.city_speed_notice or 50)
        if self.service_site is not None:
            return 30. if self.distance-self.service_site>=drive.SERVICE_FORECOURT_BEGIN else 90.
        limit=130.
        if abs(drive.rolling_grade(world))>=drive.SLOPE_THRESHOLD:
            limit=min(limit,drive.SLOPE_LIMIT)
        signed=drive.signed_speed_limit(world)
        if signed is not None:
            limit=min(limit,signed)
        return limit
    def police_monitor(self,dt):
        p=self.traffic.police
        if self.ticket=="escort":
            if p is not None:
                p["escort"]=True
                p["escort_site"]=self.service_site if self.service_site is not None else self.parking_target
            return
        if self.ticket=="fine" or self.service_site is not None:
            return
        if p is None or p.get("released"):
            self.speeding_seen=0.
            if self.ticket=="detected":
                self.ticket=None
            return
        if self.ticket is None:
            if abs(p["x"]-self.distance)<=180. and self.speed>self.posted_limit()+3.:
                self.speeding_seen+=dt
            else:
                self.speeding_seen=0.
            if self.speeding_seen>=.6:
                self.ticket="detected"
                self.lap_clean=False
                p["lights"]=True
        if self.ticket=="detected" and p["x"]>self.distance+18.:
            self.ticket="escort"
            self.issue_fine()
            if self.game_over or self.busted_remaining:return
            self.cancel_lane_look()
            self.manual_lane=None
            self.manual_lane_hold=0.
            self.overtake_recovering=True
            self.request_parking()
            p["escort"]=True
            p["escort_site"]=self.parking_target
    def credit_distance(self,travelled,compliant=True):
        left=max(0.,travelled)
        section=drive.ROLLING_ROUTE/20.
        while left>1e-8:
            self.section_clean &= bool(compliant)
            remaining=section-(self.lap_distance%section)
            step=min(left,remaining)
            self.lap_distance+=step
            left-=step
            if step>=remaining-1e-8:
                self.lap_distance=round(self.lap_distance/section)*section
                if self.section_clean:self.lap_reward=min(100,self.lap_reward+5)
                self.section_clean=True
            if self.lap_distance>=drive.ROLLING_ROUTE-1e-8:
                self.lap_distance=0.
                self.laps+=1
                self.balance+=self.lap_reward
                self.lap_reward=0
    def request_overtake(self):
        if self.drive_type=="ring" and self.service_site is None and not self.game_over and not self.ticket and not self.overtake_active:
            self.overtake_requested=True
            return True
        return False
    def toggle_parking(self):
        if self.service_site is not None or self.ticket:return
        if self.parking_requested:
            self.parking_requested=self.parking_preparing=self.parking_slow=False
            self.parking_target=None
        else:self.request_parking()
    def start_accident(self):
        if not self.busted_remaining and not self.game_over:
            self.issue_fine(500,bust=True)
    def start_bust(self):
        if self.drive_type=="city":
            self.enter_pedestrian_mode()
            return
        self.busted_remaining=5.
        self.busted_notice="Busted"
        self.overtake_active=self.overtake_recovering=False
        self.overtake_requested=False
        self.cancel_lane_look()
    def advance_bust(self,dt):
        self.busted_remaining=max(0.,self.busted_remaining-dt)
        self.speed=max(0.,self.speed-45.*dt)
        self.distance+=self.speed/3.6*dt
        self.traffic.police={"x":self.distance+max(14.,self.speed/3.6*.65),
            "v":self.speed/3.6,"lane":self.lane,"to":self.lane,"elapsed":0.,
            "lights":True,"service_site":None}
        if self.busted_remaining<=0.:
            self.enter_pedestrian_mode()
    def toggle_faster(self):
        self.set_overtake(not self.overtake_active)
    def reset_after_accident(self):
        distance,battery=self.odometer,self.battery_kwh
        clock,phase=self.ambient_clock,self.ambient_phase
        economy=(self.balance,self.laps,self.lap_distance,self.fines)
        density=self.traffic.density
        options=(self.rain_level,self.snow_level,self.tire_effect,self.rough_road,self.sound_enabled)
        audio_settings={key:getattr(self,key) for key in ("audio_emergency","audio_road","audio_rain","audio_mode","audio_acceleration","audio_rotary","audio_tire_volume")}
        color=self.car_color
        super().reset_after_accident()
        self.balance,self.laps,self.lap_distance,self.fines=economy
        self.rain_level,self.snow_level,self.tire_effect,self.rough_road,self.sound_enabled=options
        for key,value in audio_settings.items():setattr(self,key,value)
        self.set_car_color(color)
        self.set_traffic_density(density)
        self.lap_clean=False
        self.odometer,self.battery_kwh=distance,battery
        self.ambient_clock,self.ambient_phase=clock,phase
    def ambient_signal(self,dt):
        self.ambient_clock += dt
        bpm=102.+22.*math.sin(self.ambient_clock/47.)+9.*math.sin(self.ambient_clock/17.)
        self.ambient_phase=(self.ambient_phase+dt*bpm/60.) % 1.
        energy=.40+.18*math.sin(self.ambient_clock/13.)+.10*math.sin(self.ambient_clock/5.)
        beat=max(0.,1.-self.ambient_phase/.15)
        return road.clamp(energy),beat
    def check_speed_cameras(self,before,after):
        if self.service_site is not None or not 0.<after-before<100.:
            return
        sites={site for site,_ in self.speed_camera_sites(before,after-before)}
        for site in sorted(sites):
            if before<site<=after and self.speed>self.posted_limit(site)+3.:
                self.issue_fine()
                self.camera_notice_until=self.drive_clock+4.
                if self.game_over or self.busted_remaining:return
    def issue_fine(self,amount=100,bust=False):
        if self.game_over or self.busted_remaining:return
        self.balance=max(0,self.balance-amount)
        self.fines+=1
        self.lap_clean=False
        self.section_clean=False
        if bust or not self.balance:self.start_bust()
    def enter_pedestrian_mode(self):
        self.busted_remaining=0.
        self.reset_drive_look()
        self.game_over=True
        self.stop_walking()
        self.walk_complete=False
        self.overtake_active=self.overtake_recovering=False
        self.awaiting_stop_choice=False
        self.parking_requested=self.parking_preparing=self.parking_slow=False
        self.parking_target=self.service_site=self.service_state=None
        self.ticket=None
        self.speed=self.city_speed=0.
        origin=self.city.ego.pose(self.side)[0] if self.drive_type=="city" else (0.,0.)
        ix,iz=city.grid_cell(origin)
        candidates=[]
        for x in range(ix-5,ix+6):
            for z in range(iz-5,iz+6):
                for b in city.buildings(x,z):
                    if b[-1]=="town hall":
                        candidates.append((math.dist(origin,city.node_world((x,z))),x,z,b))
        _,x,z,b=min(candidates)
        x0,z0,x1,z1,*_=b
        bx,bz=city.node_world((x,z))
        if z0-bz<(x0-bx)+7:
            mid=(x0+x1)/2
            bend=(mid,bz+6.)
            end=(mid,z0-1.6)
        else:
            mid=(z0+z1)/2
            bend=(bx+6.,mid)
            end=(x0-1.6,mid)
        self.set_drive_type("city")
        self.set_view_mode("simple")
        self.city_reset()
        self.walk_graph=walking_routes((x,z))
        point,goal,distances,steps=self.walk_graph
        start_key=min(distances,key=lambda k:abs(distances[k]-600.))
        self.walk_position=point(start_key)
        self.walk_target=end
        self.walk_entrance=[bend,end]
        self.walk_route_from(start_key)
        target=self.city.walking_route[0]
        direction=(target[0]-self.walk_position[0],target[1]-self.walk_position[1])
        self.walk_yaw=math.atan2(direction[0],direction[1])
        self.walk_heading=(math.sin(self.walk_yaw),math.cos(self.walk_yaw))
        self.city.walk_pitch=0.
        self.walk_replan=0.
        self.city.cars.remove(self.city.ego)
        self.city.ego.pose=lambda side:(self.walk_position,self.walk_heading)
        self.city.ego.speed=0.
        self.city_speed=0.
        self.city.spawn_clock=0.
        self.city.tire_shake=0.
    def set_walk_key(self,key,pressed):
        if not self.game_over:return
        if pressed:self.walk_keys.add(key)
        else:self.walk_keys.discard(key)
        self.walking=bool(self.walk_keys)
    def stop_walking(self):
        self.walk_keys.clear()
        self.walking=False
    def reset_drive_look(self):
        self.drive_look_yaw=self.drive_look_pitch=0.
        self.city.look_yaw=self.city.look_pitch=0.
    def look_driving(self,dx,dy):
        if self.game_over:return
        yaw_limit=math.radians(85 if self.drive_type=="city" else 30)
        pitch_limit=math.radians(20 if self.drive_type=="city" else 15)
        self.drive_look_yaw=road.clamp(self.drive_look_yaw+dx*.004,-yaw_limit,yaw_limit)
        self.drive_look_pitch=road.clamp(self.drive_look_pitch-dy*.004,-pitch_limit,pitch_limit)
        self.city.look_yaw=self.drive_look_yaw
        self.city.look_pitch=self.drive_look_pitch
    def look_pedestrian(self,dx,dy):
        if not self.game_over or self.walk_complete:return
        self.walk_yaw=(self.walk_yaw+dx*.004+math.pi)%math.tau-math.pi
        self.walk_heading=(math.sin(self.walk_yaw),math.cos(self.walk_yaw))
        self.city.walk_pitch=road.clamp(self.city.walk_pitch-dy*.004,-math.radians(19),math.radians(19))
    def walk_route_from(self,key):
        point,goal,distances,steps=self.walk_graph
        route=[point(key)]
        while key!=goal:
            key=steps[key]
            route.append(point(key))
        route.extend(self.walk_entrance)
        self.walk_segment_start=self.walk_position
        self.city.walking_route=route
        self.update_walk_route()
    def update_walk_route(self):
        route=self.city.walking_route
        while len(route)>1 and math.dist(self.walk_position,route[0])<1.6:
            self.walk_segment_start=route.pop(0)
        self.city.walking_start=self.walk_segment_start
    def walk_remaining(self):
        if self.walk_complete:return 0.
        route=[self.walk_position,*self.city.walking_route]
        return sum(math.dist(a,b) for a,b in zip(route,route[1:]))
    def rejoin_walk_route(self):
        route=self.city.walking_route
        if not route:return
        a,b=self.walk_segment_start,route[0]
        px,pz=self.walk_position
        dx,dz=b[0]-a[0],b[1]-a[1]
        ratio=road.clamp(((px-a[0])*dx+(pz-a[1])*dz)/max(.001,dx*dx+dz*dz))
        if math.dist((px,pz),(a[0]+ratio*dx,a[1]+ratio*dz))<10.:return
        point,goal,distances,steps=self.walk_graph
        for key in sorted(distances,key=lambda k:math.dist(self.walk_position,point(k))+distances[k]*.05)[:24]:
            dest=point(key);length=math.dist(self.walk_position,dest)
            if length>100.:continue
            count=max(1,math.ceil(length/2.))
            if all(self.pedestrian_position_clear((px+(dest[0]-px)*i/count,pz+(dest[1]-pz)*i/count)) for i in range(1,count+1)):
                self.walk_route_from(key)
                break
    def pedestrian_position_clear(self,pos):
        if not city.pedestrian_clear(pos):return False
        ix,iz=city.grid_cell(pos)
        for x in range(ix-1,ix+2):
            for z in range(iz-1,iz+2):
                for x0,z0,x1,z1,*_ in city.buildings(x,z):
                    if x0-.34<pos[0]<x1+.34 and z0-.34<pos[1]<z1+.34:return False
        return True
    def advance_pedestrian(self,dt):
        if self.walk_complete:return
        self.city.advance(dt,0.,False,self.side,self.traffic.reduced)
        turn=int(bool(self.walk_keys&{'right','d'}))-int(bool(self.walk_keys&{'left','a'}))
        if turn:
            self.walk_yaw=(self.walk_yaw+turn*1.65*dt+math.pi)%math.tau-math.pi
            self.walk_heading=(math.sin(self.walk_yaw),math.cos(self.walk_yaw))
        forward=int(bool(self.walk_keys&{'up','w'}))-int(bool(self.walk_keys&{'down','s'}))
        if not forward:return
        f=self.walk_heading
        travel=forward*(4.2 if 'shift' in self.walk_keys else 1.6)*dt
        dx,dz=f[0]*travel,f[1]*travel
        x,z=self.walk_position
        if self.pedestrian_position_clear((x+dx,z)):x+=dx
        if self.pedestrian_position_clear((x,z+dz)):z+=dz
        self.walk_position=(x,z)
        self.update_walk_route()
        self.walk_replan+=dt
        if self.walk_replan>=1.:
            self.walk_replan=0.
            self.rejoin_walk_route()
        if math.dist(self.walk_position,self.walk_target)<=1.4:
            self.stop_walking()
            self.city.walking_route=[]
            self.walk_complete=True
    def draw_city(self,painter,width,height):
        if not self.game_over:
            super().draw_city(painter,width,height)
            if getattr(self,"city_exit_wait",0.)>0.:
                from PyQt6.QtCore import QRectF,Qt
                from PyQt6.QtGui import QColor
                from i18n import i18n_app
                label=i18n_app("game/driving")
                w=min(260.,width-8.)
                rect=QRectF((width-w)/2,height*.32,w,42.)
                painter.save()
                try:
                    painter.setPen(Qt.PenStyle.NoPen);painter.setBrush(QColor(13,25,40,230))
                    painter.drawRoundedRect(rect,6,6);painter.setPen(QColor(255,255,255))
                    painter.drawText(rect,Qt.AlignmentFlag.AlignCenter,f"{label('Exit to ring road')} — {math.ceil(self.city_exit_wait)} s")
                finally:painter.restore()
            return
        from PyQt6.QtCore import QRectF,Qt
        from PyQt6.QtGui import QColor
        view=self.city_projection(width,height)
        self.city_world(painter,view,self.light()[0])
        self.draw_minimap(painter,view)
        tr=city.translator()
        from i18n import i18n_app
        label=i18n_app("game/driving")
        w=min(560.,width-8.)
        painter.setBrush(QColor(13,25,40,230));painter.setPen(Qt.PenStyle.NoPen)
        rect=QRectF((width-w)/2,8.,w,56.)
        painter.drawRoundedRect(rect,6,6)
        painter.setPen(QColor(255,255,255))
        painter.drawText(rect,Qt.AlignmentFlag.AlignCenter,
                         label("Game over — pedestrian")+"\n"+
                         f"{tr('Town hall')}: {self.walk_remaining():.0f} m · "+label("↑↓ Walk · ←→ Turn · Shift: run"))
        self.city.draw_inspection(painter,width,height)
    def advance_effects(self,dt,before_speed):
        speed=self.city_speed if self.drive_type=="city" else self.speed
        self.drive_acceleration=road.clamp((speed-before_speed)/3.6/max(dt,.001),-5.,3.)
        if not self.tire_effect or min(speed,before_speed)>12.:
            self.tire_load=self.tire_shake=0.
        else:
            accel=(speed-before_speed)/3.6/max(dt,.001)
            target=road.clamp(-accel*.20,-.65,.65) if abs(accel)>.35 else 0.
            self.tire_shake+=(target-self.tire_shake)*min(1.,dt*9.)
            if abs(self.tire_shake)<.002:self.tire_shake=0.
            self.tire_load=abs(self.tire_shake)
        self.city.tire_shake=self.tire_shake
    def advance_game(self,dt):
        dt=road.clamp(dt,0.,.12)
        if not dt:return
        if self.game_over:
            self.advance_pedestrian(dt)
            return
        if self.busted_remaining:
            self.advance_bust(dt)
            return
        if self.awaiting_stop_choice:
            self.drive_acceleration=0.
            return
        if self.drive_type=="city" and getattr(self,"city_exit_wait",0.)>0.:
            self.city_exit_wait=max(0.,self.city_exit_wait-dt)
            self.drive_acceleration=0.
            self.city.ego.speed=max(0.,self.city.ego.speed-2.5*dt)
            self.city_speed=self.city.ego.speed*3.6
            if not self.city_exit_wait:
                self.set_drive_type("ring")
                self.speed=self.city_speed
            return
        if self.drive_type=="ring" and getattr(self,"ring_exit_requested",False):
            wait=getattr(self,"ring_exit_wait",0.)
            if wait>0.:
                self.ring_exit_wait=max(0.,wait-dt)
                self.speed=0.
                if not self.ring_exit_wait:
                    self.ring_exit_requested=False
                    self.service_site=self.service_state=self.parking_target=None
                    self.parking_requested=self.parking_preparing=self.parking_slow=False
                    self.set_drive_type("city")
                    self.city.ego.speed=0.
                    self.city_speed=0.
                return
            if self.service_site is None:
                self.request_parking()
        self.service_animation+=dt
        before=self.city.distance if self.drive_type == "city" else self.distance
        battery_before=self.battery_kwh
        before_speed=self.city_speed if self.drive_type=="city" else self.speed
        was_resting=self.service_state == "pause" and self.drive_type == "ring"
        energy,beat=self.ambient_signal(dt)
        if self.drive_type=="ring":
            self.police_monitor(dt)
            if self.game_over or self.busted_remaining:return
        self.advance(dt,energy,beat)
        if self.busted_remaining:return
        if self.drive_type=="ring" and getattr(self,"ring_exit_requested",False) and self.service_state=="pause":
            self.awaiting_stop_choice=False
            self.ring_exit_wait=5.
            self.speed=0.
            return
        after=self.city.distance if self.drive_type == "city" else self.distance
        travelled=max(0.,after-before)
        if travelled>road.MAX_KMH/3.6*dt+1.:
            travelled=0.
        if self.drive_type=="ring":
            self.check_speed_cameras(before,after)
            if self.game_over or self.busted_remaining:return
            self.credit_distance(travelled,self.speed<=self.posted_limit()+.5)
        self.odometer += travelled
        self.advance_effects(dt,before_speed)
        grade=((drive.rolling_elevation(after)-drive.rolling_elevation(before))/travelled
               if self.drive_type=="ring" and travelled>1.e-6 else 0.)
        speed=self.city_speed if self.drive_type=="city" else self.speed
        if was_resting:
            if self.recharge_selected:
                gain=self.battery_capacity_kwh*dt/drive.SERVICE_REST
                self.battery_kwh=min(self.battery_capacity_kwh,battery_before+gain)
        else:
            consumed=battery_energy_kwh(travelled,before_speed,speed,grade,dt)
            self.battery_kwh=road.clamp(battery_before-consumed,0.,self.battery_capacity_kwh)
        if self.drive_type=="city":self.advance_city_exit(dt)
        if self.battery_kwh<=0. and battery_before>0.:
            self.issue_fine(200,bust=True)
            return
        if was_resting and self.service_state!="pause":
            self.recharge_selected=False
        if self.drive_type=="ring" and self.service_state=="pause" and not was_resting:
            self.awaiting_stop_choice=True
            self.recharge_selected=False
            if self.ticket=="escort":
                self.ticket="fine"
                self.service_pause=0.
        if self.drive_type == "ring" and self.battery_kwh < self.battery_capacity_kwh*CHARGE_REQUEST_FRACTION and not self.parking_requested and self.service_site is None:
            self.request_parking()
