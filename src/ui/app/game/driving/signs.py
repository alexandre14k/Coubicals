"""Road signs, warnings, route indications and driving HUD notices."""
import math
from PyQt6.QtCore import QPointF,QRectF,Qt
from PyQt6.QtGui import QColor,QPainter,QPainterPath,QPen
from coubicals_driving_highway import (
    EXIT_LENGTH,
    LANE_WIDTH,
    MEDIAN,
    ROAD_EDGE,
    SHOULDER,
    clamp,
    mix,
    polygon,
    solid_box,
    straight_remaining,
)
from coubicals_driving_universe import (
    ROLLING_ROUTE,
    TUNNEL_SIGN_OFFSET,
    WORK_LENGTH,
    WORK_LIMIT,
    WORK_NOTICE,
    grade_sign_at_grid,
    rolling_grade,
    rolling_tunnel,
    rolling_tunnel_bounds,
    valley_at,
    work_ahead,
    works_sites,
)
from functools import lru_cache
@lru_cache(maxsize=1)
def rolling_translator():
    from i18n import I18nModel
    class RollingI18n(I18nModel):
        translations={
            "Restaurant":("Restaurant","Restaurant","Ristorante","Restaurante"),
            "Rain intensity":("Intensité de pluie","Regenstärke","Intensità pioggia","Intensidad de lluvia"),
            "Snow intensity":("Intensité de neige","Schneestärke","Intensità neve","Intensidad de nieve"),
            "Sound effects":("Effets sonores","Geräusche","Effetti sonori","Efectos sonoros"),
            "Tire effects":("Effets des pneus","Reifeneffekte","Effetti pneumatici","Efectos de neumáticos"),
            "Uneven road":("Route irrégulière","Unebene Straße","Strada sconnessa","Carretera irregular"),
            "Speed camera: €100 fine":("Radar : amende de 100 €","Blitzer: 100 € Bußgeld","Autovelox: multa di 100 €","Radar: multa de 100 €"),
            "Driving side":("Sens de circulation", "Verkehrsseite", "Lato di guida", "Sentido de circulación"),
            "Right side driving":("Conduite à droite", "Rechtsverkehr", "Guida a destra", "Circulación por la derecha"),
            "Left side driving":("Conduite à gauche", "Linksverkehr", "Guida a sinistra", "Circulación por la izquierda"),
            "Fog":("Brouillard", "Nebel", "Nebbia", "Niebla"),
            "Cloud cover":("Couverture nuageuse","Bewölkung","Copertura nuvolosa","Nubosidad"),
            "None":("Aucune","Keine","Nessuna","Ninguna"),
            "Partial":("Partielle","Teilweise","Parziale","Parcial"),
            "Dense":("Dense","Dicht","Densa","Densa"),
            "Full":("Totale","Bedeckt","Totale","Total"),
            "Birds":("Oiseaux", "Vögel", "Uccelli", "Aves"),
            "Balloons":("Montgolfières", "Heißluftballons", "Mongolfiere", "Globos aerostáticos"),
            "Ring road sign":("Boulevard\nPériphérique", "Ring-\nstraße", "Strada\nTangenziale", "Vía de\nCircunvalación"),
            "Exit":("Sortie", "Ausfahrt", "Uscita", "Salida"),
            "Parking":("Parking", "Parkplatz", "Parcheggio", "Aparcamiento"),
            "Parking requested":("Arrêt demandé", "Parkhalt angefordert", "Sosta richiesta", "Parada solicitada"),
            "Resting":("Repos", "Rast", "Riposo", "Descanso"),
            "Resume in {seconds} s":("Reprise dans {seconds} s", "Weiterfahrt in {seconds} s", "Ripresa tra {seconds} s", "Reanudar en {seconds} s"),
            "Recharge station":("Station de recharge", "Ladestation", "Stazione di ricarica", "Estación de recarga"),
            "Battery gauge":("Jauge de batterie", "Batterieanzeige", "Indicatore batteria", "Indicador de batería"),
            "Parked":("En stationnement", "Geparkt", "In sosta", "Estacionado"),
            "Ring road":("Périphérique", "Ringstraße", "Tangenziale", "Circunvalación"),
            "Middle separator":("Séparateur central", "Mitteltrennung", "Separatore centrale", "Separador central"),
            "Less traffic":("Moins de circulation", "Weniger Verkehr", "Meno traffico", "Menos tráfico"),
            "First-person view":("Vue à la première personne", "Ego-Perspektive", "Visuale in prima persona", "Vista en primera persona"),
            "3D rear view":("Vue 3D arrière", "3D-Ansicht von hinten", "Vista 3D posteriore", "Vista 3D trasera"),
            "Speed unit":("Unité de vitesse", "Geschwindigkeitseinheit", "Unità di velocità", "Unidad de velocidad"),
            "Simple view":("Vue simple", "Einfache Ansicht", "Visuale semplice", "Vista simple"),
            "Cockpit":("Habitacle", "Cockpit", "Abitacolo", "Habitáculo"),
            "Reduced forward visibility":("Visibilité avant réduite", "Reduzierte Sicht nach vorn", "Visibilità anteriore ridotta", "Visibilidad frontal reducida"),
            "Scenario type":("Type de scénario", "Szenariotyp", "Tipo di scenario", "Tipo de escenario"),
            "City driving":("Conduite en ville", "Stadtfahrt", "Guida in città", "Conducción urbana"),
            "Universe":("Univers", "Umgebung", "Ambiente", "Entorno"),
            "Spring / Summer":("Printemps / Été", "Frühling / Sommer", "Primavera / Estate", "Primavera / Verano"),
            "Rendering":("Rendu", "Darstellung", "Rendering", "Renderizado"),
            "Content":("Contenu", "Inhalt", "Contenuto", "Contenido"),
            "Wireframe":("Filaire", "Drahtmodell", "Reticolo", "Malla"),
            "City detail distance":("Distance de détail en ville", "Detailentfernung Stadt", "Distanza dettagli città", "Distancia de detalle urbano"),
            "Low":("Faible", "Niedrig", "Bassa", "Baja"),
            "Medium":("Moyenne", "Mittel", "Media", "Media"),
            "High":("Élevée", "Hoch", "Alta", "Alta"),
            "Far":("Lointaine", "Weit", "Lontana", "Lejana"),
            "Scenario":("Scénario", "Szenario", "Scenario", "Escenario"),
            "City":("Ville", "Stadt", "Città", "Ciudad"),
            "Snow":("Neige", "Schnee", "Neve", "Nieve"),
            "Wind":("Vent", "Wind", "Vento", "Viento"),
            "Wind direction":("Direction du vent", "Windrichtung", "Direzione del vento", "Dirección del viento"),
            "Left":("Gauche", "Links", "Sinistra", "Izquierda"),
            "Right":("Droite", "Rechts", "Destra", "Derecha"),
            "Front":("Avant", "Vorne", "Fronte", "Frente"),
            "Summer":("Été", "Sommer", "Estate", "Verano"),
            "Autumn":("Automne", "Herbst", "Autunno", "Otoño"),
            "Rain":("Pluie", "Regen", "Pioggia", "Lluvia"),
            "Windscreen wipers":("Essuie-glaces", "Scheibenwischer", "Tergicristalli", "Limpiaparabrisas"),
            "Winter":("Hiver", "Winter", "Inverno", "Invierno"),
            "Desert":("Désert", "Wüste", "Deserto", "Desierto"),
            "Headlights":("Phares", "Scheinwerfer", "Fari", "Faros"),
            "Side lights":("Feux de position","Standlicht","Luci di posizione","Luces de posición"),
            "Low beam":("Feux de croisement","Abblendlicht","Anabbaglianti","Luces de cruce"),
            "High beam":("Feux de route","Fernlicht","Abbaglianti","Luces de carretera"),
            "Automatic":("Automatique", "Automatisch", "Automatico", "Automático"),
            "On":("Activé", "Ein", "Acceso", "Activado"),
            "Off":("Désactivé", "Aus", "Spento", "Desactivado"),
            "Time of day":("Moment de la journée", "Tageszeit", "Momento della giornata", "Momento del día"),
            "Morning":("Matin", "Morgen", "Mattina", "Mañana"),
            "Midday":("Midi", "Mittag", "Mezzogiorno", "Mediodía"),
            "Sunset":("Coucher du soleil", "Sonnenuntergang", "Tramonto", "Puesta de sol"),
            "Night":("Nuit", "Nacht", "Notte", "Noche"),
            "FASTER":("PLUS VITE", "SCHNELLER", "PIÙ VELOCE", "MÁS RÁPIDO"),
            "Accident":("Accident", "Unfall", "Incidente", "Accidente"),
            "Restart in {seconds} s":("Redémarrage dans {seconds} s", "Neustart in {seconds} s", "Riavvio tra {seconds} s", "Reinicio en {seconds} s"),
        }
    return RollingI18n()
def draw_grade_triangle(painter,size,grade):
    painter.save()
    try:
        painter.setRenderHint(QPainter.RenderHint.Antialiasing,True)
        painter.scale(size/100.,size/100.)
        outline=(QPointF(50,4),QPointF(96,86),QPointF(4,86))
        painter.setBrush(QColor(250,249,245))
        pen=QPen(QColor(207,30,36),7.)
        pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
        painter.setPen(pen)
        from PyQt6.QtGui import QPolygonF
        painter.drawPolygon(QPolygonF(outline))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(24,25,25))
        points=((23,74),(77,74),(68,53)) if grade>0 else ((23,74),(77,74),(32,53))
        painter.drawPolygon(QPolygonF([QPointF(x,y) for x,y in points]))
        font=painter.font();font.setBold(True);font.setPixelSize(14);painter.setFont(font)
        painter.setPen(QColor(24,25,25))
        painter.drawText(QRectF(24,37,52,18),Qt.AlignmentFlag.AlignCenter,f"{abs(grade)}%")
    finally:
        painter.restore()
class SignsMixin:
    """Road signs, warnings, route indications and driving HUD notices."""
    def draw_pending_direction(self,painter,view,distance_visible=False):
        maneuver=self.city_maneuver() if self.drive_type=="city" else None
        direction=maneuver[0] if maneuver else self.pending_direction()
        if not direction:return
        label=maneuver[1] if maneuver else ""
        w=min(view.width-12.,156.)
        h=38.
        x=(view.width-w)/2
        y=self.hud_top(view)
        painter.save()
        try:
            painter.setPen(Qt.PenStyle.NoPen)
            blink=int(self.drive_clock*2.5)%2==0
            font=painter.font();font.setBold(True);font.setPixelSize(23);painter.setFont(font)
            for i,(value,arrow) in enumerate(((-1,"←"),(2,"↑"),(1,"→"))):
                active=value==direction or (direction==3 and value==2)
                rect=QRectF(x+i*w/3,y,w/3-2,h)
                painter.setBrush(QColor(13,25,40,230 if active else 145))
                painter.setPen(Qt.PenStyle.NoPen)
                painter.drawRoundedRect(rect,5.,5.)
                painter.setPen(QColor(*((80,247,132) if blink else (47,161,92)) if active else (100,110,115)))
                painter.drawText(rect,Qt.AlignmentFlag.AlignCenter,"↶" if direction==3 and value==2 else arrow)
            if label:
                font.setPixelSize(13);painter.setFont(font)
                painter.setPen(QColor(245,249,245))
                painter.drawText(QRectF(x,y+h,w,20.),Qt.AlignmentFlag.AlignCenter,label)
        finally:painter.restore()
    def sign_allowed(self,world):
        if self.mode!="rolling":
            return True
        return (not rolling_tunnel(world,120) and valley_at(world,35) is None and
                work_ahead(world,WORK_NOTICE) is None and
                not any(abs(world-site)<180 for site in self.bridge_worlds(world,180)))
    def grade_sign_allowed(self,world):
        return self.sign_allowed(world) and not (self.side<0 and any(
            site-25<world<site+EXIT_LENGTH+25
            for site in self.exit_worlds(world,EXIT_LENGTH+25)))
    def advance_grade_notice(self,before,after):
        if self.mode!="rolling" or self.service_site is not None or not 0.<=after-before<=100.:
            self.grade_notice=None
            return
        first=math.floor((before+120.)/40.)+1
        last=math.floor((after+120.)/40.)
        for index in range(first,last+1):
            grade=grade_sign_at_grid(index)
            if grade and self.grade_sign_allowed(index*40.-120.):
                self.grade_notice=(grade,index*40.)
                self.road_notices["grade"]=(grade,self.drive_clock)
        if self.grade_notice is not None:
            grade,target=self.grade_notice
            angle=math.degrees(math.atan(rolling_grade(after)))
            if after>=target and (round(abs(angle),1)==0. or angle*grade<=0.):
                self.grade_notice=None
    def grade_sign_items(self,view,reach):
        first=math.ceil((view.distance+view.near+120.)/40.)
        last=math.floor((view.distance+reach+120.)/40.)
        lateral=.65 if self.side>0 else -SHOULDER-1.
        for index in range(first,last+1):
            grade=grade_sign_at_grid(index)
            if not grade:continue
            world=index*40.-120.
            if not self.grade_sign_allowed(world):continue
            yield world-view.distance,"grade_sign",lateral,grade,index
    def draw_grade_fixture(self,painter,view,item,day,haze):
        depth,_,lateral,grade,_=item
        size=view.scale(depth)*1.6
        if size<2.:return
        foot=view.point(lateral,depth)
        top=view.point(lateral,depth,2.8)
        shade=mix(mix((85,91,95),(145,151,154),day),haze,self.depth_fog(depth))
        painter.save()
        try:
            painter.setPen(QPen(QColor(*shade),max(.65,size*.065)))
            painter.drawLine(foot,top)
            painter.translate(top.x()-size/2,top.y()-size*.84)
            draw_grade_triangle(painter,size,grade)
        finally:
            painter.restore()
    def tunnel_sign_items(self,view,reach):
        first=math.floor((view.distance+view.near)/ROLLING_ROUTE)
        last=math.floor((view.distance+reach)/ROLLING_ROUTE)
        for cycle in range(first,last+1):
            for start,end in rolling_tunnel_bounds(cycle):
                for world,kind in ((start-TUNNEL_SIGN_OFFSET,"tunnel_limit"),
                                   (end+TUNNEL_SIGN_OFFSET,"tunnel_end")):
                    depth=world-view.distance
                    if view.near<depth<reach:
                        yield depth,kind,self.side*(SHOULDER+1.1),world,0
    def works_items(self,view,reach,reverse=False):
        for site in works_sites(view.distance,reach+WORK_NOTICE+WORK_LENGTH):
            def emit(world,kind,lateral,value=0,index=0):
                d=view.distance-world if reverse else world-view.distance
                return (d,kind,lateral,value,index) if view.near<d<reach else None
            for world,kind in ((site-WORK_NOTICE,"work_warning"),
                               (site-160.,"work_merge_sign"),(site-110.,"work_limit"),(site-20.,"work_closed_sign"),
                               (site+WORK_LENGTH+12.,"work_end")):
                item=emit(world,kind,self.side*(SHOULDER+1.4),site)
                if item:yield item
            for n in range(9):
                world=site-72.+n*9.
                x=self.side*(ROAD_EDGE-(ROAD_EDGE-(MEDIAN+LANE_WIDTH+.26))*n/8)
                item=emit(world,"work_cone",x,0,n)
                if item:yield item
            for n in range(0,int(WORK_LENGTH),12):
                item=emit(site+n,"work_block",self.side*(MEDIAN+LANE_WIDTH+.32),site,n)
                if item:yield item
            for n,x in enumerate((5.5,6.6,7.7)):
                item=emit(site+2.,"work_block",self.side*x,site,n)
                if item:yield item
    def draw_work_fixture(self,painter,view,item,day,haze):
        d,kind,x,world,index=item
        fog=self.depth_fog(d)
        orange=mix(mix((155,73,28),(247,128,24),day),haze,fog)
        white=mix(mix((137,139,145),(244,241,222),day),haze,fog)
        scale=view.scale(d)
        if kind in ("work_cone","work_block"):
            size=.40 if kind=="work_block" else .32
            height=1.04 if kind=="work_block" else .85
            solid_box(painter,view,x-size-.06,x+size+.06,d,d+2*size+.12,
                      0.,.07,mix(orange,(38,40,42),.78))
            center=d+size+.06
            def ring(z):
                half=size*(1-.89*z/height)
                return (view.point(x-half,center-half,z),
                        view.point(x+half,center-half,z),
                        view.point(x+half,center+half,z),
                        view.point(x-half,center+half,z))
            for low,high,color in ((.07,height*.35,orange),
                                   (height*.35,height*.58,white),
                                   (height*.58,height,orange)):
                lower,upper=ring(low),ring(high)
                side=3 if view.point(x,d).x()>view.width/2 else 1
                end=(side+1)%4
                polygon(painter,(lower[side],lower[end],upper[end],upper[side]),mix(color,(24,27,30),.22))
                polygon(painter,(lower[0],lower[1],upper[1],upper[0]),color)
            polygon(painter,ring(height),mix(orange,white,.15))
            return
        if kind=="work_end":
            return self.draw_traffic_fixture(painter,view,(d,"tunnel_end",x,world,index),day,haze)
        painter.save()
        try:
            painter.setPen(QPen(QColor(*mix((101,107,111),haze,fog)),max(.7,scale*.11)))
            painter.drawLine(view.point(x,d),view.point(x,d,3.2))
            center=view.point(x,d,2.4)
            radius=max(.75,min(80.,scale*1.12))
            painter.setBrush(QColor(*white))
            painter.setPen(QPen(QColor(*mix((210,35,30),haze,fog)),max(.6,radius*.15)))
            if kind=="work_closed_sign":
                painter.drawEllipse(center,radius,radius)
                painter.setPen(Qt.PenStyle.NoPen)
                painter.setBrush(QColor(*mix((210,35,30),haze,fog)))
                painter.drawEllipse(center,radius*.87,radius*.87)
                painter.fillRect(QRectF(center.x()-radius*.66,center.y()-radius*.16,radius*1.32,radius*.32),QColor(*white))
                return
            if kind=="work_limit":
                painter.drawEllipse(center,radius,radius)
                label=str(int(WORK_LIMIT))
            else:
                polygon(painter,(QPointF(center.x(),center.y()-radius),
                                 QPointF(center.x()-radius,center.y()+radius*.76),
                                 QPointF(center.x()+radius,center.y()+radius*.76)),white)
                painter.setPen(QPen(QColor(*mix((210,35,30),haze,fog)),max(.6,radius*.12)))
                painter.drawLine(QPointF(center.x(),center.y()-radius),QPointF(center.x()-radius,center.y()+radius*.76))
                painter.drawLine(QPointF(center.x()-radius,center.y()+radius*.76),QPointF(center.x()+radius,center.y()+radius*.76))
                painter.drawLine(QPointF(center.x()+radius,center.y()+radius*.76),QPointF(center.x(),center.y()-radius))
                label="!" if kind=="work_warning" else ("↖" if self.side>0 else "↗")
            if radius>3.:
                font=painter.font();font.setBold(True);font.setPixelSize(max(5,round(radius*.95)))
                painter.setFont(font)
                ink=QColor(*mix((22,25,29),haze,fog))
                painter.setPen(ink)
                if kind=="work_warning" and radius>8.:
                    def p(a,b):return QPointF(center.x()+a*radius,center.y()+b*radius)
                    painter.setBrush(ink)
                    painter.drawEllipse(p(-.14,-.33),radius*.09,radius*.09)
                    painter.setPen(QPen(ink,max(.8,radius*.09)))
                    for a,b in (((-.14,-.20),(.02,.13)),((.02,.13),(-.28,.47)),
                                ((.02,.13),(.23,.44)),((-.14,-.10),(.36,.14)),
                                ((.20,-.02),(.48,.44)),((.31,.43),(.62,.43))):
                        painter.drawLine(p(*a),p(*b))
                else:
                    painter.drawText(QRectF(center.x()-radius,center.y()-radius,2*radius,2*radius),
                                     Qt.AlignmentFlag.AlignCenter,label)
                if kind=="work_warning" and radius>8.:
                    painter.setPen(ink)
                    painter.setBrush(QColor(*white))
                    painter.drawRect(QRectF(center.x()-radius,center.y()+radius,2*radius,radius*.65))
                    font.setPixelSize(max(5,int(radius*.48)));painter.setFont(font)
                    painter.drawText(QRectF(center.x()-radius,center.y()+radius,2*radius,radius*.65),
                                     Qt.AlignmentFlag.AlignCenter,"500 m")
        finally:
            painter.restore()
    @lru_cache(maxsize=256)
    def exit_notice_distance(self,site,rail_seed):
        for distance in (500,450,550,400,600):
            if self.sign_allowed(site-distance):
                return distance
        return None
    @lru_cache(maxsize=256)
    def fixed_cameras(self,cycle):
        sites=[]
        start=cycle*ROLLING_ROUTE
        for anchor in range(1600,int(ROLLING_ROUTE),8500):
            for offset in range(0,1200,80):
                world=start+anchor+offset
                if straight_remaining(world)>220. and self.sign_allowed(world) and not any(
                        a-50.<world<a+EXIT_LENGTH+50. for a in self.exit_worlds(world,50.)):
                    sites.append((world,"straight"));break
        falling=False
        for offset in range(0,int(ROLLING_ROUTE),40):
            world=start+offset
            grade=rolling_grade(world)
            if grade<-.028:falling=True
            if falling and grade>=-.008:
                falling=False
                if self.sign_allowed(world) and all(abs(world-a)>1000. for a,_ in sites) and not any(
                        a-50.<world<a+EXIT_LENGTH+50. for a in self.exit_worlds(world,50.)):
                    sites.append((world,"descent"))
        return tuple(sorted(sites))
    def speed_camera_sites(self,position,reach):
        end=position+reach
        for cycle in range(math.floor(position/ROLLING_ROUTE),math.floor(end/ROLLING_ROUTE)+1):
            for world,kind in self.fixed_cameras(cycle):
                if position<=world<=end:yield world,kind
        for site in self.exit_worlds(position-100.,reach+100.):
            world=site+EXIT_LENGTH+35.
            if position<=world<=end and self.is_service_exit(site) and self.sign_allowed(world):
                yield world,"service"
    def speed_camera_warnings(self,position,reach):
        for camera,_ in self.speed_camera_sites(position+500.,reach):
            yield camera-500.
    def draw_battery_warning(self,painter,view):
        if getattr(self,"battery_kwh",50.)>getattr(self,"battery_capacity_kwh",50.)*.05:return
        x=10.;y=8. if self.side>0 else 86.+len(self.active_road_notices())*74.
        painter.save()
        painter.setBrush(QColor(193,31,37));painter.setPen(Qt.PenStyle.NoPen)
        painter.drawRoundedRect(QRectF(x,y,48,25),4,4)
        painter.setPen(QColor(255,255,255))
        painter.drawText(QRectF(x,y,48,25),Qt.AlignmentFlag.AlignCenter,"≤5%")
        painter.restore()
    def parking_marker_geometry(self,view):
        x=view.width-54. if self.side>0 else 8.
        count=len(self.active_road_notices())
        y=8.+count*(self.road_notice_size(view)+10.)
        width=min(46.,max(1.,view.width-x-4.))
        resting=self.service_state=="pause" and not getattr(self,"awaiting_stop_choice",False)
        height=57. if resting else 29.
        return x,y,width,height,resting
    def draw_overtake(self,painter,view):
        if not self.overtake_active:return
        x,y,w,h,_=self.parking_marker_geometry(view)
        y+=h+5.
        center=x+w/2
        size=min(44.,w)
        painter.save()
        try:
            painter.setRenderHint(QPainter.RenderHint.Antialiasing,True)
            border=QPainterPath()
            border.moveTo(center,y+2.)
            border.lineTo(center-size*.47,y+size*.87)
            border.lineTo(center+size*.47,y+size*.87)
            border.closeSubpath()
            painter.setBrush(QColor(255,215,35))
            painter.setPen(QPen(QColor(210,30,40),max(2.,size*.09),Qt.PenStyle.SolidLine,Qt.PenCapStyle.RoundCap,Qt.PenJoinStyle.RoundJoin))
            painter.drawPath(border)
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(15,15,15))
            painter.drawRoundedRect(QRectF(center-size*.047,y+size*.30,size*.094,size*.32),1.2,1.2)
            painter.drawEllipse(QPointF(center,y+size*.73),size*.052,size*.052)
        finally:painter.restore()
    def draw_speed(self,painter,view):
        if self.parking_requested or self.service_site is not None:
            x,y,width,height,resting=self.parking_marker_geometry(view)
            painter.save()
            try:
                painter.setBrush(QColor(24,66,120,225));painter.setPen(Qt.PenStyle.NoPen)
                painter.drawRoundedRect(QRectF(x,y,width,height),5,5)
                painter.setPen(QColor(255,255,255))
                font=painter.font();font.setBold(True);font.setPixelSize(22);painter.setFont(font)
                painter.drawText(QRectF(x,y,width,29),Qt.AlignmentFlag.AlignCenter,"P")
                if resting:
                    font.setPixelSize(13);painter.setFont(font)
                    painter.drawText(QRectF(x,y+29,width,26),Qt.AlignmentFlag.AlignCenter,
                                     f"{max(0,math.ceil(self.service_pause))} s")
            finally:
                painter.restore()
    def active_road_notices(self):
        active=[]
        for kind in ("speed","grade"):
            item=self.road_notices.get(kind)
            if item is None:continue
            value,started=item
            age=max(0.,self.drive_clock-started)
            opacity=.74*clamp(1.-max(0.,age-3.)/.6)
            if opacity>.001:active.append((kind,value,opacity))
        return active
    def road_notice_size(self,view):
        count=max(1,len(self.active_road_notices()))
        return max(0.,min(72.,view.height*.24,(view.width-16.-10.*(count-1))/count))
    def draw_road_notices(self,painter,view):
        notices=self.active_road_notices()
        if not notices:return
        gap=10.
        count=len(notices)
        size=self.road_notice_size(view)
        if size<=0:return
        left=view.width-size-8. if self.side>0 else 8.
        top=8.
        for kind,value,opacity in notices:
            painter.save()
            try:
                painter.setOpacity(opacity)
                painter.setRenderHint(QPainter.RenderHint.Antialiasing,True)
                if kind=="speed":
                    radius=size*.45
                    center=QPointF(left+size*.5,top+size*.5)
                    painter.setBrush(QColor(250,249,245))
                    painter.setPen(QPen(QColor(207,30,36) if value is not None else QColor(68,70,72),max(2.,size*.065)))
                    painter.drawEllipse(center,radius,radius)
                    if value is not None:
                        font=painter.font();font.setBold(True);font.setPixelSize(round(size*.43));painter.setFont(font)
                        painter.setPen(QColor(24,25,25))
                        painter.drawText(QRectF(left,top,size,size),Qt.AlignmentFlag.AlignCenter,str(int(value)))
                    else:
                        painter.setPen(QPen(QColor(55,58,60),max(2.,size*.055)))
                        for i in (-.12,0.,.12):
                            painter.drawLine(QPointF(center.x()-size*.26+i*size,center.y()+size*.26+i*size),
                                             QPointF(center.x()+size*.26+i*size,center.y()-size*.26+i*size))
                else:
                    painter.translate(left,top)
                    draw_grade_triangle(painter,size,value)
            finally:painter.restore()
            top+=size+gap
