"""Driving simulator: autonomous driving with interactive events."""
import importlib.util
import math
import sys
import time
from pathlib import Path
from PyQt6.QtCore import QEvent,QTimer,Qt
from PyQt6.QtGui import QActionGroup,QColor,QImage,QKeySequence,QPainter,QShortcut
from PyQt6.QtWidgets import QCheckBox,QColorDialog,QDialogButtonBox,QGridLayout,QLabel,QMenu,QToolButton,QWidget
from dialogs import DialogsBase
from i18n import i18n_app,i18n_subscribe,i18n_unsubscribe
from windows import WindowsFrame,windows_manager
tr=i18n_app("game/driving")
def driving_engine():
    key= "coubicals_driving_engine"
    if key not in sys.modules:
        path=Path(__file__).with_name("driving") / "engine.py"
        spec=importlib.util.spec_from_file_location(key,path)
        module=importlib.util.module_from_spec(spec)
        sys.modules[key]=module
        try:
            spec.loader.exec_module(module)
        except Exception:
            sys.modules.pop(key,None)
            raise
    return sys.modules[key]
class ParkingChoice(DialogsBase):
    def __init__(self,owner,initial):
        fined=owner.scene.ticket=="fine"
        self.initial=initial or fined
        super().__init__(owner,tr("Speeding fine" if fined else "Recharge station"),cancel=False)
        text=QLabel(tr("Fine: €100 — resume when ready." if fined else "Ready to resume the drive?" if initial else "Rest for 20 seconds before resuming the drive."))
        text.setWordWrap(True)
        self.content.addWidget(text)
        self.recharge=QCheckBox(tr("Recharge the battery"))
        self.recharge.setChecked(owner.scene.battery_kwh < owner.scene.battery_capacity_kwh*.12)
        self.content.addWidget(self.recharge)
        self.content.addWidget(QLabel(f"{tr('Battery')}: {owner.scene.battery_kwh:.1f} / {owner.scene.battery_capacity_kwh:.0f} kWh"))
    def build_buttons(self,cancel):
        buttons=super().build_buttons(cancel)
        buttons.button(QDialogButtonBox.StandardButton.Ok).setText(tr("Resume drive" if self.initial else "Rest"))
        return buttons
    def value(self):
        return self.recharge.isChecked()
try:
    from PyQt6.QtOpenGLWidgets import QOpenGLWidget
except ImportError:
    QOpenGLWidget=None
if QOpenGLWidget is not None:
    class DrivingGLSurface(QOpenGLWidget):
        def __init__(self,surface):
            super().__init__(surface)
            self.surface=surface
            self.frame=None
            self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents,True)
            self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        def paintGL(self):
            w,h=self.width(),self.height()
            if w<=0 or h<=0:return
            if self.frame is None or self.frame.width()!=w or self.frame.height()!=h:
                self.frame=QImage(w,h,QImage.Format.Format_RGB32)
            if self.frame.isNull():
                QTimer.singleShot(0,lambda:self.surface.check_graphics_context(self,True))
                return
            self.surface.paint_frame(self.frame)
            painter=QPainter(self)
            if not painter.isActive():
                QTimer.singleShot(0,lambda:self.surface.check_graphics_context(self,True))
                return
            try:painter.drawImage(0,0,self.frame)
            finally:painter.end()
class DrivingSurface(QWidget):
    def __init__(self,owner):
        super().__init__(owner)
        self.owner=owner
        self._gl_surface=None
        self._gl_failed=False
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setMinimumSize(250,140)
        self.look_point=None
        self.drive_look_point=None
        self.setMouseTracking(True)
        self.walk_commands={
            Qt.Key.Key_Up:"up",Qt.Key.Key_Down:"down",
            Qt.Key.Key_Left:"left",Qt.Key.Key_Right:"right",
            Qt.Key.Key_W:"w",Qt.Key.Key_S:"s",
            Qt.Key.Key_A:"a",Qt.Key.Key_D:"d",Qt.Key.Key_Shift:"shift",
        }
        self.commands={
            Qt.Key.Key_Q:lambda:self.owner.steer(0),
            Qt.Key.Key_X:self.owner.toggle_scenario,
            Qt.Key.Key_Left:lambda:self.owner.steer(-1),
            Qt.Key.Key_Right:lambda:self.owner.steer(1),
            Qt.Key.Key_A:lambda:self.owner.steer(-1),
            Qt.Key.Key_D:lambda:self.owner.steer(1),
            Qt.Key.Key_U:lambda:self.owner.steer(2) if self.owner.scene.drive_type=="city" else None,
            Qt.Key.Key_Space:self.owner.toggle_faster,
            Qt.Key.Key_Escape:self.owner.toggle_running,
            Qt.Key.Key_W:lambda:self.owner.set_faster(True),
            Qt.Key.Key_Up:lambda:self.owner.set_faster(True),
            Qt.Key.Key_S:lambda:self.owner.set_faster(False),
            Qt.Key.Key_Down:lambda:self.owner.set_faster(False),
            Qt.Key.Key_L:self.owner.toggle_lights,
            Qt.Key.Key_K:self.owner.toggle_wipers,
            Qt.Key.Key_V:self.owner.cycle_view,
            Qt.Key.Key_P:self.owner.service_stop,
        }
    def set_hardware_acceleration(self,enabled):
        if enabled and self._gl_surface is None and QOpenGLWidget is not None:
            try:
                surface=DrivingGLSurface(self)
                self._gl_surface=surface
                self._gl_failed=False
                surface.setGeometry(self.rect())
                surface.show();surface.raise_();surface.update()
                QTimer.singleShot(400,lambda:self.check_graphics_context(surface))
            except (RuntimeError,ImportError):
                self.set_hardware_acceleration(False)
                self._gl_failed=True
        elif not enabled and self._gl_surface is not None:
            surface,self._gl_surface=self._gl_surface,None
            surface.hide();surface.deleteLater()
        self.update()
    def check_graphics_context(self,surface,paint_failed=False):
        if surface is not self._gl_surface:return
        try:
            if not self.isVisible():return
            if paint_failed or not surface.isValid():
                self.set_hardware_acceleration(False)
                self._gl_failed=True
        except RuntimeError:return
    def resizeEvent(self,event):
        super().resizeEvent(event)
        if self._gl_surface is not None:self._gl_surface.setGeometry(self.rect())
    def update(self,*args):
        surface=getattr(self,"_gl_surface",None)
        if surface is not None:surface.update()
        else:super().update(*args)
    def event(self,event):
        if event.type() == QEvent.Type.ShortcutOverride and not event.modifiers() & (
                Qt.KeyboardModifier.ControlModifier | Qt.KeyboardModifier.AltModifier |
                Qt.KeyboardModifier.MetaModifier):
            if event.key() in self.commands:
                event.accept()
                return True
        return super().event(event)
    def keyPressEvent(self,event):
        if self.owner._system_paused is not None:
            event.accept()
            return
        key=event.key()
        if event.modifiers() & (Qt.KeyboardModifier.ControlModifier |
                                Qt.KeyboardModifier.AltModifier | Qt.KeyboardModifier.MetaModifier):
            return super().keyPressEvent(event)
        if self.owner.scene.game_over and (key in self.commands or key in self.walk_commands):
            if key in self.walk_commands and not event.isAutoRepeat():
                self.owner.scene.set_walk_key(self.walk_commands[key],True)
                if event.modifiers() & Qt.KeyboardModifier.ShiftModifier:
                    self.owner.scene.set_walk_key("shift",True)
                if not self.owner.running:self.owner.set_running(True)
            elif key==Qt.Key.Key_Escape and not event.isAutoRepeat():
                self.owner.scene.stop_walking()
                self.owner.toggle_running()
            event.accept()
            return
        if key in self.commands:
            if not event.isAutoRepeat():
                self.commands[key]()
                self.owner.refresh_status()
                self.update()
        else:
            return super().keyPressEvent(event)
        event.accept()
    def keyReleaseEvent(self,event):
        if event.key()==Qt.Key.Key_Shift and not self.owner.scene.game_over:
            self.owner.scene.reset_drive_look()
            self.drive_look_point=None
            self.update()
            event.accept()
            return
        if event.key() in self.commands or (self.owner.scene.game_over and event.key() in self.walk_commands):
            if self.owner.scene.game_over and event.key() in self.walk_commands and not event.isAutoRepeat():
                self.owner.scene.set_walk_key(self.walk_commands[event.key()],False)
            event.accept()
        else:
            super().keyReleaseEvent(event)
    def showEvent(self,event):
        super().showEvent(event)
        surface=self._gl_surface
        if surface is not None:QTimer.singleShot(400,lambda:self.check_graphics_context(surface))
        self.owner.resume_surface()
    def focusOutEvent(self,event):
        self.owner.scene.stop_walking()
        self.owner.scene.reset_drive_look()
        self.drive_look_point=None
        self.look_point=None
        super().focusOutEvent(event)
    def hideEvent(self,event):
        self.owner.scene.stop_walking()
        self.owner.scene.reset_drive_look()
        self.drive_look_point=None
        self.look_point=None
        self.owner.suspend_surface()
        super().hideEvent(event)
    def mousePressEvent(self,event):
        if self.owner._system_paused is not None:
            event.accept()
            return
        self.setFocus()
        if event.button()==Qt.MouseButton.RightButton and self.owner.scene.game_over:
            self.look_point=event.position()
            event.accept()
            return
        if event.button() == Qt.MouseButton.LeftButton:
            pos=event.position()
            self.owner.scene.inspect(pos.x(),pos.y(),self.width(),self.height())
            self.update()
        super().mousePressEvent(event)
    def mouseMoveEvent(self,event):
        if self.owner._system_paused is not None:
            event.accept()
            return
        point=event.position()
        previous=self.drive_look_point
        self.drive_look_point=point
        if not self.owner.scene.game_over:
            if event.modifiers() & Qt.KeyboardModifier.ShiftModifier:
                if previous is not None:
                    delta=point-previous
                    self.owner.scene.look_driving(delta.x(),delta.y())
                    self.update()
                event.accept()
                return
            self.owner.scene.reset_drive_look()
        if self.look_point is not None and self.owner.scene.game_over and event.buttons() & Qt.MouseButton.RightButton:
            point=event.position()
            delta=point-self.look_point
            self.look_point=point
            self.owner.scene.look_pedestrian(delta.x(),delta.y())
            self.update()
            event.accept()
            return
        self.look_point=None
        super().mouseMoveEvent(event)
    def mouseReleaseEvent(self,event):
        if event.button()==Qt.MouseButton.RightButton and self.look_point is not None:
            self.look_point=None
            event.accept()
            return
        super().mouseReleaseEvent(event)
    def leaveEvent(self,event):
        self.drive_look_point=None
        self.owner.scene.reset_drive_look()
        self.update()
        super().leaveEvent(event)
    def contextMenuEvent(self,event):
        event.accept()
    def paintEvent(self,event):
        if self._gl_surface is None:self.paint_frame(self)
    def paint_frame(self,device):
        start=time.perf_counter()
        painter=QPainter(device)
        if not painter.isActive():return
        try:
            painter.fillRect(self.rect(),QColor(20,24,30))
            self.owner.scene.draw(painter,self.width(),self.height())
        finally:
            painter.end()
        self.owner.pace_frame(time.perf_counter()-start)
class DrivingWindow(WindowsFrame):
    icon_name= "computer"
    _coubicals_i18n_route= "game/driving"
    def __init__(self):
        super().__init__(tr("Driving simulator"))
        self.engine=driving_engine()
        self.scene=self.engine.Driving()
        self.drive_audio=self.engine.game_module("audio").DriveAudio(self)
        self.running=False
        self._system_paused=None
        self.live=True
        self.parking_dialog=None
        self.last_frame=time.monotonic()
        self.surface=DrivingSurface(self)
        self.timer=QTimer(self)
        self.timer.setTimerType(Qt.TimerType.PreciseTimer)
        self.timer.setInterval(16)
        self._paint_cost=0.
        self._paint_frames=0
        self.timer.timeout.connect(self.tick)
        self.parking_timer=QTimer(self)
        self.parking_timer.setInterval(100)
        self.parking_timer.timeout.connect(self.animate_parking)
        self.set_work(self.surface)
        self.setFocusProxy(self.surface)
        self.resize(960,600)
        self.start_action=self.add_action("File", "Begin drive",self.toggle_running)
        self.add_action("File", "New drive",self.new_drive)
        for name,direction,keys in (("Steer left",-1,("Left","A")),("Steer right",1,("Right","D"))):
            action=self.add_action("Edit",name,lambda d=direction:self.steer(d))
            action.setShortcuts([])
            action.setShortcutContext(Qt.ShortcutContext.WidgetWithChildrenShortcut)
            action.setAutoRepeat(False)
        self.add_action("Edit", "Toggle faster mode",self.toggle_faster)
        self.add_action("Edit", "Request service stop",self.service_stop)
        self.add_action("Edit", "Exit to city / ring road",self.city_exit).setShortcut(QKeySequence("Ctrl+E"))
        self.add_action("File", "Exit",self.close_window)
        self.add_action("View", "Simple view",lambda:self.change_view("simple"))
        self.add_action("View", "Cockpit",lambda:self.change_view("cockpit"))
        self.add_action("View", "3D rear view",lambda:self.change_view("chase"))
        self.add_action("Help", "Driving controls",self.help_controls)
        self.options=self.menus["Edit"].addMenu(tr("Driving options"))
        self.options.aboutToShow.connect(self.refresh_options)
        self.option_buttons={}
        for category in self.option_categories():
            button=QToolButton(self.tool_bar)
            button.setText(tr(category))
            button.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            button.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
            menu=QMenu(button)
            menu.aboutToShow.connect(lambda m=menu,c=category:self.refresh_category(m,c))
            button.setMenu(menu)
            self.tool_bar.addWidget(button)
            self.option_buttons[category]=button
        self.color_action=self.tool_bar.addAction(tr("Car color"),self.choose_car_color)
        parking=QShortcut(QKeySequence("Ctrl+P"),self.surface)
        parking.setContext(Qt.ShortcutContext.WidgetWithChildrenShortcut)
        parking.activated.connect(self.service_stop)
        self.closed.connect(self.shutdown)
        i18n_subscribe(self.refresh_translation)
        self.set_running(False)
    def refresh_translation(self):
        self.set_title(tr("Driving simulator"))
        self.options.setTitle(tr("Driving options"))
        self.color_action.setText(tr("Car color"))
        for category,button in self.option_buttons.items():button.setText(tr(category))
        self.start_action.setText(tr("Pause drive" if self.running else "Resume drive"))
        self.start_action.setEnabled(not self.scene.game_over)
        self.refresh_status()
        self.surface.update()
    def set_running(self,value):
        if not getattr(self, "live",False) or self._system_paused is not None:
            return
        if value and self.scene.awaiting_stop_choice:
            self.ask_parking()
            return
        self.running=bool(value)
        if self.running:
            self.resume_surface()
            self.surface.setFocus()
        else:
            self.suspend_surface()
        self.refresh_translation()
        self.surface.update()
    def resume_surface(self):
        if not getattr(self,"live",False) or self._system_paused is not None or not hasattr(self,"timer"):
            return
        if self.scene.awaiting_stop_choice:
            if self.surface.isVisible():
                if hasattr(self,"parking_timer"):self.parking_timer.start()
                if self.parking_dialog is None:QTimer.singleShot(0,self.ask_parking)
            return
        if hasattr(self,"parking_timer") and not self.scene.awaiting_stop_choice:self.parking_timer.stop()
        if getattr(self,"running",False) and self.surface.isVisible() and not self.timer.isActive():
            self.last_frame=time.monotonic()
            self.timer.start()
    def suspend_surface(self):
        if hasattr(self,"timer"):
            self.timer.stop()
        if hasattr(self,"drive_audio"):self.drive_audio.stop()
    def animate_parking(self):
        if not self.live or self._system_paused is not None or not self.surface.isVisible() or not self.scene.awaiting_stop_choice:
            self.parking_timer.stop()
            return
        self.scene.service_animation+=.1
        self.surface.update()
    def ask_parking(self):
        if not self.live or self._system_paused is not None or self.parking_dialog is not None or not self.surface.isVisible() or not self.scene.awaiting_stop_choice:
            return
        self.set_running(False)
        self.parking_timer.start()
        dialog=ParkingChoice(self,self.scene.initial_parking)
        self.parking_dialog=dialog
        def chosen(value):
            self.parking_dialog=None
            if self.live and self._system_paused is None and value is not None:
                self.scene.choose_stop(value)
                self.set_running(True)
        dialog.launch(chosen)
    def steer(self,direction):
        if self._system_paused is not None or self.parking_dialog is not None or self.scene.game_over:
            return
        self.scene.steer(direction)
        self.surface.setFocus()
        self.refresh_status()
        self.surface.update()
    def toggle_running(self):
        self.set_running(not self.running)
    def toggle_faster(self):
        self.set_faster(not self.scene.overtake_active)
    def set_faster(self,value):
        if self._system_paused is not None:return
        self.scene.set_overtake(value)
        self.refresh_status()
        self.surface.update()
    def set_active(self,active):
        super().set_active(active)
        if active and getattr(self,"_system_paused",None) is None and hasattr(self,"surface"):
            self.surface.setFocus()
    def pace_frame(self,cost):
        if not hasattr(self,"timer") or not self.timer.isActive():
            return
        self._paint_cost=cost if not self._paint_frames else .9*self._paint_cost+.1*cost
        self._paint_frames += 1
        if self._paint_frames%12:
            return
        budget=self._paint_cost*1000
        desired=16 if budget<=11 else 25 if budget<=18 else 33 if budget<=26 else 40
        current=self.timer.interval()
        if desired<current and budget>desired*.62:
            return
        if desired!=current:
            self.timer.setInterval(desired)
    def system_suspend(self):
        if not self.live or self._system_paused is not None:
            return
        self._system_paused=self.running
        self.running=False
        self.suspend_surface()
        self.parking_timer.stop()
        self.scene.stop_walking()
        self.scene.reset_drive_look()
        self.surface.look_point=self.surface.drive_look_point=None
        self.refresh_translation()
        self.surface.update()
    def system_continue(self):
        previous,self._system_paused=self._system_paused,None
        if previous is None or not self.live:
            return
        self.last_frame=time.monotonic()
        self._audio_update_at=0.
        self.running=previous and not self.scene.awaiting_stop_choice
        self.resume_surface()
        self.refresh_translation()
        self.surface.update()
    def shutdown(self):
        if not self.live:
            return
        self._system_paused=None
        self.set_running(False)
        self.live=False
        self.parking_timer.stop()
        i18n_unsubscribe(self.refresh_translation)
    def tick(self):
        now=time.monotonic()
        elapsed=min(1.,max(0.,now-self.last_frame))
        self.last_frame=now
        if not self.running or self._system_paused is not None:
            return
        while elapsed > 1e-6 and not self.scene.awaiting_stop_choice:
            step=min(elapsed,.06)
            self.scene.advance_game(step)
            elapsed -= step
        if self.scene.walk_complete:
            self.reset_scene()
            return
        if self.scene.awaiting_stop_choice:
            self.set_running(False)
            self.ask_parking()
        if self.running and now-getattr(self,"_audio_update_at",0.)>=.065:
            self._audio_update_at=now
            self.drive_audio.update(self.scene)
        self.refresh_status()
        self.surface.update()
    def refresh_status(self):
        scene=self.scene
        distance=scene.odometer/1000.
        battery=scene.battery_kwh
        status=tr("Auto drive") if self.running else tr("Paused — Escape to resume")
        if scene.awaiting_stop_choice:
            status=tr("Parked — resume when ready")
        elif self.running:
            if scene.overtake_active:
                status=tr("Fast mode")
            if scene.drive_type=="ring":
                if scene.manual_lane is not None:
                    left=(scene.manual_lane==1 and scene.side==1 or scene.manual_lane==0 and scene.side==-1)
                    status=tr("Left lane requested" if left else "Right lane requested")+" — "+tr("Waiting for a safe lane change")
                elif scene.changing:
                    status=tr("Changing lane")
            else:
                car=scene.city.ego
                intent=car.next_intent if car.next_intent is not None else car.intent
                if intent is not None:
                    status=tr({-1:"Left turn requested",1:"Right turn requested",0:"Straight ahead (city)",2:"Turn around (city)"}[intent])
        if scene.drive_type=="city" and not scene.game_over:
            wait=getattr(scene,"city_exit_wait",0.)
            if wait>0.:status=f"{tr('Exit to ring road')} — {math.ceil(wait)} s"
            elif scene.city.ego.exit_edge is not None:status=tr("Exit to ring road")
        if scene.game_over:
            self.status_bar.showMessage(f"{tr('Game over — pedestrian')}  |  {tr('↑↓ Walk · ←→ Turn · Shift: run')}  |  {tr('Town hall')}: {scene.walk_remaining():.0f} m  |  {tr('Balance')}: €0")
            return
        if scene.busted_remaining:
            status=f"{tr('Busted')} — {math.ceil(scene.busted_remaining)} s"
        elif scene.ticket:
            status=tr({"detected":"Police detected speeding","escort":"Follow police to parking","fine":"Fine: €100 — resume when ready."}[scene.ticket])
            if scene.ticket=="escort":
                status+=f" · {tr('Speeding fine')}: −€100"
        elif scene.camera_notice_until>scene.drive_clock:
            status=f"{tr('Speeding fine')}: −€100"
        if scene.service_state=="pause" and scene.recharge_selected and not scene.awaiting_stop_choice:
            status=f"{tr('Recharging')} — {math.ceil(scene.service_pause)} s"
        speed=scene.city_speed if scene.drive_type=='city' else scene.speed
        grade=0. if scene.drive_type=='city' else self.engine.drive.rolling_grade(scene.distance)*100.
        if abs(grade)<.05:grade=0.
        remaining=(self.engine.drive.ROLLING_ROUTE-scene.lap_distance)/1000.
        speed_label=f'{speed/1.609344 if scene.speed_unit=="mph" else speed:.0f} {scene.speed_unit}'
        if scene.drive_type=="ring" and getattr(scene,"ring_exit_requested",False):
            wait=getattr(scene,"ring_exit_wait",0.)
            status=tr("Exit to city")+(f" — {math.ceil(wait)} s" if wait else "")
        self.status_bar.showMessage(f"{status} | {tr('Speed')}: {speed_label} | {tr('Slope')}: {grade:+.1f}% | {tr('Battery')}: {battery:.1f} kWh ({battery/scene.battery_capacity_kwh:.0%}) | {tr('Next lap')}: {remaining:.1f} km | {tr('Laps')}: {scene.laps} | €{scene.balance} (+€{scene.lap_reward}) | {tr('Limit')}: {scene.posted_limit():.0f} km/h")
    def new_drive(self):
        self.reset_scene()
    def reset_scene(self,side=None):
        if self.parking_dialog is not None:
            return
        old=self.scene
        self.set_running(False)
        new=self.engine.Driving(old.side if side is None else side,scenario=old.scenario)
        for setter,value in (
            (new.set_season,old.season),
            (new.set_render_mode,old.render_mode),(new.set_city_detail,old.city_detail),
            (new.set_speed_unit,old.speed_unit),(new.set_car_color,old.car_color),
            (new.set_cloud_cover,old.cloud_cover),(new.set_fog,old.fog_enabled),
            (new.set_wind,old.wind_enabled),(new.set_wind_direction,old.wind_direction),
            (new.set_rain,old.rain),(new.set_wipers,old.wipers),
            (new.set_birds,old.birds_enabled),(new.set_balloons,old.balloons_enabled),
            (new.set_traffic_density,old.traffic.density),
            (new.set_middle_separator,old.middle_separator),
            (new.set_reduced_visibility,old.reduced_visibility),
        ):
            setter(value)
        new.headlights=old.headlights
        new.snow_override=old.snow_override
        new.rain_level,new.snow_level=old.rain_level,old.snow_level
        new.tire_effect,new.sound_enabled=old.tire_effect,old.sound_enabled
        new.set_fog_level(old.fog_level)
        for attr in ('mirror_mode','light_intensity','audio_emergency','audio_road','audio_rain','audio_mode','audio_acceleration','audio_rotary','audio_tire_volume'):
            setattr(new,attr,getattr(old,attr))
        self.scene=new
        self.refresh_translation()
        self.surface.update()
        self.ask_parking()
    def choose_car_color(self):
        dialog=DialogsBase(self,tr("Car color"))
        picker=QColorDialog(QColor(*self.scene.car_color),dialog)
        picker.setOption(QColorDialog.ColorDialogOption.DontUseNativeDialog,True)
        picker.setOption(QColorDialog.ColorDialogOption.NoButtons,True)
        picker.setWindowFlags(Qt.WindowType.Widget)
        dialog.content.addWidget(picker)
        def chosen(accepted):
            if accepted:
                color=picker.currentColor()
                self.scene.set_car_color((color.red(),color.green(),color.blue()))
                self.surface.update()
        dialog.launch(chosen)
    def change_view(self,value):
        if self.scene.game_over:return
        self.scene.set_view_mode(value)
        self.surface.update()
    def cycle_view(self):
        options=("cockpit", "chase", "simple")
        self.change_view(options[(options.index(self.scene.view_mode)+1)%3])
    def toggle_lights(self):
        choices=(None,False,"side","low","high")
        current=self.scene.headlights
        if current is True:current="low"
        self.scene.headlights=choices[(choices.index(current)+1)%len(choices)]
        self.surface.update()
    def toggle_wipers(self):
        self.scene.set_wipers(not self.scene.wipers)
        self.surface.update()
    def city_exit(self):
        if self.scene.request_city_exit():
            if not self.running:self.set_running(True)
            self.refresh_status()
            self.surface.update()
    def service_stop(self):
        if self.scene.game_over:return
        self.scene.request_parking()
        self.surface.update()
    def change_option(self,setter,value):
        setter(value)
        self.refresh_status()
        self.surface.update()
    def change_scenario(self,value):
        if self.scene.game_over or self.scene.awaiting_stop_choice or self.parking_dialog is not None or self.scene.ticket:
            return
        self.scene.set_drive_type(value)
    def toggle_scenario(self):
        self.change_scenario('city' if self.scene.drive_type=='ring' else 'ring')
        self.refresh_status()
        self.surface.update()
    def change_side(self,value):
        if value != self.scene.side:
            self.reset_scene(value)
    def refresh_options(self):
        self.options.clear()
        self.fill_options(self.options)
    @staticmethod
    def option_categories():
        return {
            "Scenario":{"Scenario type","Driving side (new drive)","Universe","Time of day"},
            "Display":{"First-person view","Rendering","City detail distance","Speed unit","Reduced forward visibility","Side mirrors"},
            "Weather":{"Wind direction","Cloud cover","Rain intensity","Snow intensity","Fog","Wind","Windscreen wipers"},
            "Traffic":{"Headlights","Light intensity","Birds","Balloons","Middle separator","Density"},
            "Effects":{"Sound effects","Suspension effects","Hardware acceleration (OpenGL)"},
            "Steering":set(),
        }
    def refresh_category(self,menu,category):
        menu.clear()
        self.fill_options(menu,category)
    def fill_options(self,menu,category=None):
        if category is None:
            for name in self.option_categories():
                self.fill_options(menu.addMenu(tr(name)),name)
            return
        selected=self.option_categories()[category]
        scene=self.scene
        if category=='Steering':
            menu.addAction(tr('Go left'),lambda:self.steer(-1))
            menu.addAction(tr('Go right'),lambda:self.steer(1))
            action=menu.addAction(tr('Overtake'),scene.request_overtake)
            action.setEnabled(not scene.overtake_active)
            for name,checked,callback in (('Fast mode',scene.overtake_active,self.set_faster),('Parking mode',scene.parking_requested,lambda checked:scene.toggle_parking())):
                action=menu.addAction(tr(name));action.setCheckable(True);action.setChecked(checked);action.toggled.connect(callback)
            return
        label=self.engine.drive.rolling_translator()
        for title,options,current,setter in (
            ("Scenario type",(("Ring road", "ring"),("City driving", "city")),scene.drive_type,self.change_scenario),
            ("Driving side (new drive)",(("Right side driving",1),("Left side driving",-1)),scene.side,self.change_side),
            ("Universe",(("Spring / Summer", "summer"),("Autumn", "autumn"),("Winter", "winter"),("Desert", "desert")),scene.season,scene.set_season),
            ("Time of day",tuple((v,k) for k,v in self.engine.drive.ROLLING_LABELS.items()),scene.scenario,scene.set_scenario),
            ("First-person view",(("Simple view", "simple"),("Cockpit", "cockpit"),("3D rear view", "chase")),scene.view_mode,scene.set_view_mode),
            ("Rendering",(("Content", "content"),("Wireframe", "wireframe")),scene.render_mode,scene.set_render_mode),
            ("City detail distance",(("Low", "low"),("Medium", "medium"),("High", "high"),("Far", "far")),scene.city_detail,scene.set_city_detail),
            ("Speed unit",(("km/h", "km/h"),("mph", "mph")),scene.speed_unit,scene.set_speed_unit),
            ("Wind direction",(("Left", "left"),("Right", "right"),("Front", "front")),scene.wind_direction,scene.set_wind_direction),
            ("Cloud cover",(("None", "none"),("Partial", "partial"),("Dense", "dense"),("Full", "full")),scene.cloud_cover,scene.set_cloud_cover),
            ("Density",(("Low", "low"),("Medium", "medium"),("High", "high")),scene.traffic.density,scene.set_traffic_density),
            ("Rain intensity",(("Off",0),("Low",1),("Medium",2),("High",3)),scene.rain_level if scene.rain else 0,scene.set_rain_level),
            ("Snow intensity",(("Off",0),("Low",1),("Medium",2),("High",3)),scene.snow_level if scene.snow_enabled else 0,scene.set_snow_level),
            ("Fog",(("Off",0),("Low",1),("Medium",2),("High",3)),scene.fog_level,scene.set_fog_level),
            ("Side mirrors",(("Automatic","auto"),("Off","off"),("Left","left"),("Right","right"),("Both","both")),scene.mirror_mode,lambda v:setattr(scene,"mirror_mode",v)),
            ("Light intensity",(("Low","low"),("Medium","medium"),("High","high")),scene.light_intensity,lambda v:setattr(scene,"light_intensity",v)),
            ("Headlights",(("Automatic",None),("Off",False),("Side lights", "side"),("Low beam", "low"),("High beam", "high")),scene.headlights,lambda v:setattr(scene, "headlights",v)),
        ):
            if title not in selected:continue
            if title == "City detail distance" and scene.drive_type != "city":
                continue
            submenu=menu.addMenu(tr(title) if title in ("Driving side (new drive)","Density","Side mirrors","Light intensity") else label(title))
            group=QActionGroup(submenu)
            group.setExclusive(True)
            for name,value in options:
                action=submenu.addAction(tr(name) if name in ("Side mirrors","Light intensity","Suspension effects") else label(name))
                action.setCheckable(True)
                action.setChecked(value == current)
                group.addAction(action)
                action.triggered.connect(lambda checked=False,s=setter,v=value:self.change_option(s,v))
        for name,checked,setter in (
            ("Wind",scene.wind_enabled,scene.set_wind),
            ("Suspension effects",scene.tire_effect,scene.set_tire_effect),
            ("Windscreen wipers",scene.wipers,scene.set_wipers),
            ("Birds",scene.birds_enabled,scene.set_birds),("Balloons",scene.balloons_enabled,scene.set_balloons),
            ("Middle separator",scene.middle_separator,scene.set_middle_separator),
            ("Reduced forward visibility",scene.reduced_visibility,scene.set_reduced_visibility),
        ):
            if name not in selected:continue
            action=menu.addAction(tr(name) if name in ("Side mirrors","Light intensity","Suspension effects") else label(name))
            action.setCheckable(True)
            action.setChecked(checked)
            action.triggered.connect(lambda checked,s=setter:self.change_option(s,checked))
        if "Hardware acceleration (OpenGL)" in selected:
            action=menu.addAction(tr("Hardware acceleration (OpenGL)"))
            action.setCheckable(True)
            action.setChecked(self.surface._gl_surface is not None)
            action.setEnabled(QOpenGLWidget is not None)
            action.setToolTip(tr("OpenGL unavailable; software rendering active") if self.surface._gl_failed else tr("GPU presentation; software scene rendering"))
            action.toggled.connect(self.surface.set_hardware_acceleration)
        if 'Sound effects' in selected:
            sound=menu.addMenu(tr('Sound effects'))
            profiles=QActionGroup(sound)
            profiles.setExclusive(True)
            for title,mode in (("Inside the car","inside"),("Outside the car","outside")):
                action=sound.addAction(tr(title))
                action.setCheckable(True);action.setChecked(scene.audio_mode==mode)
                profiles.addAction(action)
                action.triggered.connect(lambda checked=False,v=mode:setattr(scene,"audio_mode",v))
            volume=sound.addMenu(tr("Tyre volume"))
            volumes=QActionGroup(volume);volumes.setExclusive(True)
            for title,level in (("Low","low"),("Medium","medium"),("High","high")):
                action=volume.addAction(tr(title))
                action.setCheckable(True);action.setChecked(scene.audio_tire_volume==level)
                volumes.addAction(action)
                action.triggered.connect(lambda checked=False,v=level:setattr(scene,"audio_tire_volume",v))
            sound.addSeparator()
            for name,attr in (('Enabled','sound_enabled'),('Emergency vehicles','audio_emergency'),('Road and passing vehicles','audio_road'),('Electric acceleration','audio_acceleration'),('Rotary organ effect','audio_rotary'),('Rain','audio_rain')):
                action=sound.addAction(tr(name));action.setCheckable(True);action.setChecked(getattr(scene,attr));action.toggled.connect(lambda checked,a=attr:setattr(scene,a,checked))
        if scene.drive_type == "ring" and "Request service stop" in selected:
            menu.addAction(tr("Request service stop"),self.service_stop)
    def help_controls(self):
        dialog=DialogsBase(self,tr("Driving controls"),cancel=False)
        grid=QGridLayout()
        grid.setHorizontalSpacing(18)
        for row,(key,label) in enumerate((
            ("↑ / W", "Fast mode"),("↓ / S", "Normal speed"),
            ("← / A, → / D", "Choose lane or turn"),
            ("Q", "Straight ahead / Cancel lane request"),("X", "Switch city / ring road"),("U", "Turn around (city)"),
            ("Space", "Toggle faster mode"),("Esc", "Begin or pause drive"),("V", "Change camera"),
            ("L", "Toggle headlights"),("K", "Toggle wipers"),
            ("P / Ctrl+P", "Request service stop"),
            ("Ctrl+E", "Exit to ring road"),
            ("↑ ↓ / W S", "Pedestrian movement"),
            ("← → / A D", "Pedestrian turn"),
            ("Shift", "Pedestrian run"),
            ("Right mouse drag", "Pedestrian look"),
            ("Shift + mouse", "Look around while driving"),
        )):
            shortcut=QLabel(key)
            font=shortcut.font();font.setBold(True);shortcut.setFont(font)
            desc=QLabel(tr(label));desc.setWordWrap(True)
            grid.addWidget(shortcut,row,0)
            grid.addWidget(desc,row,1)
        grid.setColumnStretch(1,1)
        dialog.content.addLayout(grid)
        dialog.launch()
    def show_about(self):
        from ui.appabout import appabout_show
        appabout_show(self, "game/driving")
def driving_launch(path=None):
    return windows_manager().open(DrivingWindow())
