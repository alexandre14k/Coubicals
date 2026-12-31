"""Weather, seasons, astronomical sky, precipitation and wind."""
import math
import random
from PyQt6.QtCore import QPointF,QRectF,Qt
from PyQt6.QtGui import QBrush,QColor,QLinearGradient,QPainterPath,QPen,QRadialGradient
from coubicals_driving_highway import CAMERA_HEIGHT,clamp,mix,polygon,smooth
from coubicals_driving_universe import rolling_tunnel
from datetime import datetime
from functools import lru_cache
ROLLING_LIGHTS={
    "morning":(.83,.35,.18,.16),
    "midday":(1.,0.,.50,.55),
    "sunset":(.44,.85,.86,.055),
    "night":(0.,0.,.50,-.2),
}
CLOUD_COVER={"none":0,"partial":1,"dense":2,"full":3}
CLOUD_DIM=(1.,.96,.88,.79)
WINTER_CLOUD_DIM=(1.,.92,.80,.69)
def cloud_blue(cover,season):
    level=CLOUD_COVER[cover]
    return (0.,.065,.13,.20)[level] if season!="winter" else (0.,.12,.23,.36)[level]
def draw_cloud_light(painter,width,height,day,cover,season):
    if getattr(painter,"wireframe",False) is True or day<=0:return
    alpha=round(255*cloud_blue(cover,season)*(.7+.3*day))
    if alpha:
        painter.fillRect(QRectF(0,0,width,height),QColor(83,143,225,alpha))
def draw_cloud_deck(painter,width,horizon,day,cover,season):
    level=CLOUD_COVER[cover]
    if level<2 or horizon<=0:return
    tone=mix((24,32,49),(177,194,215) if season=="winter" else (188,201,216),day)
    alpha=round((78 if level==2 else 224)*(.48+.52*day))
    gradient=QLinearGradient(0,0,0,horizon)
    gradient.setColorAt(0,QColor(*tone,alpha))
    gradient.setColorAt(.74,QColor(*tone,alpha))
    gradient.setColorAt(1,QColor(*tone,round(alpha*.72)))
    painter.fillRect(QRectF(0,0,width,horizon),QBrush(gradient))
BALLOON_PALETTES=(((222,151,53),(176,57,46)),((55,146,209),(241,223,151)),
                  ((199,77,122),(242,176,112)),((67,150,111),(238,219,88)),
                  ((149,100,202),(233,185,225)),((222,91,61),(239,235,220)))
BALLOON_RADIUS_METERS=12.
BALLOON_PATTERNS=("panels","bands","checks","diagonal","central")
def balloon_field(rng):
    count=rng.randint(1,3)
    origin=rng.random()
    speed=rng.uniform(.00065,.0016)
    elevation=rng.uniform(.16,.22)
    palettes=rng.sample(BALLOON_PALETTES,count)
    patterns=rng.sample(BALLOON_PATTERNS,count)
    return tuple(((origin+(i-(count-1)/2)*.027)%1.,speed,
                  elevation+(.036 if i%2 else -.018),rng.uniform(520.,670.),
                  palettes[i],patterns[i]) for i in range(count))
def balloon_radius(focal,depth):
    return focal*BALLOON_RADIUS_METERS/depth
def balloon_fabric(painter,x,y,radius,base,band,pattern):
    w=radius*.78
    bounds=QRectF(x-w,y-radius,2*w,2*radius)
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(QColor(*base))
    painter.drawEllipse(bounds)
    if getattr(painter,"wireframe",False) is True:
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.setPen(QPen(QColor(*band),.7))
        for side in (-1,1):
            rib=QPainterPath()
            rib.moveTo(QPointF(x,y-radius))
            rib.quadTo(QPointF(x+side*w,y),QPointF(x,y+radius))
            painter.drawPath(rib)
        return
    envelope=QPainterPath()
    envelope.addEllipse(bounds)
    painter.save()
    try:
        painter.setClipPath(envelope,Qt.ClipOperation.IntersectClip)
        color=QColor(*band)
        if pattern=="panels":
            for k in (-2,0,2):
                painter.fillRect(QRectF(x+(k-.45)*w/2,y-radius,w*.45,2*radius),color)
        elif pattern=="bands":
            for k in (-.70,.06):
                painter.fillRect(QRectF(x-w,y+k*radius,2*w,.34*radius),color)
        elif pattern=="checks":
            for row in range(4):
                for col in range(4):
                    if (row+col)%2==0:
                        painter.fillRect(QRectF(x-w+col*w/2,y-radius+row*radius/2,w/2,radius/2),color)
        elif pattern=="diagonal":
            painter.setPen(QPen(color,w*.34))
            for k in (-2,-1,0,1,2):
                painter.drawLine(QPointF(x-w+k*w*.72,y+radius),
                                 QPointF(x+w+k*w*.72,y-radius))
        else:
            painter.setBrush(color)
            painter.drawEllipse(QPointF(x,y),w*.45,radius)
    finally:painter.restore()
def draw_balloon_field(painter,width,height,horizon,clock,day,haze,balloons,
                       angle=None,focal=None):
    if horizon<=0 or not balloons:return
    focal=height*1.15 if focal is None else focal
    painter.save()
    try:
        painter.setClipRect(QRectF(0,0,width,horizon),Qt.ClipOperation.IntersectClip)
        for offset,speed,elevation,distance,colors,pattern in balloons:
            phase=(offset+clock*speed)%1.
            depth=distance
            if angle is None:
                x=width*(-.10+1.20*phase)
            else:
                diff=(phase*math.tau-angle+math.pi)%math.tau-math.pi
                if abs(diff)>1.12:continue
                depth=distance*math.cos(diff)
                x=width/2+math.tan(diff)*focal
            radius=balloon_radius(focal,depth)
            y=height*(elevation+.013*math.sin(phase*math.tau))
            if radius<.5 or x+radius<0 or x-radius>width or y+radius*1.6>horizon:continue
            base,band=(mix(mix((34,37,48),c,.26+.74*day),haze,.15) for c in colors)
            balloon_fabric(painter,x,y,radius,base,band,pattern)
            painter.setPen(QPen(QColor(*mix((43,42,45),(93,78,59),day)),max(.5,radius*.055)))
            for side in (-1,1):
                painter.drawLine(QPointF(x+side*radius*.30,y+radius*.85),
                                 QPointF(x+side*radius*.16,y+radius*1.35))
            painter.fillRect(QRectF(x-radius*.21,y+radius*1.35,radius*.42,radius*.25),
                             QColor(*mix((47,42,40),(132,89,51),day)))
    finally:painter.restore()
ROLLING_DEFAULT= "midday"
def rolling_local_scenario(now=None):
    hour=(datetime.now() if now is None else now).hour
    if 6<=hour<10:
        return "morning"
    if 10<=hour<17:
        return "midday"
    if 17<=hour<20:
        return "sunset"
    return "night"
LAUNCH_MOON_PHASE=random.SystemRandom().randrange(7)
def draw_moon_disc(painter,x,y,radius,phase,opacity=1.):
    phase=int(phase)%7
    illumination=(.23,.50,.77,1.,.77,.50,.23)[phase]
    side=1 if phase<=3 else -1
    path=QPainterPath()
    for i in range(41):
        a=-math.pi/2+math.pi*i/40
        point=QPointF(x+side*radius*math.cos(a),y+radius*math.sin(a))
        (path.moveTo if i==0 else path.lineTo)(point)
    for i in range(40,-1,-1):
        a=-math.pi/2+math.pi*i/40
        path.lineTo(QPointF(x+side*radius*(1-2*illumination)*math.cos(a),y+radius*math.sin(a)))
    path.closeSubpath()
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(QColor(225,234,248,round(248*clamp(opacity))))
    painter.drawPath(path)
ROLLING_LABELS={
    "morning": "Morning", "midday": "Midday",
    "sunset": "Sunset", "night": "Night",
}
def draw_bird_flocks(painter,width,height,horizon,clock,day,heading=None,focal=None):
    if day<.20 or width<=0 or height<=0:return
    rng=random.Random(27488)
    painter.save()
    try:
        painter.setPen(Qt.PenStyle.NoPen)
        tone=mix((35,38,47),(53,61,64),day)
        for group in range(2):
            phase=(clock+group*39.)%90.
            if phase>52.:continue
            travel=phase/52.
            bearing=-1.05+2.10*travel+group*.56
            if heading is None:
                cx=width*(-.18+1.36*travel)
                if group:cx=width-cx
            else:
                diff=(bearing-heading+math.pi)%math.tau-math.pi
                if abs(diff)>1.18:continue
                cx=width*.5+math.tan(diff)*focal
            cy=min(height*.39,horizon*.83)*(.35+group*.25+.06*math.sin(phase*.1))
            for i in range(7):
                spread=max(2.,height*(.008+rng.random()*.003))
                direction=-1 if group==1 and heading is None else 1
                row=(i+1)//2;side=-1 if i%2 else 1
                x=cx-direction*row*spread*2.7
                y=cy+side*row*spread*.94
                if x<-spread or x>width+spread or y>=horizon:continue
                flap=math.sin(clock*10.4+i*1.7)
                lift=spread*(.30+.68*flap)
                polygon(painter,(QPointF(x-spread,y-lift),QPointF(x-spread*.38,y-spread*.17),
                    QPointF(x,y+spread*.12),QPointF(x+spread*.38,y-spread*.17),
                    QPointF(x+spread,y-lift),QPointF(x+spread*.37,y+spread*.14),
                    QPointF(x,y+spread*.30),QPointF(x-spread*.37,y+spread*.14)),tone)
    finally:painter.restore()
EARTH_RADIUS=6371000.
CLOUD_SKY_HORIZON=.43
@lru_cache(maxsize=1)
def cloud_field():
    rng=random.Random(21781)
    rows=[]
    for layer,count,near,far in ((0,9,4500.,13000.),(1,11,13000.,40000.),
                                  (2,12,40000.,155000.)):
        for i in range(count):
            dist=near*(far/near)**rng.random()
            altitude=rng.uniform(1250.,2400.)
            width=rng.uniform(950.,2300.)*(1+layer*.20)
            thickness=rng.uniform(330.,680.)
            x=(i+rng.random())/count
            rows.append((dist,altitude,width,thickness,x,rng.uniform(.65,1.35),rng.randrange(12)))
    return tuple(sorted(rows,reverse=True))
def cloud_projection(view,distance,altitude,width,thickness):
    theta=distance/EARTH_RADIUS
    horizontal=(EARTH_RADIUS+altitude)*math.sin(theta)
    z=(EARTH_RADIUS+altitude)*math.cos(theta)-EARTH_RADIUS-CAMERA_HEIGHT
    focal=view.height*.77
    center=view.height*CLOUD_SKY_HORIZON-focal*z/horizontal
    rw=focal*width/horizontal
    rh=focal*thickness/horizontal
    visibility=smooth((z+thickness*.25)/(altitude*.35))
    return center,rw,rh,visibility
@lru_cache(maxsize=12)
def cloud_shape(seed):
    rng=random.Random(8713+seed*137)
    path=QPainterPath()
    path.setFillRule(Qt.FillRule.WindingFill)
    path.addEllipse(QRectF(-.99,-.12,1.98,.65))
    for i in range(7):
        x=-.82+i*.26+rng.uniform(-.07,.07)
        radius=rng.uniform(.24,.43)
        top=rng.uniform(-.48,-.90) if 1<=i<=5 else rng.uniform(-.25,-.53)
        path.addEllipse(QRectF(x-radius,top,2*radius,.38-top))
    return path
class WeatherMixin:
    """Weather, seasons, astronomical sky, precipitation and wind."""
    def set_scenario(self,scenario):
        if scenario not in ROLLING_LIGHTS:
            raise ValueError("Invalid rolling highway scenario")
        self.scenario=scenario
    @property
    def winter(self):
        return self.season == "winter"
    @property
    def desert_season(self):
        return self.season=="desert" or self.mode=="desert"
    def set_season(self,season):
        if season=="city":
            self.set_drive_type("city")
            return
        if season not in ("summer", "autumn", "winter", "desert"):
            raise ValueError("Invalid driving season")
        if season != self.season:
            self.season=season
            self.next_weather=self.drive_clock + self.rng.uniform(8,18)
            self.slow_until=0.
            self.next_slow=self.drive_clock + self.rng.uniform(9,28)
    @property
    def snow_enabled(self):
        return self.winter if self.snow_override is None else self.snow_override
    def set_snow(self,enabled):
        self.snow_override=bool(enabled)
    def set_wind(self,enabled):
        self.wind_enabled=bool(enabled)
    def set_wind_direction(self,value):
        if value in ("left","right","front"):
            self.wind_direction=value
    def wind_vector(self):
        if not self.wind_enabled or (self.drive_type!="city" and self.mode=="rolling" and rolling_tunnel(self.distance)):
            return 0.,0.
        return {"left":(1.,1.),"right":(-1.,1.),"front":(0.,math.sqrt(2.))}[self.wind_direction]
    def wind_horizontal(self):
        return self.wind_vector()[0]*.23
    def advance_wind(self,dt):
        x,y=self.wind_vector()
        ease=1-math.exp(-dt*3.)
        self.wind+=(.23*x-self.wind)*ease
        self.wind_down+=(.23*y-self.wind_down)*ease
        self.wind_phase[0]+=self.wind*dt
        self.wind_phase[1]+=self.wind_down*dt
        self.rain_phase+=self.wind/.23*dt
        speed=self.city_speed if self.drive_type=="city" else self.speed
        gain=clamp(speed/95.,0.,1.4)
        gust=.80+.30*math.sin(self.drive_clock*1.4)+.20*math.sin(self.drive_clock*2.7)
        force=2.2*(self.wind/.23)*gain*gust
        restoring=8.5*self.wind_offset+4.8*self.wind_velocity
        self.wind_velocity=clamp(self.wind_velocity+(force-restoring)*dt,-.60,.60)
        self.wind_offset=clamp(self.wind_offset+self.wind_velocity*dt,-.32,.32)
        if abs(self.wind_offset)>=.32 and self.wind_velocity*self.wind_offset>0:
            self.wind_velocity=0.
        if self.drive_type=="city":
            self.city.ego.wind_offset=self.wind_offset
    def wind_steering(self):
        speed=self.city_speed if self.drive_type=="city" else self.speed
        gain=clamp(speed/90.)
        gust=1.+.22*math.sin(self.drive_clock*1.4)+.12*math.sin(self.drive_clock*2.7)
        correction=-3.0*(self.wind/.23)*gain*gust-8.*self.wind_offset-4.*self.wind_velocity
        return clamp(correction,-7.,7.)
    def set_cloud_cover(self,value):
        if value not in CLOUD_COVER:raise ValueError("Invalid cloud cover")
        self.cloud_cover=value
    def set_birds(self,enabled):
        self.birds_enabled=bool(enabled)
    def set_balloons(self,enabled):
        self.balloons_enabled=bool(enabled)
    def set_rain(self,enabled):
        self.rain=bool(enabled)
    def set_rain_level(self,level):
        self.rain_level=max(0,min(3,int(level)))
        self.rain=self.rain_level>0
    def set_snow_level(self,level):
        self.snow_level=max(0,min(3,int(level)))
        self.set_snow(self.snow_level>0)
    def set_wipers(self,enabled):
        self.wipers=bool(enabled)
    def set_fog(self,enabled):
        self.set_fog_level(2 if enabled else 0)
    def set_fog_level(self,level):
        self.fog_level=int(clamp(level,0,3))
        self.fog_enabled=bool(self.fog_level)
        self.fog_strength=self.fog_target=(0.,.28,.58,.92)[self.fog_level]
        self.next_fog=self.drive_clock+self.rng.uniform(15,40)
    def advance_fog(self,dt):
        if not self.fog_enabled:
            return
        if self.drive_clock>=self.next_fog:
            self.fog_target=clamp((0.,.28,.58,.92)[self.fog_level]+self.rng.uniform(-.06,.06))
            self.next_fog=self.drive_clock+self.rng.uniform(18,42)
        self.fog_strength+=(self.fog_target-self.fog_strength)*(1-math.exp(-dt*.16))
    def light(self):
        day,warmth,x,y=ROLLING_LIGHTS[self.scenario]
        level=CLOUD_COVER[self.cloud_cover]
        if self.winter and self.scenario!="night":
            day*=WINTER_CLOUD_DIM[level]
            warmth*=1.-.15*level
            y*=.58
        else:
            day*=CLOUD_DIM[level]
            if self.desert_season and self.scenario!="night":
                warmth=min(1.,warmth+.13)
                x=.50+(x-.50)*.43
                y=min(.76,y*1.12)
        return day,warmth*(1.-.12*level),x,y
    def winter_tint(self,day):
        if self.scenario=="morning":
            return (89,143,225)
        if self.scenario=="sunset":
            return (67,107,194)
        return mix((47,65,101),(185,209,232),day)
    def winter_fog_color(self,day):
        return mix(self.winter_tint(day),mix((36,54,86),(211,227,242),day),.32)
    def winter_color(self,color,day,amount=.30):
        strength=min(.92,amount*1.85) if self.scenario in ("morning","sunset") else amount
        return mix(color,self.winter_tint(day),strength*CLOUD_COVER[self.cloud_cover]/3.)
    def depth_fog(self,d):
        base=max(smooth((d-55)/540),self.visibility_fade(d))
        if not self.fog_strength:
            return base
        mist=1-math.exp(-max(0.,d)*self.fog_strength/95.)
        return max(base,mist)
    def draw_fog_layer(self,painter,view,day,haze):
        top=max(0.,view.horizon-view.height*.16)
        gradient=QLinearGradient(0,top,0,view.height)
        alpha=round(110*self.fog_strength*(.55+.45*day))
        gradient.setColorAt(0.,QColor(*haze,0))
        gradient.setColorAt(.26,QColor(*haze,alpha))
        gradient.setColorAt(.64,QColor(*haze,round(alpha*.42)))
        gradient.setColorAt(1.,QColor(*haze,0))
        painter.fillRect(QRectF(0,top,view.width,view.height-top),QBrush(gradient))
    def draw_clouds(self,painter,view,day,warmth,haze):
        level=CLOUD_COVER[self.cloud_cover]
        if not level:return
        cover=(.52,.83,1.)[level-1]
        draw_cloud_deck(painter,view.width,view.horizon,day,self.cloud_cover,self.season)
        painter.save()
        try:
            painter.setClipRect(QRectF(0,0,view.width,max(0.,view.horizon)),
                                Qt.ClipOperation.IntersectClip)
            for index,(distance,altitude,width,thickness,x,wind,seed) in enumerate(cloud_field()):
                if level==1 and index%3!=0 or level==2 and index%4==0:continue
                cy,rw,rh,visible=cloud_projection(view,distance,altitude,width,thickness)
                if visible<=.01 or cy+rh*.6<0 or cy-rh>view.horizon or rw<.45:
                    continue
                rw*=1.+.22*(level-1);rh*=1.+.13*(level-1)
                if self.winter:
                    rw*=1.35;rh*=1.15
                wrap_margin=rw*1.35
                spread=view.width+2*wrap_margin
                shift=self.seconds*view.height*.0025*wind*min(1.3,8000./distance)
                cx=(x*spread-shift)%spread-wrap_margin
                air=clamp(distance/90000.)
                alpha=round(246*visible*cover*(1-.65*air))
                if not self.winter and self.scenario=="night":
                    alpha=round(alpha*.17)
                if alpha<3:
                    continue
                light=mix((47,58,77),(244,247,251),day)
                shadow=mix((21,33,49),(139,164,188),day)
                if self.winter:
                    light=self.winter_color(light,day,.52)
                    shadow=self.winter_color(shadow,day,.67)
                else:
                    light=mix(light,(255,200,163),warmth*.47)
                    shadow=mix(shadow,(161,112,119),warmth*.29)
                light=mix(light,haze,air*.78)
                shadow=mix(shadow,haze,air*.85)
                painter.save()
                try:
                    painter.translate(cx,cy)
                    painter.scale(rw,rh)
                    gradient=QLinearGradient(0,-.93,0,.60)
                    gradient.setColorAt(0.,QColor(*light,alpha))
                    gradient.setColorAt(.46,QColor(*mix(light,shadow,.18),alpha))
                    gradient.setColorAt(1.,QColor(*shadow,alpha))
                    painter.setPen(Qt.PenStyle.NoPen)
                    painter.setBrush(QBrush(gradient))
                    painter.drawPath(cloud_shape(seed))
                finally:
                    painter.restore()
        finally:
            painter.restore()
    def draw_sky(self,painter,view,day,warmth,sun_x,sun_y,haze):
        if self.winter or self.scenario!="night":
            w,h=view.width,view.horizon
            g=QLinearGradient(0,0,0,max(1,h))
            if self.winter:
                top=self.winter_color(mix((39,48,66),(123,147,169),day),day,.68)
                bottom=mix(self.winter_color(mix((73,85,104),(207,218,227),day),day,.65),haze,self.fog_strength)
            else:
                top=mix(mix((3,10,28),(32,113,184),day),(56,55,75),warmth*.48)
                bottom=haze
            g.setColorAt(0,QColor(*top));g.setColorAt(1,QColor(*bottom))
            painter.fillRect(QRectF(0,0,w,h+1),QBrush(g))
            painter.setPen(Qt.PenStyle.NoPen)
            if day<.60:
                for x,y,brightness in self.stars:
                    painter.setBrush(QColor(220,232,255,round(220*brightness*clamp((.60-day)/.60))))
                    painter.drawEllipse(QPointF(x*w,y*view.height*.43*.91),.8,.8)
            if (self.winter and day>0) or (not self.winter and sun_y>-.025):
                position=QPointF(sun_x*w,view.height*(.43-.65*sun_y))
                radius=max(3.,view.height*(.032 if self.winter else .027))
                if self.winter:
                    sun_alpha=(255,200,125,75)[CLOUD_COVER[self.cloud_cover]]
                    painter.setBrush(QColor(241,234,216,round(sun_alpha*(1-self.fog_strength))))
                else:
                    glow=QRadialGradient(position,5*radius)
                    glow.setColorAt(0,QColor(255,215,140,170))
                    glow.setColorAt(1,QColor(255,192,105,0))
                    painter.setBrush(QBrush(glow))
                    painter.drawEllipse(position,5*radius,5*radius)
                    painter.setBrush(QColor(*mix((255,250,225),(255,162,85),warmth)))
                painter.drawEllipse(position,radius,radius)
            if day<.50:
                draw_moon_disc(painter,.72*w,.27*view.height*.43,max(4.,view.height*.033),self.moon_seed,1-self.fog_strength*.5)
            self.draw_aircraft(painter,view,day,.22 if self.winter else 1.)
            self.draw_clouds(painter,view,day,warmth,haze)
            self.draw_balloon(painter,view,day,haze)
            if self.birds_enabled:draw_bird_flocks(painter,view.width,view.height,view.horizon,self.drive_clock,day)
            return
        sky=QLinearGradient(0,0,0,view.horizon)
        sky.setColorAt(0,QColor(2,5,20))
        sky.setColorAt(1,QColor(*haze))
        painter.fillRect(QRectF(0,0,view.width,view.horizon + 1),QBrush(sky))
        painter.setPen(Qt.PenStyle.NoPen)
        sky_height=view.height*.43
        for x,y,brightness in self.stars:
            painter.setBrush(QColor(220,234,255,round(255 * brightness)))
            r=.55 + brightness
            painter.drawEllipse(QPointF(x * view.width,y * sky_height * .95),r,r)
        radius=max(4.,view.height * .033)
        x,y=view.width * .72,sky_height * .27
        draw_moon_disc(painter,x,y,radius,self.moon_seed,1-self.fog_strength*.5)
        self.draw_aircraft(painter,view,day)
        self.draw_clouds(painter,view,day,warmth,haze)
        self.draw_balloon(painter,view,day,haze)
    def draw_balloon(self,painter,view,day,haze):
        if not self.balloons_enabled:return
        draw_balloon_field(painter,view.width,view.height,view.horizon,self.drive_clock,
                           day,haze,self.balloons)
    def advance_snow(self,dt):
        self.snow_target=(0.,.26,.55,.92)[self.snow_level]
        ease=1-math.exp(-dt*.4)
        self.snow_strength+=(self.snow_target-self.snow_strength)*ease
        gust=self.wind+(math.sin(self.drive_clock*1.1)*.025*self.snow_strength if self.wind_enabled else 0.)
        for particle in self.snow:
            x,y,size,threshold=particle
            drag=.5+size*.25
            particle[0]=(x+gust*drag*dt/self.weather_aspect)%1.
            particle[1]=(y+(.045+size*.035+(self.city_speed if self.drive_type=="city" else self.speed)/3600+self.wind_down*drag)*dt)%1.
    def draw_snow(self,painter,view,day):
        if self.snow_strength>.35:
            painter.fillRect(QRectF(0,0,view.width,view.height),
                             QColor(205,219,232,round(46*self.snow_strength)))
        painter.setPen(Qt.PenStyle.NoPen)
        scale=clamp(view.height/500,.65,1.8)
        for x,y,size,threshold in self.snow:
            opacity=smooth((self.snow_strength-threshold+.12)/.12)
            if not opacity:
                continue
            radius=size*scale*(.78+.22*self.snow_strength)
            px,py=x*view.width,y*view.height
            painter.setBrush(QColor(248,251,255,round((85+110*day)*opacity)))
            painter.drawEllipse(QPointF(px,py),radius,radius)
            if abs(self.wind)>.09 and size>1.5:
                painter.setPen(QPen(QColor(245,250,255,round(62*opacity)),max(.5,radius*.65)))
                painter.drawLine(QPointF(px-math.copysign(radius*1.8,self.wind),py-radius*1.8),QPointF(px,py))
                painter.setPen(Qt.PenStyle.NoPen)
    def draw_wind(self,painter,view,day):
        w,h=view.width,view.height
        painter.save()
        try:
            painter.setPen(QPen(QColor(192,190,170,round(25+30*day)),max(.5,h*.0012)))
            for x,y,size,_ in self.snow[::9]:
                if self.wind_direction=="front":
                    phase=(size*.3+self.drive_clock*.35)%1.
                    dx,dy=(x-.5)*w,(y-.46)*h
                    a=.2+phase*.9
                    px,py=w*.5+dx*a,h*.46+dy*a
                    end=QPointF(px+dx*.045,py+dy*.045)
                else:
                    dx,dy=self.wind_vector()
                    px=(x*w+self.wind_phase[0]*h)%w
                    py=(.48+(y*.42+self.wind_phase[1])%.42)*h
                    length=h*.018
                    end=QPointF(px+dx*length,py+dy*length)
                if self.season=="autumn":
                    radius=max(1.,min(5.,h*.006*size))
                    angle=self.drive_clock*2.+size*4.
                    co,si=math.cos(angle),math.sin(angle)
                    color=mix((121,58,27),(218,144,50),clamp(y))
                    painter.setPen(Qt.PenStyle.NoPen)
                    painter.setBrush(QColor(*color))
                    def leaf(a,b):
                        return QPointF(px+radius*(a*co-b*si),py+radius*(a*si+b*co))
                    polygon(painter,(leaf(-1,0),leaf(-.35,-.65),leaf(1,0),leaf(-.35,.65)),color)
                else:
                    painter.drawLine(QPointF(px,py),end)
        finally:
            painter.restore()
    def draw_rain(self,painter,view,day):
        w,h=view.width,view.height
        painter.save()
        try:
            intensity=max(1,self.rain_level)
            painter.fillRect(QRectF(0,0,w,h),QColor(50,65,80,12*intensity))
            painter.setPen(QPen(QColor(192,207,222,round(48+day*30+intensity*12)),max(.6,h*.0016)))
            for x,y,size,_ in self.snow[:(35,85,155)[intensity-1]]:
                fall=.8+size*.12
                x=(x*w+self.rain_phase*fall*h)%w
                y=(y+self.drive_clock*fall)%1.*h
                length=h*(.035+size*.009)*(1.55 if self.wind_enabled and self.wind_direction=="front" else 1.)
                painter.drawLine(QPointF(x,y),QPointF(x+length*self.wind/.23,y+length))
        finally:
            painter.restore()
    def draw_wipers(self,painter,view,day):
        w,h=view.width,view.height
        sweep=.5-.5*math.cos(self.drive_clock*math.tau/1.65)
        painter.save()
        try:
            for pivot in (.27,.72):
                x,y=w*pivot,h*.88 if self.cockpit else h*1.03
                length=min(h*.68,w*.43)
                angle=math.radians(168.-105.*sweep)
                tip=QPointF(x+length*math.cos(angle),y-length*math.sin(angle))
                joint=QPointF(x,y)
                painter.setPen(QPen(QColor(13,17,20,235),max(2.,h*.008)))
                painter.drawLine(joint,tip)
                dx,dy=math.cos(angle)*length*.28,-math.sin(angle)*length*.28
                painter.setPen(QPen(QColor(9,12,16,245),max(3.,h*.013)))
                painter.drawLine(QPointF(tip.x()-dx,tip.y()-dy),QPointF(tip.x()+dx*.40,tip.y()+dy*.40))
        finally:
            painter.restore()
