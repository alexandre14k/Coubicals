from PyQt6.QtCore import QObject,QTimer
from PyQt6.QtWidgets import QLayout,QMainWindow,QSizePolicy,QVBoxLayout,QWidget
from about import about_name
from log import log_logger,log_subscribe,log_unsubscribe
from tail import TailQueue
class CoreWindow(QMainWindow):
    MIN_WIDTH=730
    MIN_HEIGHT=360
    def __init__(self):
        super().__init__()
        self.setWindowTitle(about_name())
        self.setMinimumSize(self.MIN_WIDTH,self.MIN_HEIGHT)
        self.workspace=QWidget()
        self.workspace.setSizePolicy(QSizePolicy.Policy.Ignored,QSizePolicy.Policy.Ignored)
        self.stack=QVBoxLayout(self.workspace)
        self.stack.setSizeConstraint(QLayout.SizeConstraint.SetNoConstraint)
        self.stack.setContentsMargins(0,0,0,0)
        self.stack.setSpacing(0)
        self.desktop=QWidget()
        self.stack.addWidget(self.desktop,1)
        self.setCentralWidget(self.workspace)
        self.resize(self.MIN_WIDTH,self.MIN_HEIGHT)
    def show_initial(self):
        self.setMinimumSize(self.MIN_WIDTH,self.MIN_HEIGHT)
        self.resize(self.MIN_WIDTH,self.MIN_HEIGHT)
        self.showNormal()
    def set_desktop(self,widget):
        self.stack.replaceWidget(self.desktop,widget)
        self.stack.setStretchFactor(widget,1)
        self.desktop.hide()
        self.desktop.deleteLater()
        self.desktop=widget
    def add_panel(self,widget):
        self.stack.addWidget(widget,0)
class CoreController(QObject):
    def __init__(self,application):
        super().__init__(application)
        self.application=application
        self.window=CoreWindow()
        self.queue=TailQueue()
        self.handlers={}
        self.standby=None
        self.window_pin=None
        self.session_choice=None
        self.timer=QTimer(self)
        self.timer.timeout.connect(self.dispatch_pending)
    def register(self,topic,handler):
        self.handlers.setdefault(topic,[]).append(handler)
    def post(self,topic,payload=None):
        self.queue.post(topic,payload)
    def dispatch_pending(self):
        for message in self.queue.drain():
            self.dispatch(message)
    def dispatch(self,message):
        for handler in list(self.handlers.get(message.topic,[])):
            self.call_handler(handler,message)
    def call_handler(self,handler,message):
        try:
            handler(message.payload)
        except Exception:
            log_logger().exception(
                "handler failed for %s",message.topic
            )
    def forward_log(self,level,title,message):
        self.post("notification",(level,title,message))
    def request_exit(self):
        from PyQt6 import sip
        from ui.standby import SessionChoice
        if self.session_choice is not None and not sip.isdeleted(self.session_choice):
            self.session_choice.boundary.raise_()
            return
        self.session_choice=SessionChoice(
            self.window,lambda:self.post("quit"),
            lambda:self.standby.pause_system("manual pause"))
        self.session_choice.finished.connect(self.clear_session_choice)
        self.session_choice.present()
    def clear_session_choice(self,result):
        self.session_choice=None
    def quit(self,payload=None):
        self.application.quit()
    def start(self):
        self.register("quit",self.quit)
        log_subscribe(self.forward_log)
        self.application.aboutToQuit.connect(self.stop)
        self.timer.start(50)
        from ui.standby import StandbyController
        self.standby=StandbyController(self.application,self.window)
        from ui.windowpin import WindowPinFilter
        self.window_pin=WindowPinFilter(self.application,self.window)
        from ui.fileactions import fileactions_setup
        fileactions_setup()
    def stop(self):
        if self.window_pin is not None:
            self.window_pin.stop()
        if self.standby is not None:
            self.standby.stop()
        self.timer.stop()
        log_unsubscribe(self.forward_log)
def core_instance():
    return getattr(core_instance, "controller",None)
def core_start(application):
    controller=CoreController(application)
    core_instance.controller=controller
    controller.start()
    return controller.window
