"""Camera projections, view modes, rendering, cockpit and mirrors."""
import math
from PyQt6.QtCore import QPointF,QRectF,Qt
from PyQt6.QtGui import QBrush,QColor,QImage,QLinearGradient,QPainter,QPainterPath,QPen
from coubicals_driving_highway import (
    AMBULANCE_LENGTH,
    CAMERA_HEIGHT,
    CAMERA_LANE,
    EXIT_LENGTH,
    FAR,
    LANE_WIDTH,
    MAX_KMH,
    MEDIAN,
    POLICE_ID,
    ROAD_EDGE,
    RoadProjection,
    SHOULDER,
    clamp,
    mix,
    polygon,
    road_center,
    road_tangent,
    roadside,
    smooth,
    solid_box,
    strip,
    vehicle_sprite,
)
from coubicals_driving_signs import rolling_translator
from coubicals_driving_universe import (
    EXIT_HALF_WIDTH,
    EXIT_JOIN_END,
    EXIT_MARK_OFFSET,
    FARM_HALF_LENGTH,
    INNER,
    SERVICE_FORECOURT_BEGIN,
    SERVICE_FORECOURT_END,
    VALLEY_HALF,
    VALLEY_WATER_HALF,
    rolling_elevation,
    rolling_grade,
    rolling_lake,
    rolling_lake_breakpoints,
    rolling_portals,
    rolling_sheep,
    rolling_tunnel,
    valley_at,
    valley_sites,
)
from coubicals_driving_weather import CLOUD_COVER,draw_cloud_light
class WirePainter:
    """Flat opaque faces plus cosmetic monochrome geometry edges.

    Wrap only scene rendering, not the HUD. The normal QPainter still
    owns clipping, transformation, text and painter state.
    """
    wireframe=True
    def __init__(self,painter,night):
        self.raw=painter
        self.wire_rgb=(255,255,255) if night else (0,0,0)
        self.fill_rgb=(192,192,192) if night else (255,255,255)
        self.wire=QColor(*self.wire_rgb)
        self.fill=QColor(*self.fill_rgb)
    def __getattr__(self,name):
        return getattr(self.raw,name)
    def edge(self):
        pen=QPen(self.wire,.72)
        pen.setCosmetic(True)
        return pen
    def setPen(self,value):
        if isinstance(value,QPen) and value.style()==Qt.PenStyle.NoPen or value==Qt.PenStyle.NoPen:
            self.raw.setPen(Qt.PenStyle.NoPen)
        else:
            self.raw.setPen(self.edge())
    def flat_brush(self,value):
        brush=QBrush(value)
        if brush.style()==Qt.BrushStyle.NoBrush:return None
        gradient=brush.gradient()
        if gradient is not None:
            if any(color.alpha()<255 for _,color in gradient.stops()):return None
        elif brush.color().alpha()<255:return None
        return QBrush(self.fill)
    def setBrush(self,value):
        brush=self.flat_brush(value)
        self.raw.setBrush(brush if brush is not None else Qt.BrushStyle.NoBrush)
    def fillRect(self,*args):
        brush=self.flat_brush(args[-1])
        if brush is None:return
        self.raw.fillRect(*args[:-1],brush)
        self.raw.save()
        try:
            self.raw.setPen(self.edge())
            self.raw.setBrush(Qt.BrushStyle.NoBrush)
            self.raw.drawRect(*args[:-1])
        finally:self.raw.restore()
    def closed(self,method,*args):
        pen=self.raw.pen()
        brush=self.raw.brush()
        if pen.style()==Qt.PenStyle.NoPen:
            if brush.style()==Qt.BrushStyle.NoBrush:return
            self.raw.setPen(self.edge())
            try:method(*args)
            finally:self.raw.setPen(pen)
        else:method(*args)
    def drawPolygon(self,*args):self.closed(self.raw.drawPolygon,*args)
    def drawPath(self,*args):self.closed(self.raw.drawPath,*args)
    def drawEllipse(self,*args):self.closed(self.raw.drawEllipse,*args)
    def drawRoundedRect(self,*args):self.closed(self.raw.drawRoundedRect,*args)
    def drawRect(self,*args):self.closed(self.raw.drawRect,*args)
REDUCED_VISIBILITY=200.
VISIBILITY_FADE_START=75.
class CityProjection(RoadProjection):
    def _depth_terms(self,depth):
        return self.scale(depth),0.,0.
class DriveProjection(RoadProjection):
    def __init__(self,width,height,distance,lane,rolling=False,desert=False,chase=False):
        super().__init__(width,height,distance,lane)
        self.lane=lane
        self.camera_back=6.0 if chase else 0.
        self.eye_height=3.1 if chase else CAMERA_HEIGHT
        self.rolling=rolling
        self.desert=desert
        camera_world=distance-self.camera_back
        self.center=road_center(camera_world)
        self.tangent=road_tangent(camera_world)
        self.grade=rolling_grade(camera_world) if rolling else 0
        self.elevation=rolling_elevation(camera_world) if rolling else 0
        self.horizon += self.focal * self.grade
        self.near=.65-self.camera_back if chase else max(.9,self.focal * CAMERA_HEIGHT / max(1,height - self.horizon) * .85)
    def scale(self,depth):
        return self.focal/max(.05,depth+self.camera_back)
    def point(self,lateral,depth,elevation=0.):
        terms=self._depth_cache.get(depth)
        if terms is None:terms=self._depth_terms(depth);self._depth_cache[depth]=terms
        scale,curve,bend=terms
        return QPointF(self.width/2+(curve+lateral-self.camera_lateral)*scale,self.horizon+(self.eye_height-elevation)*scale+bend)
    def _depth_terms(self,depth):
        scale=self.scale(depth)
        curve=0 if self.desert else road_center(self.distance + depth) - self.center - self.tangent * (depth+self.camera_back)
        bend=0
        if self.rolling:
            rise=rolling_elevation(self.distance + depth) - self.elevation - self.grade * (depth+self.camera_back)
            bend=-.12 * self.height * math.tanh(rise * scale / max(1,.12 * self.height))
        return scale,curve,bend
class LookCamera:
    def __init__(self,view,yaw,pitch):
        self.width=view.width;self.height=view.height
        self.focal=view.focal;self.cy=view.horizon
        self.cx=view.width/2.
        for _ in range(24):
            self.yaw=yaw;self.pitch=pitch
            self.co=math.cos(yaw);self.si=math.sin(yaw)
            self.cp=math.cos(pitch);self.sp=math.sin(pitch)
            rays=[self.inverse_ray((x-self.cx)/self.focal,(y-self.cy)/self.focal)
                  for x in (0.,self.width) for y in (0.,self.height)]
            if min(z for x,y,z in rays)>.18:
                xs=[self.focal*x/z for x,y,z in rays]
                ys=[self.focal*y/z for x,y,z in rays]
                delta=self.cy-self.height*.43
                sw=math.ceil(2*max(abs(v) for v in xs)+8.)
                sh=math.ceil(max((-min(ys)-delta+4.)/.43,(max(ys)+delta+4.)/.57))
                if sw<=self.width*2.7 and sh<=self.height*2.7:break
            yaw*=.85;pitch*=.85
        self.source_width=math.ceil(max(int(self.width),sw)/64.)*64
        self.source_height=math.ceil(max(int(self.height),sh)/64.)*64
        self.source_cx=self.source_width/2.
        self.source_cy=self.source_height*.43+self.cy-self.height*.43
    def forward_ray(self,x,y,z):
        a=self.co*x-self.si*z
        b=self.si*x+self.co*z
        return a,self.cp*y+self.sp*b,self.cp*b-self.sp*y
    def inverse_ray(self,x,y):
        b=self.sp*y+self.cp
        return self.co*x+self.si*b,self.cp*y-self.sp,-self.si*x+self.co*b
    def project(self,x,y):
        a,b,z=self.forward_ray((x-self.source_cx)/self.focal,(y-self.source_cy)/self.focal,1.)
        if z<=1e-8:return None
        return self.cx+self.focal*a/z,self.cy+self.focal*b/z
    def inverse(self,x,y):
        a,b,z=self.inverse_ray((x-self.cx)/self.focal,(y-self.cy)/self.focal)
        return self.source_cx+self.focal*a/z,self.source_cy+self.focal*b/z
    def matrix(self):
        def homogeneous(x,y):
            a,b,z=self.forward_ray((x-self.source_cx)/self.focal,(y-self.source_cy)/self.focal,1.)
            return self.focal*a+self.cx*z,self.focal*b+self.cy*z,z
        o=homogeneous(0.,0.);u=homogeneous(1.,0.);v=homogeneous(0.,1.)
        return (*[a-b for a,b in zip(u,o)],*[a-b for a,b in zip(v,o)],*o)
    def source_view(self,view):
        overscan=DriveProjection(self.source_width,self.source_height,view.distance,view.lane,view.rolling,view.desert,bool(view.camera_back))
        overscan.focal=self.focal;overscan.horizon=self.source_cy
        if not overscan.camera_back:
            overscan.near=max(.18,self.focal*overscan.eye_height/max(1.,overscan.height-overscan.horizon)*.85)
        overscan.forward_range=view.forward_range
        return overscan
class RearProjection(RoadProjection):
    """Rear-facing, horizontally reflected projection of the same route."""
    def __init__(self,width,height,distance,camera_lane,rolling):
        super().__init__(width,height,distance,camera_lane)
        self.rolling=rolling
        self.grade=rolling_grade(distance) if rolling else 0.
        self.elevation=rolling_elevation(distance) if rolling else 0.
        self.focal=height*1.50
        self.horizon=height*.42-self.focal*self.grade
        self.near=max(2.5,self.focal*CAMERA_HEIGHT/max(1.,height-self.horizon)*.85)
    def world(self,depth):
        return self.distance-depth
    def _depth_terms(self,depth):
        scale=self.scale(depth)
        curve=road_center(self.world(depth))-self.center+self.tangent*depth
        bend=0.
        if self.rolling:
            rise=rolling_elevation(self.world(depth))-self.elevation+self.grade*depth
            bend=-.24*self.height*math.tanh(rise*scale/max(1.,.24*self.height))
        return scale,curve,bend
def inspection_label_layout(metrics,label,width,height,x,y):
    margin,pad_x,pad_y=4.,10.,5.
    available=max(1.,width-2*margin-2*pad_x)
    rows=[]
    for paragraph in label.splitlines() or [""]:
        line=""
        for word in paragraph.split():
            proposal=(line+" "+word).strip()
            if metrics.horizontalAdvance(proposal)<=available:
                line=proposal
                continue
            if line:
                rows.append(line)
                line=""
            for char in word:
                if line and metrics.horizontalAdvance(line+char)>available:
                    rows.append(line)
                    line=""
                line+=char
        rows.append(line)
    line_height=max(1.,metrics.height())
    max_rows=max(1,int((height-2*margin-2*pad_y)/line_height))
    if len(rows)>max_rows:
        rows=rows[:max_rows]
        last=rows[-1]
        while last and metrics.horizontalAdvance(last+"…")>available:
            last=last[:-1]
        rows[-1]=last+"…"
    w=min(max(1.,width-2*margin),max(metrics.horizontalAdvance(row) for row in rows)+2*pad_x)
    h=min(max(1.,height-2*margin),len(rows)*line_height+2*pad_y)
    left=max(margin,min(width-w-margin,x-w/2))
    top=max(margin,min(height-h-margin,y-h-8.))
    return left,top,w,h,rows,line_height
def draw_inspection_label(painter,width,height,x,y,label,opacity):
    if width<=8 or height<=8:return
    left,top,w,h,rows,line_height=inspection_label_layout(
        painter.fontMetrics(),label,width,height,x,y)
    painter.save()
    try:
        painter.setOpacity(clamp(opacity))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(0,0,0,225))
        painter.drawRoundedRect(QRectF(left,top,w,h),5.,5.)
        painter.setPen(QColor(255,255,255))
        start=top+(h-len(rows)*line_height)/2
        for i,row in enumerate(rows):
            painter.drawText(QRectF(left,start+i*line_height,w,line_height),
                             Qt.AlignmentFlag.AlignCenter,row)
    finally:
        painter.restore()
class ViewMixin:
    """Camera projections, view modes, rendering, cockpit and mirrors."""
    def set_city_detail(self,value):
        if value not in self.city_module.DETAIL_LEVELS:
            raise ValueError("Invalid city detail")
        self.city_detail=value
    @property
    def view_mode(self):
        return "chase" if self.chase_view else "cockpit" if self.cockpit else "simple"
    def set_render_mode(self,value):
        if value in ("content","wireframe"):
            self.render_mode=value
    def set_view_mode(self,value):
        if value not in ("simple","cockpit","chase"):raise ValueError("Invalid driving view")
        self.chase_view=value=="chase"
        self.cockpit=value=="cockpit"
        self.audio_mode="inside" if self.cockpit else "outside"
    def set_speed_unit(self,value):
        if value not in ("km/h","mph"):raise ValueError("Invalid speed unit")
        self.speed_unit=value
    def hud_top(self,view):
        mirror=min(view.height*.13,min(view.width*.32,view.height*.60)*.27)
        return view.height*.055+mirror+9.
    def draw_speed_value(self,painter,view,speed):
        value=speed/1.609344 if self.speed_unit=="mph" else speed
        rect=QRectF((view.width-116)/2,self.hud_top(view),116,29)
        painter.setBrush(QColor(10,18,24,160));painter.setPen(Qt.PenStyle.NoPen)
        painter.drawRoundedRect(rect,5,5)
        painter.setPen(QColor(238,244,249))
        painter.drawText(rect,Qt.AlignmentFlag.AlignCenter,f"{value:.0f} {self.speed_unit}")
    def set_cockpit(self,enabled):
        self.cockpit=bool(enabled)
        self.chase_view=False
    def set_reduced_visibility(self,enabled):
        self.reduced_visibility=bool(enabled)
    @property
    def forward_range(self):
        return REDUCED_VISIBILITY if self.reduced_visibility else FAR
    def visibility_fade(self,depth):
        return smooth((depth-VISIBILITY_FADE_START)/(REDUCED_VISIBILITY-VISIBILITY_FADE_START)) if self.reduced_visibility else 0.
    def mirror_target(self):
        if self.drive_type=="ring" and self.lane_look is not None and not self.changing:
            if self.service_state=="wait_merge":return -self.side,self.lane_look
            if self.service_site is None and self.lane_look!=self.lane:
                return (-self.side if self.lane_look>self.lane else self.side),self.lane_look
        nearby=[c for c in self.emergency_contacts() if -90.<c[0]<24. and abs(c[1])>.5 and c[4] not in (2,3)]
        if nearby:
            _,_,side,_,lane=min(nearby,key=lambda c:abs(c[0]))
            return side,lane
        return 0,None
    def side_mirror_direction(self):
        return self.mirror_target()[0]
    def mirror_sides(self):
        mode=self.mirror_mode
        if mode=='off':return ()
        if mode=='both':return (-1,1)
        if mode=='left':return (-1,)
        if mode=='right':return (1,)
        direction=self.side_mirror_direction()
        return (direction,) if direction else ()
    def projection(self,width,height):
        view=DriveProjection(width,height,self.distance,self.camera_lane,
                             self.mode == "rolling",self.mode == "desert",self.chase_view)
        view.forward_range=self.forward_range
        view.horizon+=self.tire_shake*min(5.,height*.012)
        return view
    def draw_forward_world(self,painter,view,day,warmth,x,y,haze):
        painter.save()
        try:
            painter.setClipRect(QRectF(0,0,view.width,view.height))
            painter.setOpacity(1.)
            painter.setCompositionMode(QPainter.CompositionMode.CompositionMode_SourceOver)
            painter.fillRect(QRectF(0,0,view.width,view.height),QColor(*haze))
            self.draw_sky(painter,view,day,warmth,x,y,haze)
            self.draw_landscape(painter,view,day,haze)
            self.draw_road(painter,view,day,haze)
            if self.mode!="rolling":
                self.draw_objects(painter,view,day,haze)
                if self.chase_view:self.draw_chase_car(painter,view,day,haze)
        finally:painter.restore()
    def draw_rotated_world(self,painter,view,day,warmth,x,y,haze,wire):
        from PyQt6.QtGui import QTransform
        camera=LookCamera(view,self.drive_look_yaw,self.drive_look_pitch)
        source=camera.source_view(view)
        image=getattr(self,"_look_image",None)
        resolution=min(1.,math.sqrt(3500000./(source.width*source.height)))
        iw,ih=max(1,round(source.width*resolution)),max(1,round(source.height*resolution))
        if image is None or image.width()!=iw or image.height()!=ih:
            image=QImage(iw,ih,QImage.Format.Format_RGB32)
            self._look_image=image
        if image.isNull():
            self.draw_forward_world(WirePainter(painter,self.scenario=="night") if wire else painter,view,day,warmth,x,y,haze)
            return
        image.fill(QColor(*haze))
        scene=QPainter(image)
        try:
            scene.scale(iw/source.width,ih/source.height)
            self.draw_forward_world(WirePainter(scene,self.scenario=="night") if wire else scene,source,day,warmth,x,y,haze)
        finally:scene.end()
        painter.save()
        try:
            painter.setClipRect(QRectF(0,0,view.width,view.height),Qt.ClipOperation.IntersectClip)
            painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform,True)
            painter.setTransform(QTransform(*camera.matrix()),True)
            clip=QPainterPath()
            corners=[camera.inverse(i,j) for i,j in ((0,0),(view.width,0),(view.width,view.height),(0,view.height))]
            clip.moveTo(*corners[0])
            for point in corners[1:]:clip.lineTo(*point)
            clip.closeSubpath()
            painter.setClipPath(clip,Qt.ClipOperation.IntersectClip)
            painter.drawImage(QRectF(0,0,source.width,source.height),image)
        finally:painter.restore()
        hits=[]
        for rect,label in self.vehicle_hits:
            points=[camera.project(a,b) for a,b in ((rect.left(),rect.top()),(rect.right(),rect.top()),(rect.right(),rect.bottom()),(rect.left(),rect.bottom()))]
            if any(point is None for point in points):continue
            xs,ys=zip(*points)
            hits.append((QRectF(min(xs),min(ys),max(xs)-min(xs),max(ys)-min(ys)),label))
        self.vehicle_hits=hits
        labels=[]
        for x,y,gap in self.vehicle_labels:
            point=camera.project(x,y)
            if point is not None:labels.append((*point,gap))
        self.vehicle_labels=labels
    def draw(self,painter,width,height):
        if width <= 0 or height <= 0:
            return
        self.weather_aspect=width/max(1.,height)
        if self.drive_type=="city":
            return self.draw_city(painter,width,height)
        self.vehicle_hits=[]
        self.vehicle_labels=[]
        view=self.projection(width,height)
        day,warmth,x,y=self.light()
        native=painter
        wire=self.render_mode=="wireframe"
        if wire:painter=WirePainter(native,self.scenario=="night")
        haze=mix((12,19,34),(173,194,198),day)
        haze=mix(haze,(224,120,84),warmth * .7)
        if self.desert_season:
            haze=mix(haze,mix((42,37,48),(215,194,163),day),.30)
        if self.winter:
            haze=mix(haze,self.winter_tint(day),.72*CLOUD_COVER[self.cloud_cover]/3.)
            haze=mix(haze,self.winter_fog_color(day),self.fog_strength*.85)
        elif self.fog_strength>0:
            haze=mix(haze,mix((42,53,66),(189,200,204),day),self.fog_strength*.85)
        if self.reduced_visibility and self.mode=="rolling" and rolling_tunnel(self.distance):
            haze=(51,53,56)
        painter.save()
        try:
            painter.setClipRect(QRectF(0,0,width,height))
            if abs(getattr(self,"drive_look_yaw",0.))+abs(getattr(self,"drive_look_pitch",0.))>1e-5:
                self.draw_rotated_world(native,view,day,warmth,x,y,haze,wire)
            else:
                self.draw_forward_world(painter,view,day,warmth,x,y,haze)
                self._look_image=None
            outdoors=not (self.mode=="rolling" and rolling_tunnel(self.distance))
            if self.fog_strength>0 and outdoors and not wire:
                self.draw_fog_layer(painter,view,day,haze)
            if self.snow_enabled and outdoors and not wire:
                self.draw_snow(painter,view,day)
            if self.rain and outdoors and not wire:
                self.draw_rain(painter,view,day)
            if self.wind_enabled and outdoors and not wire and (self.season=="autumn" or not (self.rain or self.snow_enabled)):
                self.draw_wind(painter,view,day)
            if outdoors:draw_cloud_light(painter,width,height,day,self.cloud_cover,self.season)
            if self.wipers and outdoors:
                self.draw_wipers(painter,view,day)
            if self.cockpit:
                self.draw_cockpit(painter,view,day)
            else:
                self.draw_driver_mirrors(native,view,day)
            self.draw_vehicle_labels(native,view)
            self.draw_speed(native,view)
            self.draw_battery_warning(native,view)
            distance_visible=self.draw_following_distance(native,view)
            self.draw_road_notices(native,view)
            if getattr(self,"camera_notice_until",0.)>self.drive_clock:
                rect=QRectF((view.width-200)/2,view.height-max(36.,min(110.,view.height*.21,view.width*.20))-42.,200,27)
                native.setPen(Qt.PenStyle.NoPen);native.setBrush(QColor(160,28,30))
                native.drawRoundedRect(rect,5,5);native.setPen(QColor(255,255,255))
                native.drawText(rect,Qt.AlignmentFlag.AlignCenter,rolling_translator()("Speed camera: €100 fine"))
            self.draw_overtake(native,view)
            self.draw_pending_direction(native,view,distance_visible)
            self.draw_accident(native,view)
            self.draw_ring_inspection(native,view)
            self.draw_minimap(native,view)
        finally:
            painter.restore()
    def draw_vehicle_labels(self,painter,view):
        painter.save()
        try:
            font=painter.font();font.setBold(True);font.setPixelSize(13);painter.setFont(font)
            metrics=painter.fontMetrics()
            boxes=[]
            for x,y,gap in sorted(self.vehicle_labels,key=lambda item:item[2]):
                if not 0<=x<=view.width or not 0<=y<=view.height:continue
                label=f"{math.ceil(gap)} m"
                w=metrics.horizontalAdvance(label)+12
                h=metrics.height()+6
                side=-1 if x<view.width/2 else 1
                end=max(3.,min(view.width-w-3.,x+side*25.-w/2))
                top=max(3.,y-48.-h)
                rect=QRectF(end,top,w,h)
                while any(rect.adjusted(-4,-4,4,4).intersects(old) for old in boxes) and top>h+5:
                    top-=h+7
                    rect.moveTop(top)
                if any(rect.intersects(old) for old in boxes):continue
                boxes.append(rect)
                color=QColor("#f87171" if gap<=20. else "#facc15")
                elbow=QPointF(x,max(top+h+9.,y-24.))
                tip=QPointF(rect.center().x(),rect.bottom())
                painter.setPen(QPen(QColor(13,20,25),3.))
                painter.drawLine(QPointF(x,y),elbow);painter.drawLine(elbow,tip)
                painter.setPen(QPen(QColor(225,229,226),1.))
                painter.drawLine(QPointF(x,y),elbow);painter.drawLine(elbow,tip)
                painter.setPen(Qt.PenStyle.NoPen);painter.setBrush(QColor(8,13,18,235))
                painter.drawRoundedRect(rect,3.,3.)
                painter.setPen(color);painter.drawText(rect,Qt.AlignmentFlag.AlignCenter,label)
        finally:painter.restore()
    def draw_chase_car(self,painter,view,day,haze):
        pos=view.point(self.camera_lane,0.)
        vehicle_sprite(painter,pos.x(),pos.y(),view.scale(0.),"car",0,day,haze,0.,ego=True,ego_color=getattr(self,"car_color",(224,68,155)),light_mode=self.beam_mode(),
                       rear=True,braking=self.braking>0.,indicator=self.pending_direction() or None)
    def rear_items(self,rear,far,exits=(),farms=()):
        items=[]
        exiting={car["index"]:car for car in self.traffic.exit_cars}
        merges={car["index"]:car for car in getattr(self.traffic,"work_merges",())}
        for lane in range(4):
            x=(self.side if lane<2 else -self.side)*(CAMERA_LANE if lane%2==0 else INNER)
            for pos,_,length,index in self.traffic.vehicles(lane,self.distance,self.drive_clock,far+5.):
                depth=self.distance-pos
                if rear.near<depth<far and index!=POLICE_ID and index not in merges and not (lane==0 and index in exiting):
                    items.append((depth,"truck" if length>15 else "bus" if length>10 else "ambulance" if length==AMBULANCE_LENGTH else "car",x,lane,index))
        for car in merges.values():
            depth=self.distance-car["x"]
            if rear.near<depth<far:
                items.append((depth,"truck" if car["length"]>15 else "bus" if car["length"]>10 else "ambulance" if car["length"]==AMBULANCE_LENGTH else "car",self.traffic.merge_lateral(car,self.side),1,car["index"]))
        for car in exiting.values():
            depth=self.distance-car["x"]
            if rear.near<depth<far:
                items.append((depth,"car",self.exit_lateral(car["x"],car["site"]),0,car["index"]))
        police=self.traffic.police_record()
        if police and rear.near<self.distance-police[0]<far:
            items.append((self.distance-police[0],"car",self.police_lateral(),0,POLICE_ID))
        if rear.rolling:
            items.extend(self.service_items(rear,exits,far,reverse=True))
            items.extend(self.works_items(rear,far,reverse=True))
            items.extend(self.ship_items(rear.distance,far,reverse=True))
            first=math.ceil(rear.world(far)/29)
            last=math.floor(rear.world(rear.near)/29)
            for i in range(first,last+1):
                world=i*29
                if rolling_tunnel(world,12) or valley_at(world,14) is not None:
                    continue
                xl,xr,hl,hr,tl,tr=roadside(i)
                for side,offset,height,variant in ((-1,xl,hl,tl),(1,xr,hr,tr)):
                    if side==-self.side and rolling_lake(world)>2:
                        continue
                    if side==self.side and rolling_sheep(world):
                        continue
                    if self.in_farm(farms,world,side):
                        continue
                    if side==self.side and any(site-25<world<site+EXIT_LENGTH+25
                                               for site in exits):
                        continue
                    items.append((rear.distance-world,"tree",side*(12+offset*.44),height,variant))
            for site,side,variant in farms:
                depth=rear.distance-site
                if depth+9>rear.near and depth-50<far:
                    items.append((max(rear.near,depth-50),"farm",side,site,variant))
            for site in self.village_worlds(rear.distance,far+70):
                depth=rear.distance-site
                if depth+4>rear.near and depth-64<far:
                    items.append((max(rear.near,depth-64),"village",0.,site,0))
            for world in self.bridge_worlds(rear.world(far/2),far/2+8):
                depth=self.distance-world-8.
                if depth+8>rear.near and depth<far:
                    items.append((max(rear.near,depth),"bridge",0.,world,0))
        return sorted(items,key=lambda item:-item[0])
    def draw_rear_item(self,painter,rear,item,day,haze):
        depth,kind,x,value,index=item
        scale=rear.scale(depth)
        p=rear.point(x,depth)
        fog=self.depth_fog(depth)
        def shade(color):
            return mix(color,haze,fog)
        if kind.startswith("charge_"):
            self.draw_service_item(painter,rear,item,day,haze,reverse=True)
            return
        if kind.startswith("work_"):
            self.draw_work_fixture(painter,rear,item,day,haze)
            return
        if kind=="ship":
            self.draw_ship(painter,rear,depth,x,day,haze,index)
            return
        if kind=="tree":
            if self.season=="autumn":
                self.draw_autumn_tree(painter,rear,depth,x,value,index,day,haze,fog)
                return
            if self.desert_season:
                self.draw_desert_tree(painter,rear,depth,x,value,index,day,haze,fog)
                return
            ht=value*scale
            if ht<1. or p.x()<-ht or p.x()>rear.width+ht:
                return
            trunk=shade(mix((36,34,32),(95,75,52),day))
            leaves=shade(self.winter_color((226,237,248),day,.30) if self.winter
                         else mix((17,34,29),(61,102,50),day))
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(*trunk))
            painter.drawRect(QRectF(p.x()-.045*ht,p.y()-.60*ht,.09*ht,.60*ht))
            if index==0:
                polygon(painter,(QPointF(p.x(),p.y()-ht),
                                 QPointF(p.x()-.29*ht,p.y()-.20*ht),
                                 QPointF(p.x()+.29*ht,p.y()-.20*ht)),leaves)
            else:
                painter.setBrush(QColor(*leaves))
                painter.drawEllipse(QPointF(p.x(),p.y()-.64*ht),.32*ht,.39*ht)
            return
        if kind=="village":
            self.draw_village(painter,rear,rear.distance-value,value,day,haze,reverse=True)
            return
        if kind=="farm":
            self.draw_farm_buildings(painter,rear,rear.distance-value,x,index,day,haze,reverse=True)
            return
        if kind=="bridge":
            deck=shade(mix((58,64,70),(171,170,161),day))
            start=rear.distance-value-8.
            lo,hi=max(rear.near,start),start+8.
            if hi>lo:
                for side in (-1,1):
                    lateral=side*34
                    solid_box(painter,rear,lateral-1,lateral+1,lo,hi,0,8.5,deck)
                solid_box(painter,rear,-65,65,lo,hi,7.2,8.5,deck)
            return
        if kind in ("truck","bus","ambulance"):
            self.city_vehicle(painter,rear,depth,x,dict(kind=kind,id=index,length=19. if kind=="truck" else 6. if kind=="ambulance" else 12.),value>=2,day,haze)
            return
        police=index==POLICE_ID
        patrol=self.traffic.police
        vehicle_sprite(painter,p.x(),p.y(),scale,"police" if police else "car",index,day,haze,fog,
                       rear=value>=2,flashing=bool(police and patrol and patrol.get("lights",True)),clock=self.drive_clock)
    def draw_rear_scene(self,painter,rear,day):
        far=min(220.,self.forward_range)
        sky=mix((9,17,31),(153,180,205),day)
        ground=mix((22,29,30),(82,116,75),day)
        if self.desert_season:
            ground=mix((48,40,36),(205,155,100),day)
        if self.winter:
            sky=self.winter_color(sky,day,.52)
            ground=self.winter_color(mix((94,110,139),(241,246,251),day),day,.25)
        haze=mix(sky,self.winter_fog_color(day) if self.winter
                 else mix((42,53,66),(189,200,204),day),self.fog_strength*.80)
        painter.fillRect(QRectF(0,0,rear.width,rear.height),QColor(*haze))
        painter.fillRect(QRectF(0,rear.horizon,rear.width,rear.height-rear.horizon),QColor(*mix(ground,haze,self.depth_fog(far))))
        depths=[rear.near]
        while depths[-1]<far:
            depths.append(min(far,depths[-1]*1.30+.55))
        exits=list(self.exit_worlds(rear.world(far),far)) if rear.rolling else []
        farms=list(self.farm_worlds(rear.world(far/2),far/2+FARM_HALF_LENGTH)) if rear.rolling else []
        valleys=list(valley_sites(rear.world(far/2),far/2+VALLEY_HALF)) if rear.rolling else []
        portals=set()
        if rear.rolling:
            depths.extend(rear.distance-w for w in rolling_lake_breakpoints(
                rear.world(far),rear.world(rear.near)))
            for site in valleys:
                depths.extend(rear.distance-w for w in (site-VALLEY_HALF,site-VALLEY_WATER_HALF,
                    site+VALLEY_WATER_HALF,site+VALLEY_HALF,*(site+i for i in range(-200,201,20)),
                    *(site+i for i in (-152.,-148.,-77.,-73.,-2.,2.,73.,77.,148.,152.,-131.,-129.,129.,131.)))
                    if rear.near<rear.distance-w<far)
            for site,_,_ in farms:
                depths.extend(rear.distance-w for w in (site-FARM_HALF_LENGTH,site+FARM_HALF_LENGTH)
                              if rear.near<rear.distance-w<far)
            for site in exits:
                depths.extend(rear.distance-site-offset for offset in
                              (*range(0,int(EXIT_LENGTH)+1,30),EXIT_JOIN_END,EXIT_LENGTH,SERVICE_FORECOURT_BEGIN,SERVICE_FORECOURT_END)
                              if rear.near<rear.distance-site-offset<far)
            portals={far-p for p in rolling_portals(rear.world(far),0.,far)
                     if rear.near<far-p<far}
            depths.extend(portals)
        depths=sorted(set(depths))
        extent=max(220.,rear.width/max(1.,rear.focal)*far+60.)
        items=self.rear_items(rear,far,exits,farms)
        cursor=0
        for lo,hi in reversed(list(zip(depths,depths[1:]))):
            depth=(lo+hi)/2
            world=rear.world(depth)
            tunnel=rear.rolling and rolling_tunnel(world)
            fog=self.depth_fog(depth)
            asphalt,shoulder,median,line=self.road_colors(rear,depth,day,haze)
            if tunnel:
                asphalt,shoulder,median,line=tuple(mix(color,haze,fog) for color in
                        ((46,46,49),(64,64,62),(68,67,65),(189,183,165)))
            valley=next((site for site in valleys if abs(world-site)<VALLEY_HALF),None)
            if valley is not None:
                self.draw_valley_slice(painter,rear,lo,hi,valley,extent,day,haze,reverse=True)
            else:
                strip(painter,rear,lo,hi,-extent,extent,mix(ground,haze,fog))
            if rear.rolling and not tunnel and valley is None:
                self.draw_seaside(painter,rear,lo,hi,day,haze,extent,True)
                wa,wb=rolling_lake(rear.world(lo)),rolling_lake(rear.world(hi))
                if max(wa,wb)>0:
                    water=mix(mix((10,26,40),(42,122,166),day),haze,fog)
                    polygon(painter,(rear.point(-self.side*29.,lo),rear.point(-self.side*(29.+wa),lo),
                                     rear.point(-self.side*(29.+wb),hi),rear.point(-self.side*29.,hi)),water)
            if rear.rolling and not tunnel and valley is None:
                self.draw_farm_fields(painter,rear,lo,hi,farms,day,haze,reverse=True)
            strip(painter,rear,lo,hi,-SHOULDER,SHOULDER,shoulder)
            strip(painter,rear,lo,hi,-ROAD_EDGE,ROAD_EDGE,asphalt)
            open_exit=False
            for site in exits:
                if site<=world<=site+EXIT_LENGTH:
                    joining=self.exit_joining(world,site)
                    open_exit=open_exit or joining
                    a=abs(self.exit_lateral(rear.world(lo),site))
                    b=abs(self.exit_lateral(rear.world(hi),site))
                    al,ar=max(ROAD_EDGE,a-EXIT_HALF_WIDTH),max(ROAD_EDGE,a+EXIT_HALF_WIDTH)
                    bl,br=max(ROAD_EDGE,b-EXIT_HALF_WIDTH),max(ROAD_EDGE,b+EXIT_HALF_WIDTH)
                    polygon(painter,(rear.point(self.side*al,lo),rear.point(self.side*ar,lo),
                                     rear.point(self.side*br,hi),rear.point(self.side*bl,hi)),asphalt)
                    painter.setPen(QPen(QColor(*line),.65))
                    for edge in ((EXIT_MARK_OFFSET,) if joining else (-EXIT_MARK_OFFSET,EXIT_MARK_OFFSET)):
                        painter.drawLine(rear.point(self.side*max(ROAD_EDGE,a+edge),lo),
                                         rear.point(self.side*max(ROAD_EDGE,b+edge),hi))
                    if self.is_service_exit(site):
                        self.draw_service_ground(painter,rear,lo,hi,site,asphalt,line,reverse=True)
            strip(painter,rear,lo,hi,-MEDIAN,MEDIAN,median)
            painter.setPen(QPen(QColor(*line),.65))
            for x in (-ROAD_EDGE,-MEDIAN,MEDIAN,ROAD_EDGE):
                if open_exit and x==self.side*ROAD_EDGE:
                    continue
                painter.drawLine(rear.point(x,lo),rear.point(x,hi))
            for n in range(math.floor(rear.world(hi)/12),math.floor(rear.world(lo)/12)+1):
                a=max(lo,rear.distance-(n*12+5))
                b=min(hi,rear.distance-n*12)
                if b>a:
                    for x in (-MEDIAN-LANE_WIDTH,MEDIAN+LANE_WIDTH):
                        painter.drawLine(rear.point(x,a),rear.point(x,b))
            while cursor<len(items) and items[cursor][0]>=lo:
                self.draw_rear_item(painter,rear,items[cursor],day,haze)
                cursor+=1
            if self.middle_separator:
                painter.save()
                try:
                    painter.setRenderHint(QPainter.RenderHint.Antialiasing,False)
                    self.median_barrier(painter,rear,lo,hi,day,haze)
                finally:
                    painter.restore()
            if valley is not None:
                self.draw_valley_rails(painter,rear,lo,hi,day,haze)
            if tunnel:
                self.rolling_tunnel_slice(painter,rear,lo,hi,day,haze,extent)
            if lo in portals:
                self.rolling_portal(painter,rear,lo,day,haze,extent)
        if self.middle_separator:
            self.draw_barrier_foreground(painter,rear,day,haze)
    def city_projection(self,width,height,reverse=False):
        view=CityProjection(width,height,self.city_distance,self.side*1.8)
        if reverse:
            view.focal=height*1.25
            view.near=max(.9,view.focal*CAMERA_HEIGHT/max(1.,height-view.horizon)*.85)
        return view
    def city_world(self,painter,view,day,reverse=False):
        self.city.ego.light_mode=self.beam_mode()
        self.city_module.paint_city(self.city,painter,view.width,view.height,day,reverse,self.beam_mode(),self.city_detail,self.season,self.chase_view and not reverse,self.birds_enabled,self.cloud_cover,self.balloons if self.balloons_enabled else ())
        draw_cloud_light(painter,view.width,view.height,day,self.cloud_cover,self.season)
    def draw_city(self,painter,width,height):
        view=self.city_projection(width,height)
        if self.cockpit and abs(self.drive_look_yaw)+abs(self.drive_look_pitch)>1.e-5:
            view.focal=height*1.15
            view.horizon=height*.42+getattr(self.city,"tire_shake",0.)*min(5.,height*.012)
            head=LookCamera(view,self.drive_look_yaw,self.drive_look_pitch)
            self.city.look_yaw=head.yaw
            self.city.look_pitch=head.pitch
        day=self.light()[0]
        native=painter
        wire=self.render_mode=="wireframe"
        if wire:painter=WirePainter(native,self.scenario=="night")
        self.city_world(painter,view,day)
        if self.fog_strength>0 and not wire:self.draw_fog_layer(painter,view,day,mix((42,53,66),(189,200,204),day))
        if self.rain and not wire:self.draw_rain(painter,view,day)
        if self.snow_enabled and not wire:self.draw_snow(painter,view,day)
        if self.wind_enabled and not wire and not (self.rain or self.snow_enabled):self.draw_wind(painter,view,day)
        if self.wipers:self.draw_wipers(painter,view,day)
        if self.cockpit:self.draw_cockpit(painter,view,day)
        else:self.draw_driver_mirrors(native,view,day)
        self.draw_battery_warning(native,view)
        distance_visible=self.draw_following_distance(native,view)
        self.draw_road_notices(native,view)
        self.draw_overtake(native,view)
        self.city.draw_inspection(native,width,height,self.overtake_active)
        self.draw_ring_inspection(native,view)
        self.draw_pending_direction(native,view,distance_visible)
        self.draw_minimap(native,view)
    def mirror_panorama(self,view,day):
        w,h=view.width,view.height
        mw=min(w*.21,h*.43)
        mh=min(h*.105,mw*.27)
        iw=max(20,min(300 if self.side_mirror_direction() else 180,round((mw-6)*(1.65 if self.side_mirror_direction() else 1.))))
        ih=max(12,round(iw*max(1.,mh-6)/max(1.,mw-6)))
        key=(iw,ih,self.drive_type,self.side,self.render_mode,self.season,self.scenario,self.mirror_mode)
        cached=getattr(self,"_mirror_cache",None)
        if self.drive_type=="ring" and cached and cached[0]==key and 0<=self.drive_clock-cached[1]<.075:
            return cached[2]
        image=QImage(iw*3,ih,QImage.Format.Format_RGB32)
        image.fill(QColor(13,16,20))
        raw=QPainter(image)
        try:
            raw.setRenderHint(QPainter.RenderHint.Antialiasing,True)
            painter=WirePainter(raw,self.scenario=="night") if self.render_mode=="wireframe" else raw
            if self.drive_type=="city":
                self.city_world(painter,self.city_projection(iw*3,ih,True),day,True)
            else:
                rear=RearProjection(iw*3,ih,self.distance,self.camera_lane,self.mode=="rolling")
                self.draw_rear_scene(painter,rear,day)
                draw_cloud_light(painter,iw*3,ih,day,self.cloud_cover,self.season)
        finally:
            raw.end()
        if self.drive_type=="ring":self._mirror_cache=(key,self.drive_clock,image)
        return image
    def draw_side_mirrors(self,painter,view,image):
        direction,target_lane=self.mirror_target()
        sides=self.mirror_sides()
        if not sides:return
        w,h=view.width,view.height
        mw=min(w*.15,h*.19)
        mh=min(h*.34,mw*1.95)
        for side in sides:
            lane_for_side=target_lane if side==direction and target_lane is not None else (1 if side==-self.side else 0)
            x=4. if side<0 else w-mw-4.
            y=(h-mh)/2
            rim=QRectF(x,y,mw,mh)
            radius=max(2.,mw*.13)
            painter.save()
            try:
                painter.setPen(Qt.PenStyle.NoPen)
                painter.setBrush(QColor(20,24,30))
                armx=x if side<0 else x+mw*.80
                painter.drawRoundedRect(QRectF(armx,y+mh*.45,mw*.20,mh*.18),3.,3.)
                painter.setPen(QPen(QColor(82,88,96),1.2))
                painter.drawRoundedRect(rim,radius,radius)
                inner=rim.adjusted(3.,3.,-3.,-3.)
                if inner.isEmpty():continue
                clip=QPainterPath()
                clip.addRoundedRect(inner,max(1.,radius-2),max(1.,radius-2))
                painter.setClipPath(clip,Qt.ClipOperation.IntersectClip)
                source_width=min(image.width()*.40,image.height()*inner.width()/inner.height())
                center=image.width()*(.30 if side<0 else .70)
                if self.drive_type=="ring":
                    lane=lane_for_side
                    _,rear=self.traffic.neighbours(lane,self.distance,self.drive_clock)
                    if rear and 4.<self.distance-rear[0]<90.:
                        projection=RearProjection(image.width(),image.height(),self.distance,self.camera_lane,self.mode=="rolling")
                        lateral=self.side*(CAMERA_LANE-lane*LANE_WIDTH)
                        px=projection.point(lateral,self.distance-rear[0]).x()
                        center=clamp(px,source_width/2,image.width()-source_width/2)
                center=clamp(center,source_width/2,image.width()-source_width/2)
                source=QRectF(center-source_width/2,0,source_width,image.height())
                painter.drawImage(inner,image,source)
                if self.drive_type=="ring":
                    lane=lane_for_side
                    _,rear=self.traffic.neighbours(lane,self.distance,self.drive_clock)
                    if rear and 0.<self.distance-rear[0]<90. and rear[1]>self.speed/3.6+.4:
                        painter.setPen(Qt.PenStyle.NoPen)
                        painter.setBrush(QColor(255,181,48))
                        size=max(2.,min(5.,mh*.025))
                        painter.drawEllipse(QPointF(inner.left()+size+2 if side<0 else inner.right()-size-2,
                                                   inner.top()+size+2),size,size)
            finally:
                painter.restore()
    def draw_driver_mirrors(self,painter,view,day):
        panorama=self.mirror_panorama(view,day) if self.mirror_sides() else None
        self.draw_rear_view(painter,view,day,panorama)
        if panorama is not None:self.draw_side_mirrors(painter,view,panorama)
    def draw_rear_view(self,painter,view,day,panorama=None):
        w,h=view.width,view.height
        mw=min(w*.21,h*.43)
        mh=min(h*.105,mw*.27)
        mx=(w-mw)/2
        my=h*.055
        rim=QRectF(mx,my,mw,mh)
        iw,ih=max(1.,mw-6),max(1.,mh-6)
        inner=QRectF(mx+3,my+3,iw,ih)
        radius=max(3.,mh*.19)
        painter.save()
        try:
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(13,16,20))
            if self.cockpit:painter.drawRoundedRect(QRectF(w*.486,0,w*.028,my+mh*.3),4,4)
            painter.setPen(QPen(QColor(75,82,90),1.2))
            painter.drawRoundedRect(rim,radius,radius)
            clip=QPainterPath()
            clip.addRoundedRect(inner,max(1.,radius-2),max(1.,radius-2))
            painter.setClipPath(clip,Qt.ClipOperation.IntersectClip)
            painter.save()
            try:
                painter.translate(mx+3,my+3)
                if panorama is not None:
                    painter.drawImage(QRectF(0,0,iw,ih),panorama,
                        QRectF(panorama.width()/3,0,panorama.width()/3,panorama.height()))
                else:
                    reflection=WirePainter(painter,self.scenario=="night") if self.render_mode=="wireframe" else painter
                    if self.drive_type=="city":
                        self.city_world(reflection,self.city_projection(iw,ih,True),day,True)
                    else:
                        rear=RearProjection(iw,ih,self.distance,self.camera_lane,self.mode=="rolling")
                        self.draw_rear_scene(reflection,rear,day)
                        draw_cloud_light(reflection,iw,ih,day,self.cloud_cover,self.season)
            finally:
                painter.restore()
            painter.setPen(QPen(QColor(208,220,229,75),.7))
            painter.drawLine(QPointF(mx+radius,my+3),QPointF(mx+mw-radius,my+3))
        finally:
            painter.restore()
    def draw_cockpit(self,painter,view,day):
        w,h=view.width,view.height
        painter.save()
        try:
            yaw=getattr(self,"drive_look_yaw",0.)
            pitch=getattr(self,"drive_look_pitch",0.)
            looking=abs(yaw)+abs(pitch)>1e-5
            if looking:
                from PyQt6.QtGui import QTransform
                camera=LookCamera(view,yaw,pitch)
                painter.setTransform(QTransform(*camera.matrix()),True)
                painter.translate(camera.source_cx-camera.cx,camera.source_cy-camera.cy)
            painter.setRenderHint(QPainter.RenderHint.Antialiasing,True)
            dark=mix((8,11,16),(28,33,39),day)
            trim=mix((19,23,29),(71,78,84),day)
            edge=mix((12,15,20),(42,49,55),day)
            def face(points,color):
                polygon(painter,tuple(QPointF(x*w,y*h) for x,y in points),color)
            if looking:
                face(((-1.,-.8),(2.,-.8),(2.,.035),(-1.,.035)),dark)
                face(((-1.,.72),(0.,.76),(.07,.91),(.07,2.),(-1.,2.)),edge)
                face(((2.,.72),(1.,.76),(.93,.91),(.93,2.),(2.,2.)),edge)
                face(((-1.,.73),(0.,.76),(.07,.91),(-1.,.85)),trim)
                face(((2.,.73),(1.,.76),(.93,.91),(2.,.85)),trim)
                face(((-.48,.04),(-.43,.04),(-.39,.76),(-.45,.76)),dark)
                face(((1.48,.04),(1.43,.04),(1.39,.76),(1.45,.76)),dark)
                face(((-1.,1.),(2.,1.),(2.,2.),(-1.,2.)),dark)
            face(((0,0),(1,0),(1,.05),(.83,.035),(.17,.035),(0,.05)),dark)
            face(((0,.025),(.035,.035),(.125,.82),(.07,.91),(0,.76)),dark)
            face(((1,.025),(.965,.035),(.875,.82),(.93,.91),(1,.76)),dark)
            face(((.035,.035),(.048,.05),(.134,.81),(.125,.82)),trim)
            face(((.965,.035),(.952,.05),(.866,.81),(.875,.82)),trim)
            dash=QPainterPath(QPointF(0,h*.84))
            dash.cubicTo(QPointF(w*.2,h*.85),QPointF(w*.33,h*.80),QPointF(w*.5,h*.82))
            dash.cubicTo(QPointF(w*.67,h*.80),QPointF(w*.8,h*.85),QPointF(w,h*.84))
            dash.lineTo(w,h);dash.lineTo(0,h);dash.closeSubpath()
            gradient=QLinearGradient(0,h*.81,0,h)
            gradient.setColorAt(0,QColor(*trim));gradient.setColorAt(.16,QColor(*edge));gradient.setColorAt(1,QColor(*dark))
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QBrush(gradient));painter.drawPath(dash)
            passenger=w*(.72 if self.side>0 else .28)
            panel=QRectF(passenger-w*.12,h*.855,w*.24,h*.055)
            painter.setPen(QPen(QColor(*trim),1.0))
            painter.setBrush(QColor(*dark))
            painter.drawRoundedRect(panel,5,5)
            for i in range(1,5):
                y=h*(.855+.011*i)
                painter.setPen(QPen(QColor(*edge),1.0))
                painter.drawLine(QPointF(passenger-w*.11,y),QPointF(passenger+w*.11,y))
            painter.setPen(QPen(QColor(*trim),max(1.,h*.003)))
            painter.drawLine(QPointF(w*.14,h*.928),QPointF(w*.86,h*.928))
            panorama=self.mirror_panorama(view,day) if self.drive_type=="ring" or getattr(self,"shared_cockpit",False) else None
            self.draw_rear_view(painter,view,day,panorama)
            if panorama is not None:
                self.draw_side_mirrors(painter,view,panorama)
            r=min(h*.29,w*.30)
            cx=w*(.39 if self.side>0 else .61)
            cy=h*.95
            painter.setBrush(QColor(*dark))
            painter.setPen(QPen(QColor(*trim),max(1.,r*.025)))
            painter.drawRoundedRect(QRectF(cx-r*.80,cy-r*.91,r*1.60,r*1.03),r*.25,r*.25)
            for x in (-.38,.38):
                center=QPointF(cx+x*r,cy-r*.48)
                painter.setPen(QPen(QColor(*trim),max(1.,r*.025)))
                painter.setBrush(QColor(13,17,22))
                painter.drawEllipse(center,r*.31,r*.31)
                for j in range(7):
                    a=math.radians(140+j*40)
                    painter.setPen(QPen(QColor(170,182,193),max(.6,r*.012)))
                    painter.drawLine(QPointF(center.x()+math.cos(a)*r*.23,center.y()+math.sin(a)*r*.23),
                                     QPointF(center.x()+math.cos(a)*r*.28,center.y()+math.sin(a)*r*.28))
                speed=self.city_speed if self.drive_type=="city" and getattr(self,"shared_cockpit",False) else self.speed
                charge=clamp(getattr(self,"battery_kwh",50.)/getattr(self,"battery_capacity_kwh",50.))
                angle=math.radians(140+260*(clamp(speed/MAX_KMH) if x<0 else charge))
                painter.setPen(QPen(QColor(222,76,58),max(1.,r*.026)))
                painter.drawLine(center,QPointF(center.x()+math.cos(angle)*r*.20,center.y()+math.sin(angle)*r*.20))
                if x>0:
                    font=painter.font();font.setPixelSize(max(7,round(r*.10)));painter.setFont(font)
                    painter.setPen(QColor(210,230,220))
                    painter.drawText(QRectF(center.x()-r*.29,center.y()+r*.06,r*.58,r*.17),
                                     Qt.AlignmentFlag.AlignCenter,f"{charge:.0%}")
            painter.translate(cx,cy);painter.rotate(self.steering_angle);painter.scale(r,r)
            leather=QLinearGradient(0,-1.,0,1.)
            leather.setColorAt(0,QColor(*mix((22,25,30),(63,69,75),day)))
            leather.setColorAt(.46,QColor(*mix((8,10,14),(23,27,32),day)))
            leather.setColorAt(1,QColor(11,14,18))
            painter.setPen(QPen(QColor(5,7,10),.23))
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawEllipse(QPointF(0,0),.89,.89)
            painter.setPen(QPen(QBrush(leather),.185))
            painter.drawEllipse(QPointF(0,0),.89,.89)
            painter.setPen(QPen(QColor(*trim),.012))
            painter.drawEllipse(QPointF(0,0),.817,.817)
            for j in range(0,96,2):
                a=j*math.tau/96
                painter.drawLine(QPointF(math.cos(a)*.808,math.sin(a)*.808),
                                 QPointF(math.cos(a+.024)*.828,math.sin(a+.024)*.828))
            for points in (((-.91,-.16),(-.33,-.18),(-.23,.14),(-.84,.12)),
                           ((.91,-.16),(.33,-.18),(.23,.14),(.84,.12)),
                           ((-.20,.15),(.20,.15),(.12,.89),(-.12,.89))):
                polygon(painter,tuple(QPointF(x,y) for x,y in points),edge)
            polygon(painter,tuple(QPointF(x,y) for x,y in
                ((-.12,.33),(.12,.33),(.065,.82),(-.065,.82))),trim)
            for side in (-1,1):
                painter.setPen(QPen(QColor(*trim),.012))
                painter.setBrush(QColor(22,25,30))
                painter.drawRoundedRect(QRectF(side*.52-.13,-.11,.26,.18),.04,.04)
                painter.setPen(QPen(QColor(136,148,160),.013))
                painter.drawLine(QPointF(side*.52-.09,-.02),QPointF(side*.52+.09,-.02))
            painter.setPen(QPen(QColor(*trim),.022))
            painter.setBrush(QColor(*dark))
            painter.drawRoundedRect(QRectF(-.34,-.25,.68,.51),.17,.17)
            painter.setPen(QPen(QColor(*trim),.027))
            painter.drawEllipse(QPointF(0,-.015),.095,.071)
        finally:
            painter.restore()
    def inspect(self,x,y,width,height):
        if self.drive_type=="city":
            label=self.city.inspect(x,y)
            if label:return
        else:
            for rect,label in reversed(getattr(self,"vehicle_hits",[])):
                if rect.contains(QPointF(x,y)):
                    self.ring_inspected=(x,y,label,self.drive_clock+3.)
                    return
        if self.cockpit and y>height*.70:
            label="Steering wheel" if abs(x-width*.5)<width*.19 else "Battery gauge" if x<width*.5 else "Ventilation"
            self.ring_inspected=(x,y,label,self.drive_clock+3.)
    def draw_ring_inspection(self,painter,view):
        data=getattr(self,"ring_inspected",None)
        if not data or data[3]<=self.drive_clock:return
        x,y,label,end=data
        draw_inspection_label(painter,view.width,view.height,x,y,
                              rolling_translator()(label),(end-self.drive_clock)/.6)
    def draw_minimap(self,painter,view):
        radius=min(54.,view.width*.10,view.height*.16)
        if radius<22.:return
        center=QPointF(view.width-radius-8.,view.height-radius-8.)
        painter.save()
        try:
            path=QPainterPath();path.addEllipse(center,radius,radius)
            painter.setClipPath(path,Qt.ClipOperation.IntersectClip)
            painter.fillRect(QRectF(center.x()-radius,center.y()-radius,2*radius,2*radius),QColor(52,69,67,240))
            painter.setPen(QPen(QColor(205,211,214),3.2))
            if self.drive_type=="city":
                m=self.city_module;pos,f=self.city.ego.pose(self.side)
                node=m.grid_cell(pos);scale=radius/140.
                def coord(world):return QPointF(center.x()+(world[0]-pos[0])*scale,center.y()+(world[1]-pos[1])*scale)
                for i in range(node[0]-2,node[0]+3):
                    for j in range(node[1]-2,node[1]+3):
                        n=(i,j)
                        for arm in m.road_arms(n):
                            if m.edge_allowed(n,arm):painter.drawLine(coord(m.node_world(n)),coord(m.node_world(m.next_node(n,arm))))
                        if m.roundabout(n):
                            painter.drawEllipse(coord(m.node_world(n)),m.ROUND_RADIUS*scale,m.ROUND_RADIUS*scale)
            else:
                f=(0.,-1.)
                prev=None
                for d in range(-150,151,15):
                    x=(road_center(self.distance+d)-road_center(self.distance))*radius/150.
                    point=QPointF(center.x()+x,center.y()-d*radius/150.)
                    if prev is not None:painter.drawLine(prev,point)
                    prev=point
            painter.setPen(Qt.PenStyle.NoPen);painter.setBrush(QColor(255,206,70))
            polygon(painter,(QPointF(center.x()+f[0]*9,center.y()+f[1]*9),QPointF(center.x()-f[0]*5-f[1]*5,center.y()-f[1]*5+f[0]*5),QPointF(center.x()-f[0]*5+f[1]*5,center.y()-f[1]*5-f[0]*5)),(255,206,70))
        finally:painter.restore()
        painter.save()
        painter.setBrush(Qt.BrushStyle.NoBrush);painter.setPen(QPen(QColor(255,255,255),2))
        painter.drawEllipse(center,radius,radius)
        polygon(painter,(QPointF(center.x(),center.y()-radius+4),QPointF(center.x()-5,center.y()-radius+15),QPointF(center.x()+5,center.y()-radius+15)),(220,43,48))
        painter.restore()
