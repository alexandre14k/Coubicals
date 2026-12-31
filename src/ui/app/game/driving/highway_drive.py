"""Driving simulator highway coordinator and compatibility exports."""
import math
import random
from PyQt6.QtCore import QPointF,QRectF,Qt
from PyQt6.QtGui import (
    QBrush,
    QColor,
    QImage,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QPen,
    QRadialGradient,
)
from coubicals_driving_highway import (
    AMBULANCE_LENGTH,
    CAMERA_HEIGHT,
    CAMERA_LANE,
    EXIT_LENGTH,
    FAR,
    HighwayScene,
    LANE_WIDTH,
    MAX_KMH,
    MEDIAN,
    MIN_KMH,
    POLICE_ID,
    PoliceTraffic,
    ROAD_EDGE,
    RoadProjection,
    SHOULDER,
    ambulance_lights,
    car_style,
    clamp,
    exit_offset,
    mix,
    police_flash,
    polygon,
    road_center,
    road_light,
    road_tangent,
    roadside,
    small_lamp,
    smooth,
    solid_box,
    straight_remaining,
    strip,
    vehicle_sprite,
    vehicle_visible,
)
from coubicals_driving_highway_variants import ScenicHighway
from datetime import datetime
from functools import lru_cache
import importlib.util
import sys
from pathlib import Path
def _load_helper(name):
    key= "coubicals_driving_" + name
    if key not in sys.modules:
        spec=importlib.util.spec_from_file_location(key,Path(__file__).with_name(name + ".py"))
        if spec is None or spec.loader is None:
            raise ImportError("Cannot load driving simulator helper: " + name)
        module=importlib.util.module_from_spec(spec)
        sys.modules[key]=module
        try:
            spec.loader.exec_module(module)
        except Exception:
            sys.modules.pop(key,None)
            raise
    return sys.modules[key]
for _name in ('universe', 'weather', 'vehicles', 'steering', 'signs', 'view'):
    _load_helper(_name)
from coubicals_driving_signs import SignsMixin,draw_grade_triangle,rolling_translator
from coubicals_driving_steering import SteeringMixin
from coubicals_driving_universe import (
    CHANGE_SECONDS,
    EGO_LENGTH,
    EXIT_HALF_WIDTH,
    EXIT_JOIN_END,
    EXIT_MARK_OFFSET,
    FARM_HALF_LENGTH,
    INNER,
    MERGE_ID,
    ROLLING_LAKES,
    ROLLING_ROUTE,
    ROLLING_SHEEP_ZONES,
    SERVICE_FORECOURT_BEGIN,
    SERVICE_FORECOURT_END,
    SERVICE_FORECOURT_WIDTH,
    SERVICE_MERGE,
    SERVICE_OFFSET,
    SERVICE_REST,
    SERVICE_STOP,
    SLOPE_DECELERATION,
    SLOPE_LIMIT,
    SLOPE_SAMPLE,
    SLOPE_THRESHOLD,
    TUNNEL_ANCHORS,
    TUNNEL_BRAKING,
    TUNNEL_CLEARANCE,
    TUNNEL_LENGTH,
    TUNNEL_SIGN_OFFSET,
    TUNNEL_SPEED,
    TUNNEL_TRANSITION,
    UniverseMixin,
    VALLEY_DROP,
    VALLEY_HALF,
    VALLEY_SITES,
    VALLEY_TRANSITION,
    VALLEY_WATER_HALF,
    WORK_ID,
    WORK_LENGTH,
    WORK_LIMIT,
    WORK_NOTICE,
    WORK_SITES,
    WORK_TAPER_STOP,
    exit_join_end,
    grade_sign_at_grid,
    next_slope_grid,
    rolling_coast,
    rolling_elevation,
    rolling_grade,
    rolling_lake,
    rolling_lake_breakpoints,
    rolling_portals,
    rolling_profile,
    rolling_raw_profile,
    rolling_sheep,
    rolling_speed_zone,
    rolling_tunnel,
    rolling_tunnel_bounds,
    rolling_tunnel_speed,
    route_sites,
    service_exit,
    service_joining,
    service_offset,
    signed_speed_limit,
    slope_grid_grade,
    slope_speed_limit,
    valley_at,
    valley_floor,
    valley_sites,
    winter_forest,
    work_ahead,
    work_closed,
    work_speed,
    works_sites,
)
from coubicals_driving_vehicles import RoadworksTraffic,VehiclesMixin
from coubicals_driving_view import (
    CityProjection,
    DriveProjection,
    LookCamera,
    REDUCED_VISIBILITY,
    RearProjection,
    VISIBILITY_FADE_START,
    ViewMixin,
    WirePainter,
)
from coubicals_driving_weather import (
    BALLOON_PALETTES,
    BALLOON_PATTERNS,
    BALLOON_RADIUS_METERS,
    CLOUD_COVER,
    CLOUD_DIM,
    CLOUD_SKY_HORIZON,
    EARTH_RADIUS,
    LAUNCH_MOON_PHASE,
    ROLLING_DEFAULT,
    ROLLING_LABELS,
    ROLLING_LIGHTS,
    WINTER_CLOUD_DIM,
    WeatherMixin,
    balloon_fabric,
    balloon_field,
    balloon_radius,
    cloud_blue,
    cloud_field,
    cloud_projection,
    cloud_shape,
    draw_balloon_field,
    draw_bird_flocks,
    draw_cloud_deck,
    draw_cloud_light,
    draw_moon_disc,
    rolling_local_scenario,
)
class TrafficHighway(UniverseMixin,WeatherMixin,VehiclesMixin,SteeringMixin,SignsMixin,ViewMixin,ScenicHighway):
    def __init__(self,side=1,mode="normal",scenario=None):
        super().__init__()
        self.side=side
        self.mode=mode
        self.season= "winter" if mode == "winter" else "summer"
        self.drive_type= "ring"
        self.city_detail= "low"
        self.render_mode= "content"
        self.chase_view=False
        self.speed_unit="km/h"
        if scenario is None:
            scenario=rolling_local_scenario() if mode=="rolling" else "night" if mode=="night" else ROLLING_DEFAULT
        self.scenario=scenario if scenario in ROLLING_LIGHTS else ROLLING_DEFAULT
        self.traffic=RoadworksTraffic() if mode=="rolling" else PoliceTraffic(mode == "desert",False)
        if mode=="rolling":
            self.traffic.exit_sites=lambda position,reach:(site for site in self.exit_worlds(position,reach) if not self.is_service_exit(site))
            self.traffic.speed_zone=rolling_speed_zone
        self.middle_separator=True
        self.cockpit=False
        self.reduced_visibility=False
        self.steering_angle=0.
        self.lane=0
        self.motion=0.
        self.change_from=self.change_to=0
        self.change_elapsed=0.
        self.manual_lane=None
        self.manual_lane_hold=0.
        self.braking=0.
        self.drive_clock=0.
        self.demand=self.speed
        self.rng=random.Random()
        self.cloud_cover="partial"
        self.balloons=balloon_field(self.rng)
        self.balloons_enabled=True
        self.rail_seed=self.rng.randrange(2**30)
        self.moon_seed=LAUNCH_MOON_PHASE
        self.snow=[[self.rng.random(),self.rng.random(),self.rng.uniform(.4,3.0),
                      self.rng.random()] for _ in range(240)]
        self.snow_strength=.30
        self.snow_target=.30
        self.wind=0.
        self.wind_down=0.
        self.wind_offset=0.
        self.wind_velocity=0.
        self.wind_phase=[0.,0.]
        self.rain_phase=0.
        self.weather_aspect=16./9
        self.next_weather=self.rng.uniform(8,18)
        self.fog_enabled=False
        self.fog_level=0
        self.mirror_mode='auto'
        self.light_intensity='medium'
        self.audio_emergency=True
        self.audio_road=True
        self.audio_acceleration=True
        self.audio_rotary=False
        self.audio_rain=True
        self.audio_mode="outside"
        self.birds_enabled=True
        self.fog_strength=0.
        self.fog_target=0.
        self.next_fog=self.rng.uniform(25,65)
        self.slow_until=0.
        self.next_slow=self.rng.uniform(9,28)
        self.service_site=None
        self.service_state=None
        self.service_pause=0.
        self.parking_requested=False
        self.parking_target=None
        self.parking_slow=False
        self.parking_preparing=False
        self.parking_retry=0.
        self.service_sites=set()
        self.rain_level=2
        self.snow_level=2
        self.tire_effect=False
        self.rough_road=False
        self.tire_shake=0.
        self.tire_load=0.
        self.sound_enabled=False
        self.grade_notice=None
        self.city_speed_notice=None
        self.road_notices={}
        self.city_notice_key=None
        self.next_service=120.
        self.wipers=False
        self.rain=False
        self.snow_override=None
        self.wind_enabled=False
        self.wind_direction="front"
        self.city_reset()
        self.headlights=None
    def reset_after_accident(self):
        side,mode,scenario,lights,season,fog=self.side,self.mode,self.scenario,self.headlights,self.season,self.fog_enabled
        drive_type,city_detail,render_mode=self.drive_type,self.city_detail,self.render_mode
        chase_view,speed_unit=self.chase_view,self.speed_unit
        separator,reduced=self.middle_separator,self.traffic.reduced
        cockpit,visibility=self.cockpit,self.reduced_visibility
        birds=self.birds_enabled
        clouds,balloons,balloons_enabled=self.cloud_cover,self.balloons,self.balloons_enabled
        wipers,rain=self.wipers,self.rain
        snow,wind,direction=self.snow_override,self.wind_enabled,self.wind_direction
        police_delay=max(0.,self.traffic.next_police-self.traffic.clock)
        self.__init__(side,mode,scenario)
        self.traffic.next_police=police_delay
        self.middle_separator=separator
        self.cockpit=cockpit
        self.wipers=wipers
        self.rain=rain
        self.snow_override=snow
        self.wind_enabled=wind
        self.wind_direction=direction
        self.reduced_visibility=visibility
        self.birds_enabled=birds
        self.cloud_cover,self.balloons,self.balloons_enabled=clouds,balloons,balloons_enabled
        self.set_less_traffic(reduced)
        self.scenario=scenario
        self.headlights=lights
        self.set_season(season)
        self.set_drive_type(drive_type)
        self.set_city_detail(city_detail)
        self.set_render_mode(render_mode)
        self.chase_view=chase_view
        self.speed_unit=speed_unit
        self.set_fog(fog)
    def set_drive_type(self,value):
        if value not in ("ring","city"):
            raise ValueError("Invalid driving scenario")
        if value!=self.drive_type:
            self.wind_offset=self.wind_velocity=0.
            self.city.ego.wind_offset=0.
        self.drive_type=value
        self.grade_notice=None
        self.city_speed_notice=None
        self.road_notices={}
        self.city_notice_key=None
        self.cancel_lane_look()
        self.manual_lane=None
        self.manual_lane_hold=0.
    def set_tire_effect(self,enabled):
        self.tire_effect=bool(enabled)
    def set_rough_road(self,enabled):
        self.rough_road=bool(enabled)
    def set_sound(self,enabled):
        self.sound_enabled=bool(enabled)
    def advance(self,elapsed,energy,beat):
        if self.drive_type=="city":
            dt=clamp(elapsed,0.,.12)
            self.drive_clock+=dt
            self.city_advance(dt,energy)
            car=self.city.ego
            if car.turn:
                self.city_notice_key=None
            elif car.heading<4 and car.s>=self.city_module.speed_sign_offset(car.node):
                key=(car.node,car.heading)
                if key!=self.city_notice_key:
                    self.city_notice_key=key
                    self.city_speed_notice=self.city_module.street_speed_limit(car.node,car.heading)
                    self.road_notices["speed"]=(self.city_speed_notice,self.drive_clock)
            self.advance_fog(dt)
            self.advance_wind(dt)
            if self.snow_enabled:self.advance_snow(dt)
            self.advance_steering(dt)
            return
        if self.advance_accident(elapsed):
            return
        dt=min(max(0.,elapsed),.12)
        old_position,old_speed=self.distance,self.speed
        old_service=self.service_site
        self.speed=self.demand
        self.advance_cruise(elapsed,energy,beat,allow_overtake=False)
        self.demand=self.speed
        self.distance,self.speed=old_position,old_speed
        if dt <= 0:
            return
        self.drive_clock += dt
        self.advance_fog(dt)
        self.advance_wind(dt)
        if self.snow_enabled:
            self.advance_snow(dt)
        if self.winter:
            if self.drive_clock >= self.next_slow:
                self.slow_until=self.drive_clock + self.rng.uniform(3,9)
                self.next_slow=self.slow_until + self.rng.uniform(12,35)
        self.advance_traffic(dt)
        self.advance_grade_notice(old_position,self.distance)
        if self.mode=="rolling" and old_service is None and self.service_site is None and 0.<self.distance-old_position<=100.:
            previous,current=signed_speed_limit(old_position),signed_speed_limit(self.distance)
            if previous!=current:
                self.road_notices["speed"]=(current,self.drive_clock)
        self.advance_steering(dt)
    def scene_objects(self,view):
        reach=self.forward_range
        objects=[]
        for item in self.sign_items(view):
            if item[0]>=reach:continue
            world=view.distance+item[0]
            if self.mode=="rolling" and any(site-25<world<site+EXIT_LENGTH+25 for site in self.exit_worlds(world,EXIT_LENGTH+25)):
                continue
            objects.append(item)
        farms=list(self.farm_worlds(view.distance+reach/2,reach/2+FARM_HALF_LENGTH)) if self.mode=="rolling" else []
        first=math.ceil((view.distance + view.near) / 29)
        last=math.floor((view.distance + reach) / 29)
        if self.mode=="winter":
            first-=1
            last+=1
        for i in range(first,last + 1):
            d=i * 29 - view.distance
            xl,xr,hl,hr,tl,tr=roadside(i)
            if self.mode == "normal":
                objects.extend(((d, "tree",-xl,hl,tl),(d, "tree",xr,hr,tr)))
            elif self.mode=="rolling":
                if rolling_tunnel(view.distance+d,12) or valley_at(view.distance+d,14) is not None:
                    continue
                if rolling_sheep(view.distance+d) and i%3==0:
                    rng=random.Random(i*8159+73)
                    for n in range(3):
                        dep=d+rng.uniform(-7,7)
                        if view.near+2<dep<reach:
                            objects.append((dep,"sheep",self.side*rng.uniform(25,46),0,i*3+n))
                for side,h,variant,offset in ((-1,hl,tl,xl),(1,hr,tr,xr)):
                    if side==-self.side and rolling_lake(view.distance+d)>2:
                        continue
                    if side==self.side and rolling_sheep(view.distance+d):
                        continue
                    if self.in_farm(farms,view.distance+d,side):
                        continue
                    if not (side==self.side and any(site-25<view.distance+d<site+EXIT_LENGTH+25
                            for site in self.exit_worlds(view.distance+d,0.))):
                        objects.append((d,"tree",side*(12+offset*.44),h,variant))
                    extra=d+11.
                    if view.near<extra<reach and valley_at(view.distance+extra,12) is None and not self.in_farm(farms,view.distance+extra,side) and not (side==self.side and any(
                            site-25<view.distance+extra<site+EXIT_LENGTH+25
                            for site in self.exit_worlds(view.distance+extra,0.))):
                        objects.append((extra,"tree",side*(55+offset*1.6),h*1.12,(variant+1)%3))
            elif self.mode=="winter":
                for world,x,h,variant in winter_forest(i):
                    depth=world-view.distance
                    if view.near<depth<reach:
                        objects.append((depth,"tree",x,h,variant))
            if view.near<=d<=reach and i % 2 == 0:
                objects.extend((d, "post",side * (SHOULDER + .3),0,0) for side in (-1,1)
                               if not (side==self.side and self.mode=="rolling" and any(
                                   site-12<view.distance+d<site+EXIT_LENGTH+12
                                   for site in self.exit_worlds(view.distance+d,12.))))
            if self.mode == "normal" and i % 5 == 0:
                objects.append((d, "lamp",self.side * (SHOULDER + .9),0,0))
        exit_indices={car["index"] for car in self.traffic.exit_cars}
        merges={car["index"]:car for car in getattr(self.traffic,"work_merges",())}
        for lane in range(4):
            direction=self.side if lane < 2 else -self.side
            lateral=direction * (CAMERA_LANE if lane % 2 == 0 else INNER)
            for center,velocity,length,i in self.traffic.vehicles(lane,self.distance,self.drive_clock):
                if i==POLICE_ID or i in merges or (lane==0 and i in exit_indices):
                    continue
                depth=center - self.distance - length / 2
                if vehicle_visible(view,depth,length,reach):
                    objects.append((depth, "truck" if length>15 else "bus" if length>10 else "ambulance" if length==AMBULANCE_LENGTH else "car",lateral,lane,i))
        for car in merges.values():
            depth=car["x"]-self.distance-car["length"]/2
            if vehicle_visible(view,depth,car["length"],reach):
                objects.append((depth,"truck" if car["length"]>15 else "bus" if car["length"]>10 else "ambulance" if car["length"]==AMBULANCE_LENGTH else "car",self.traffic.merge_lateral(car,self.side),1,car["index"]))
        for car in self.traffic.exit_cars:
            depth=car["x"]-self.distance-EGO_LENGTH/2
            if vehicle_visible(view,depth,EGO_LENGTH,reach):
                objects.append((depth,"exit_car",self.exit_lateral(car["x"],car["site"]),0,car["index"]))
        police=self.traffic.police_record()
        if police:
            depth=police[0]-self.distance-police[2]/2
            if vehicle_visible(view,depth,police[2],reach):
                objects.append((depth,"car",self.police_lateral(),0,POLICE_ID))
        if self.mode == "rolling":
            for world,kind in self.speed_camera_sites(view.distance+view.near,reach-view.near):
                d=world-view.distance
                objects.append((d,"speed_camera",self.side*(SHOULDER+2.3),0,0))
                if kind=="service" and d>view.near+4.:
                    objects.append((d-4.,"tree",self.side*(SHOULDER+4.8),5.4,1))
            for world in self.speed_camera_warnings(view.distance+view.near,reach-view.near):
                lateral=SHOULDER+2.3
                for site in self.exit_worlds(world,0.):
                    if site<=world<=site+EXIT_LENGTH:
                        lateral=max(lateral,abs(self.exit_lateral(world,site))+EXIT_HALF_WIDTH+2.)
                objects.append((world-view.distance,"speed_camera_warning",self.side*lateral,0,0))
            objects.extend(self.tunnel_sign_items(view,reach))
            objects.extend(self.grade_sign_items(view,reach))
            objects.extend(self.works_items(view,reach))
            objects.extend(self.ship_items(view.distance,reach))
            for site in self.exit_worlds(view.distance,reach+600):
                notice=self.exit_notice_distance(site,self.rail_seed)
                if notice is None:
                    continue
                d=site-view.distance-notice
                if view.near<d<reach:
                    objects.append((d,"exit_sign",self.side*(SHOULDER+1.5),site,notice))
                marker=site+55.
                depth=marker-view.distance
                if view.near<depth<reach:
                    lateral=self.side*(max(SHOULDER,abs(self.exit_lateral(marker,site))+EXIT_HALF_WIDTH)+1.4)
                    objects.append((depth,"exit_marker",lateral,site,0))
            objects.extend(self.service_items(view,self.exit_worlds(view.distance,reach),reach))
            objects.extend(self.bridge_items(view))
            for site,side,variant in farms:
                depth=site-view.distance
                if depth+50>view.near and depth-9<reach:
                    objects.append((max(view.near,depth-9),"farm",side,site,variant))
            for site in self.village_worlds(view.distance,reach+70):
                depth=site-view.distance
                if depth+64>view.near and depth<reach:
                    objects.append((max(view.near,depth),"village",0,site,0))
        return sorted(objects,key=lambda item:-item[0])
    def draw_objects(self,painter,view,day,haze):
        for item in self.scene_objects(view):
            self.draw_scene_object(painter,view,item,day,haze)
    def draw_scene_object(self,painter,view,item,day,haze):
        d,kind,lateral,value,index=item
        if kind=="ego":
            self.draw_chase_car(painter,view,day,haze)
            return
        if kind in ("tree","post","lamp","sheep"):
            p=view.point(lateral,d)
            scale=view.scale(d)
            extent=(value if kind=="tree" else 10. if kind=="lamp" else 2.)*scale
            if (p.x() < -extent-2 or p.x() > view.width+extent+2
                    or p.y() < -extent-2 or p.y() > view.height+extent+2):
                return
        center=None
        if kind in ("car","truck","bus","ambulance") and value>=2 and self.middle_separator:
            center=0.
        opacity=1-self.visibility_fade(d)
        if kind=="exit_car":
            car=next((c for c in self.traffic.exit_cars if c["index"]==index),None)
            if car:
                opacity*=smooth((EXIT_LENGTH-(car["x"]-car["site"]))/35.)
        if opacity<=.002:
            return
        if center is None and kind not in ("car","exit_car","truck","bus","ambulance","farm","village"):
            return self._draw_scene_object(painter,view,item,day,haze)
        painter.save()
        try:
            painter.setOpacity(1.)
            if center is not None:
                painter.setClipPath(self.barrier_visibility(view,center),Qt.ClipOperation.IntersectClip)
            self._draw_scene_object(painter,view,item,day,haze)
            self.ring_vehicle_signals(painter,view,item)
        finally:
            painter.restore()
    def _draw_scene_object(self,painter,view,item,day,haze):
        d,kind,lateral,value,index=item
        fog=min(.99 if self.winter else .86,self.depth_fog(d))
        if kind.startswith("charge_"):
            self.draw_service_item(painter,view,item,day,haze)
        elif kind.startswith("work_"):
            self.draw_work_fixture(painter,view,item,day,haze)
        elif kind=="speed_camera_warning":
            pt=view.point(lateral,d);top=view.point(lateral,d,3.2);unit=view.scale(d)
            if unit<.8:return
            painter.save()
            try:
                painter.setPen(QPen(QColor(*mix((71,77,80),haze,fog)),max(1.,unit*.1)))
                painter.drawLine(pt,top)
                w,h=unit*2.35,unit*2.55
                rect=QRectF(top.x()-w/2,top.y()-h*.75,w,h)
                painter.setBrush(QColor(*mix((248,247,237),haze,fog)))
                painter.setPen(QPen(QColor(*mix((37,40,44),haze,fog)),max(.8,unit*.08)))
                painter.drawRoundedRect(rect,max(1.,unit*.09),max(1.,unit*.09))
                x,y=top.x(),rect.top()+h*.34
                painter.setPen(Qt.PenStyle.NoPen)
                painter.setBrush(QColor(*mix((24,28,32),haze,fog)))
                painter.drawRoundedRect(QRectF(x-unit*.62,y-unit*.34,unit*1.24,unit*.68),unit*.08,unit*.08)
                painter.drawRect(QRectF(x-unit*.29,y-unit*.50,unit*.52,unit*.18))
                painter.setBrush(QColor(*mix((245,245,236),haze,fog)))
                painter.drawEllipse(QPointF(x,y),unit*.23,unit*.23)
                painter.setBrush(QColor(*mix((24,28,32),haze,fog)))
                painter.drawEllipse(QPointF(x,y),unit*.14,unit*.14)
                if unit>3.:
                    font=painter.font();font.setBold(True);font.setPixelSize(max(5,round(unit*.43)));painter.setFont(font)
                    painter.setPen(QColor(*mix((24,28,32),haze,fog)))
                    painter.drawText(QRectF(rect.left(),rect.top()+h*.58,w,h*.36),Qt.AlignmentFlag.AlignCenter,"500 m")
            finally:painter.restore()
        elif kind=="speed_camera":
            pt=view.point(lateral,d);unit=view.scale(d)
            painter.setPen(QPen(QColor(*mix((71,77,80),haze,fog)),max(1.,unit*.12)))
            painter.drawLine(pt,view.point(lateral,d,2.4))
            top=view.point(lateral,d,2.45)
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(*mix((150,155,158),haze,fog)))
            painter.drawRoundedRect(QRectF(top.x()-unit*.36,top.y()-unit*.4,unit*.72,unit*.62),1.,1.)
            painter.setBrush(QColor(*mix((22,25,30),haze,fog)))
            painter.drawEllipse(top,unit*.14,unit*.14)
        elif kind=="grade_sign":
            self.draw_grade_fixture(painter,view,item,day,haze)
        elif kind=="ship":
            self.draw_ship(painter,view,d,lateral,day,haze,index)
        elif kind in ("gantry","road_sign","city_signal","exit_sign","exit_marker","tunnel_limit","tunnel_end"):
            self.draw_traffic_fixture(painter,view,item,day,haze)
        elif kind == "tree":
            if self.mode == "rolling":
                world=view.distance+d
                if any(abs(world-site)<160 for site in self.bridge_worlds(world,160)):
                    return
                if lateral*self.side>0 and any(abs(world-site)<65 for site in self.village_worlds(world,65)):
                    return
                if self.desert_season:
                    self.draw_desert_tree(painter,view,d,lateral,value,index,day,haze,fog)
                elif self.winter:
                    self.draw_winter_tree(painter,view,d,lateral,value,index,day,haze,fog)
                elif self.season=="autumn":
                    self.draw_autumn_tree(painter,view,d,lateral,value,index,day,haze,fog)
                else:
                    HighwayScene.draw_tree(self,painter,view,d,lateral,value,index,day,haze,fog)
            elif self.desert_season:
                self.draw_desert_tree(painter,view,d,lateral,value,index,day,haze,fog)
            elif self.winter:
                self.draw_winter_tree(painter,view,d,lateral,value,index,day,haze,fog)
            elif self.season=="autumn":
                self.draw_autumn_tree(painter,view,d,lateral,value,index,day,haze,fog)
            else:
                self.draw_tree(painter,view,d,lateral,value,index,day,haze,fog)
        elif kind == "post":
            self.draw_post(painter,view,d,lateral,day,haze,fog)
        elif kind == "lamp":
            self.draw_lamp(painter,view,d,lateral,day,haze,fog)
        elif kind == "sheep":
            self.draw_sheep(painter,view,d,lateral,index,day,haze,fog)
        elif kind == "bridge":
            self.draw_bridge(painter,view,value-view.distance,value,day,haze)
        elif kind == "village":
            self.draw_village(painter,view,value-view.distance,value,day,haze)
        elif kind == "farm":
            self.draw_farm_buildings(painter,view,value-view.distance,lateral,index,day,haze)
        elif kind in ("truck","bus","ambulance"):
            self.city_vehicle(painter,view,max(view.near,d),lateral,
                              dict(kind=kind,id=index,length=19. if kind=="truck" else 6. if kind=="ambulance" else 12.),
                              value<2,day,haze)
        else:
            self.draw_car(painter,view,d,lateral,value,index,day,haze,fog)
    def city_reset(self):
        import importlib.util
        import sys
        from pathlib import Path
        name="coubicals_driving_city"
        if name not in sys.modules:
            spec=importlib.util.spec_from_file_location(name,Path(__file__).with_name("city.py"))
            module=importlib.util.module_from_spec(spec)
            sys.modules[name]=module
            try:
                spec.loader.exec_module(module)
            except Exception:
                sys.modules.pop(name,None)
                raise
        self.city_module=sys.modules[name]
        self.city=self.city_module.City()
        self.city_distance=0.
        self.city_speed=32.
        self.city_turn_steering=0.
    def city_advance(self,elapsed,energy):
        self.city.advance(elapsed,energy,self.overtake_active,self.side,self.traffic.reduced)
        self.city_distance=self.city.distance
        self.city_speed=self.city.ego.speed*3.6
        self.city_turn_steering=self.city.steering
