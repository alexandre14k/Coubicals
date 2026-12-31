"""Optional synthesized vehicle and weather sound effects."""
from array import array
import math
import random
class RotaryRotor:
    """Independent rotor inertia and stereo moving-source oscillator."""
    def __init__(self,slow,fast,attack,release,radius,phase=0.):
        self.slow,self.fast=slow,fast
        self.attack,self.release=attack,release
        self.radius=radius
        self.rate=slow
        self.phase=phase
        self.memory=0.
        self.carriers=[0.,0.]
    def advance(self,power,dt):
        self.memory+=(power-self.memory)*min(1.,dt/2.5)
        extra=.28*max(0.,power-self.memory)
        target=self.slow+(self.fast-self.slow)*power+extra
        inertia=self.attack if target>self.rate else self.release
        self.rate+=(target-self.rate)*min(1.,dt/inertia)
        self.phase=(self.phase+self.rate*dt)%1.
    def sample(self,channel,frequency,dt):
        angle=math.tau*self.phase+(-.78 if channel==0 else .78)
        velocity=math.tau*self.radius*self.rate*math.sin(angle)
        depth=min(1.,self.rate/self.fast)
        gain=1.+(.10+.38*depth)*math.cos(angle)
        self.carriers[channel]=(self.carriers[channel]+frequency*343./(343.+velocity)*dt)%1.
        phase=math.tau*self.carriers[channel]
        return gain*(math.sin(phase)+.19*math.sin(2.*phase)+.065*math.sin(3.*phase))
class SoundMixer:
    def __init__(self):
        self.rng=random.Random()
        self.engine_phase=self.siren_phase=self.mod_phase=0.
        self.passing_phase=self.wheel_phase=0.
        self.drop_phase=[0.,0.]
        self.drop_envelope=[0.,0.]
        self.drop_frequency=[240.,280.]
        self.drop_wait=[0.,0.]
        self.parameters=None
        self.rpm=95.
        self.motor_load=0.
        self.passing_load=0.
        self.road_phase=0.
        self.road_from=[0.,0.]
        self.road_to=[0.,0.]
        self.rumble=[0.,0.]
        self.joint_wait=1.
        self.joint_envelope=0.
        self.joint_phase=0.
        self.rolling_gain=0.
        self.rolling_speed=0.
        self.horn=RotaryRotor(.7,6.7,.19,.36,.15)
        self.drum=RotaryRotor(.7,6.1,.60,1.65,.21,.23)
        self.rotary_gain=0.
        self.rotary_power=0.
    def render(self,frames,rate,channels,speed,tire,rain,passing,siren,doppler,
               road=True,inside=False,passing_pan=0.,siren_pan=0.,acceleration=0.,lorry=0.,passing_pitch=1.,rotary=False,rotary_acceleration=0.,tire_volume=1.,siren_kind="police"):
        result=array("h")
        target=(speed,tire,rain,passing,siren,doppler,float(inside),passing_pan,siren_pan,float(road),acceleration,lorry,passing_pitch,float(rotary),rotary_acceleration,tire_volume)
        previous=self.parameters or (speed,0.,0.,0.,0.,1.,float(inside),0.,0.,float(road),0.,0.,1.,0.,0.,tire_volume)
        ramp=max(1,min(frames,int(rate*.055)))
        step=tuple((b-a)/ramp for a,b in zip(previous,target))
        speed,tire,rain,passing,siren,doppler,cabin,passing_pan,siren_pan,road_gain,acceleration,lorry,passing_pitch,rotary_mix,rotary_acceleration,tire_volume=previous
        tau=math.tau
        decay=math.exp(-1./(rate*.012))
        rumble_filter=1.-math.exp(-tau*75./rate)
        rpm_filter=1.-math.exp(-1./(rate*.19))
        load_filter=1.-math.exp(-1./(rate*.16))
        rolling_filter=1.-math.exp(-1./(rate*.12))
        joint_decay=math.exp(-1./(rate*.08))
        dt=1./rate
        for index in range(frames):
            if index<ramp:
                speed+=step[0];tire+=step[1];rain+=step[2]
                passing+=step[3];siren+=step[4];doppler+=step[5]
                cabin+=step[6];passing_pan+=step[7];siren_pan+=step[8];road_gain+=step[9]
                acceleration+=step[10];lorry+=step[11];passing_pitch+=step[12]
                rotary_mix+=step[13];rotary_acceleration+=step[14];tire_volume+=step[15]
            motion=max(0.,min(1.,speed/100.))
            self.motor_load+=(max(0.,min(1.,acceleration/2.5))-self.motor_load)*load_filter
            rpm_target=95.+speed*2.7+self.motor_load*35.
            self.rpm+=(rpm_target-self.rpm)*rpm_filter
            self.engine_phase=(self.engine_phase+self.rpm/rate)%1.
            self.rolling_speed+=(max(0.,speed)-self.rolling_speed)*rolling_filter
            rolling=self.rolling_speed
            rolling_target=min(1.,rolling/12.)*min(1.25,.34+.66*(rolling/100.)**.65)*road_gain
            self.rolling_gain+=(rolling_target-self.rolling_gain)*rolling_filter
            self.road_phase+=(330.+rolling*3.1)/rate
            if self.road_phase>=1.:
                self.road_phase-=1.
                self.road_from[:]=self.road_to
                self.road_to[:]=(self.rng.uniform(-1.,1.),self.rng.uniform(-1.,1.))
            u=self.road_phase*self.road_phase*(3.-2.*self.road_phase)
            self.joint_wait-=motion/rate
            if self.joint_wait<=0.:
                self.joint_wait=self.rng.uniform(2.4,8.)
                self.joint_envelope=1.
                self.joint_phase=0.
            self.joint_phase=(self.joint_phase+46./rate)%1.
            self.joint_envelope*=joint_decay
            joint=math.sin(tau*self.joint_phase)*self.joint_envelope*.0015*motion*road_gain
            self.wheel_phase=(self.wheel_phase+(18.+speed*.21)/rate)%1.
            if siren>.0001:
                cadence,center,swing=(2.0,935.,325.) if siren_kind=="police" else (.80,775.,125.) if siren_kind=="ambulance" else (.43,625.,260.)
                self.mod_phase=(self.mod_phase+cadence/rate)%1.
                wave=math.sin(self.mod_phase*tau)
                modulation=math.tanh(5.*wave) if siren_kind=="ambulance" else wave
                frequency=(center+swing*modulation)*doppler
                self.siren_phase=(self.siren_phase+frequency/rate)%1.
            self.passing_load+=(passing-self.passing_load)*load_filter
            self.passing_phase=(self.passing_phase+(48.+46.*self.passing_load)*passing_pitch/rate)%1.
            phase=self.engine_phase*tau
            motor=math.sin(phase)*self.motor_load*.019*(.65+.35*cabin)
            self.rotary_power+=(max(0.,min(1.,rotary_acceleration/1.5))-self.rotary_power)*load_filter
            if rotary_mix>.0001 or self.rotary_gain>.0001:
                self.horn.advance(self.rotary_power,dt)
                self.drum.advance(self.rotary_power,dt)
            low_speed=max(0.,min(1.,speed-5.,15.-speed))
            low_speed=low_speed*low_speed*(3.-2.*low_speed)
            rotary_target=max(0.,min(1.,rotary_mix))*low_speed
            self.rotary_gain+=(rotary_target-self.rotary_gain)*rolling_filter
            motor*=1.-self.rotary_gain
            wheel=self.wheel_phase*tau
            passing_tone=math.sin(self.passing_phase*tau)*.035*lorry*self.passing_load
            siren_phase=self.siren_phase*tau
            siren_tone=(math.sin(siren_phase)+.27*math.sin(2*siren_phase)+.08*math.sin(3*siren_phase))*.052 if siren>.0001 else 0.
            values=[]
            for channel,side in enumerate((-1.,1.)):
                offset=wheel+side*.22
                suspension=math.sin(offset)*tire*.006*road_gain
                texture=self.road_from[channel]+(self.road_to[channel]-self.road_from[channel])*u
                self.rumble[channel]+=(texture-self.rumble[channel])*rumble_filter
                wheels=(self.rumble[channel]*(.028-.005*cabin)+texture*(.014-.008*cabin))*self.rolling_gain*tire_volume
                flicker=(texture*.026+self.rumble[channel]*.013)*self.passing_load*(1.-.64*cabin)*road_gain
                drops=0.
                if rain>.0001:
                    self.drop_wait[channel]-=1./rate
                    if self.drop_wait[channel]<=0.:
                        self.drop_wait[channel]=self.rng.uniform(.040,.090)/max(.18,rain)
                        self.drop_phase[channel]=0.
                        self.drop_frequency[channel]=self.rng.uniform(150.,380.)
                        self.drop_envelope[channel]=self.rng.uniform(.25,1.)
                    self.drop_phase[channel]=(self.drop_phase[channel]+self.drop_frequency[channel]/rate)%1.
                    self.drop_envelope[channel]*=decay
                    drops=math.sin(self.drop_phase[channel]*tau)*self.drop_envelope[channel]*rain*(.010-.003*cabin)
                else:
                    self.drop_envelope[channel]=0.
                    self.drop_wait[channel]=0.
                pass_gain=(1.-(.72-.22*lorry)*cabin)*max(.18,1.+side*passing_pan*.65)
                siren_gain=(1.-.42*cabin)*max(.22,1.+side*siren_pan*.65)
                rotary_tone=0.
                if self.rotary_gain>1.e-5:
                    fundamental=90.+self.rolling_speed*.62
                    drum=self.drum.sample(channel,fundamental,dt)
                    horn=self.horn.sample(channel,fundamental*2.,dt)
                    rotary_tone=(drum*.008+horn*(.007-.003*cabin))*self.rotary_gain
                value=motor+rotary_tone+wheels+suspension+flicker+joint+drops+passing_tone*pass_gain+siren_tone*siren*siren_gain
                values.append(int(max(-1.,min(1.,value))*32767))
            if channels==2:result.extend(values)
            elif channels==1:result.append((values[0]+values[1])//2)
            else:raise ValueError("Only mono or stereo PCM supported")
        self.parameters=target
        return result.tobytes()
class DriveAudio:
    def __init__(self,parent):
        self.parent=parent
        self.worker=None
        self.failed=False
        self.parameters=(0.,0.,0.,0.,0.,1.,True,False,0.,0.,0.,0.,1.,False,0.,1.,"police")
        self.quit_connected=False
    def start(self):
        if self.failed:return False
        if self.worker is not None:
            if self.worker.isRunning():return True
            self.failed=self.worker.failed
            self.worker=None
            if self.failed:return False
        try:
            from PyQt6.QtCore import QCoreApplication,QThread,Qt,QTimer
            from PyQt6.QtMultimedia import QAudioSink,QAudioFormat,QMediaDevices
        except ImportError:
            self.failed=True
            return False
        state=self
        class AudioWorker(QThread):
            def __init__(self):
                super().__init__()
                self.failed=False
            def run(self):
                sink=None
                try:
                    output=QMediaDevices.defaultAudioOutput()
                    if output.isNull():raise RuntimeError("No audio output")
                    preferred=output.preferredFormat()
                    for rate,channels in ((24000,2),(32000,2),(44100,2),(48000,2),(preferred.sampleRate(),2)):
                        fmt=QAudioFormat()
                        fmt.setSampleRate(rate);fmt.setChannelCount(channels)
                        fmt.setSampleFormat(QAudioFormat.SampleFormat.Int16)
                        if output.isFormatSupported(fmt):break
                    else:raise RuntimeError("PCM audio output unavailable")
                    mixer=SoundMixer()
                    stride=channels*2
                    sink=QAudioSink(output,fmt)
                    sink.setBufferSize(int(rate*stride*.40))
                    device=sink.start()
                    if device is None:raise RuntimeError("Cannot start audio output")
                    pending=b""
                    timer=QTimer()
                    timer.setTimerType(Qt.TimerType.PreciseTimer)
                    timer.setInterval(12)
                    def pump():
                        nonlocal pending
                        if self.isInterruptionRequested():
                            timer.stop()
                            self.quit()
                            return
                        try:
                            capacity=sink.bufferSize()
                            free=max(0,sink.bytesFree())
                            wanted=max(0,min(free,int(rate*stride*.24)-max(0,capacity-free)))
                            while wanted>=stride:
                                if not pending:
                                    frames=min(wanted//stride,max(1,int(rate*.035)))
                                    pending=mixer.render(frames,rate,channels,*state.parameters)
                                written=device.write(pending[:wanted])
                                if written<0:raise RuntimeError("Audio write failed")
                                if not written:break
                                pending=pending[written:]
                                wanted-=written
                        except (RuntimeError,TypeError,AttributeError):
                            self.failed=True
                            timer.stop()
                            self.quit()
                    pump()
                    if not self.isInterruptionRequested() and not self.failed:
                        timer.timeout.connect(pump)
                        timer.start()
                        self.exec()
                    timer.stop()
                except (RuntimeError,TypeError,AttributeError):
                    self.failed=True
                finally:
                    if sink is not None:sink.stop()
        application=QCoreApplication.instance()
        if application is not None and not self.quit_connected:
            application.aboutToQuit.connect(self.stop)
            self.quit_connected=True
        self.worker=AudioWorker()
        self.worker.start()
        return True
    def stop(self):
        worker=self.worker
        if worker is not None:
            worker.requestInterruption()
            worker.quit()
            worker.wait()
            self.failed=worker.failed
            self.worker=None
        if self.quit_connected:
            from PyQt6.QtCore import QCoreApplication
            application=QCoreApplication.instance()
            if application is not None:
                try:application.aboutToQuit.disconnect(self.stop)
                except (RuntimeError,TypeError):pass
            self.quit_connected=False
    @staticmethod
    def siren_profile(contacts):
        best=(0.,1.,0., "police")
        for contact in contacts:
            distance,relative=contact[:2]
            if abs(relative)<.05:continue
            pan=contact[2] if len(contact)>2 else 0.
            lane=contact[4] if len(contact)>4 else None
            separation=8. if lane in (2,3) else 3.6
            radial=relative*distance/math.hypot(distance,separation)
            limit=95. if radial<=0. else 65.
            if abs(distance)>=limit:continue
            fade=1.-abs(distance)/limit
            level=fade*fade*(3.-2.*fade)
            pitch=max(.76,min(1.34,343./max(1.,343.+radial)))
            if level>best[0]:best=(level,pitch,pan,contact[3] if len(contact)>3 else "police")
        return best
    @staticmethod
    def siren_detail(contacts):
        return DriveAudio.siren_profile(contacts)[:3]
    @staticmethod
    def siren_encounter(contacts):
        return DriveAudio.siren_detail(contacts)[:2]
    def highway_siren_detail(self,scene):
        if scene.drive_type!="ring" or scene.service_site is not None:
            return 0.,1.,0.
        return self.siren_detail(scene.emergency_contacts())
    def highway_siren(self,scene):
        return self.highway_siren_detail(scene)[:2]
    def update(self,scene):
        if not scene.sound_enabled or scene.awaiting_stop_choice or scene.game_over:
            self.stop();return
        try:
            speed=scene.city_speed if scene.drive_type=="city" else scene.speed
            siren,doppler,siren_pan,siren_kind=(self.siren_profile(scene.emergency_contacts())
                if scene.drive_type=="ring" and scene.service_site is None and scene.audio_emergency
                else (0.,1.,0.,"police"))
            passing=passing_pan=lorry=0.
            passing_pitch=1.
            if scene.drive_type=="ring":
                from coubicals_driving_highway import CAMERA_LANE,LANE_WIDTH
                for lane in (0,1,2,3):
                    lateral=scene.side*(1 if lane<2 else -1)*(CAMERA_LANE-(lane%2)*LANE_WIDTH)-scene.camera_lane
                    for d,v,length,_ in scene.traffic.vehicles(lane,scene.distance,scene.drive_clock,85.):
                        gap=d-scene.distance;relative=v-speed/3.6
                        fade=max(0.,1.-abs(gap)/85.)
                        level=fade*fade*(3.-2.*fade)*min(1.,abs(relative)/22.)
                        if level>passing:
                            passing=level
                            passing_pan=max(-1.,min(1.,lateral/4.))
                            lorry=1. if length>10. else 0.
                            radial=relative*gap/math.hypot(gap,max(3.6,abs(lateral)))
                            passing_pitch=max(.76,min(1.34,343./max(1.,343.+radial)))
            else:
                origin,f=scene.city.ego.pose(scene.side)
                for car in scene.city.cars:
                    if car is scene.city.ego:continue
                    p,heading=car.pose(scene.side)
                    relative=car.speed*(heading[0]*f[0]+heading[1]*f[1])-speed/3.6
                    distance=math.dist(origin,p)
                    fade=max(0.,1.-distance/45.)
                    level=fade*fade*(3.-2.*fade)*min(1.,abs(relative)/15.)
                    if level>passing:
                        passing=level
                        lateral=(p[0]-origin[0])*f[1]-(p[1]-origin[1])*f[0]
                        passing_pan=max(-1.,min(1.,lateral/4.))
                        lorry=1. if car.kind in ("truck","bus","fire","delivery") else 0.
                        along=(p[0]-origin[0])*f[0]+(p[1]-origin[1])*f[1]
                        radial=relative*along/max(3.6,distance)
                        passing_pitch=max(.76,min(1.34,343./max(1.,343.+radial)))
            rain=scene.rain_level/3. if scene.rain and scene.audio_rain else 0.
            inside=scene.audio_mode=="inside"
            self.parameters=(speed,scene.tire_load if scene.audio_road else 0.,rain,
                             passing if scene.audio_road else 0.,
                             siren if scene.audio_emergency else 0.,doppler,
                             scene.audio_road,inside,passing_pan,siren_pan,
                             getattr(scene,"drive_acceleration",0.) if scene.audio_acceleration else 0.,lorry,passing_pitch,
                             scene.audio_rotary,getattr(scene,"drive_acceleration",0.),
                             {"low":.45,"medium":1.,"high":1.6}.get(getattr(scene,"audio_tire_volume","medium"),1.),siren_kind)
            self.start()
        except (RuntimeError,TypeError,AttributeError):
            self.stop();self.failed=True
