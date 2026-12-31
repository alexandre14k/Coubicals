from PyQt6.QtCore import QPoint,QRect,Qt
from PyQt6.QtWidgets import QApplication
from animations import animations_wrap
from document import DocumentWindow
from taskbar import taskbar_instance
from windows import WindowsFrame,WindowsManager,WindowsTitleBar
MAGNET_DISTANCE=12
def windowmodes_state(frame):
    return getattr(frame, "thunder_fullscreen",None)
def windowmodes_layout(host):
    central=host.centralWidget()
    if central is not None and central.layout() is not None:
        central.layout().activate()
def windowmodes_enter(frame):
    taskbar=taskbar_instance()
    if taskbar is None or windowmodes_state(frame):
        return
    host=frame.window()
    if taskbar.window() is not host:
        return
    frame.set_shaded(False)
    frame.thunder_fullscreen={
        "geometry":QRect(frame.geometry()),
        "normal_geometry":QRect(frame.normal_geometry),
        "maximized":frame.maximized,
        "taskbar_hidden":taskbar.isHidden(),
    }
    frame.maximized=True
    taskbar.hide()
    windowmodes_layout(host)
    frame.fill_parent()
    frame.raise_()
def windowmodes_leave(frame):
    state=windowmodes_state(frame)
    if state is None:
        return
    frame.thunder_fullscreen=None
    taskbar=taskbar_instance()
    frame.maximized=state["maximized"]
    frame.normal_geometry=state["normal_geometry"]
    if taskbar is not None:
        taskbar.setHidden(state["taskbar_hidden"])
    windowmodes_layout(frame.window())
    if frame.maximized:
        frame.fill_parent()
    else:
        frame.setGeometry(state["geometry"])
def windowmodes_document_toggle(original,frame):
    if windowmodes_state(frame):
        windowmodes_leave(frame)
    else:
        windowmodes_enter(frame)
def windowmodes_document_enter(original,frame,host):
    windowmodes_enter(frame)
def windowmodes_document_leave(original,frame,host):
    windowmodes_leave(frame)
def windowmodes_maximize(original,frame):
    if windowmodes_state(frame):
        windowmodes_leave(frame)
        return
    original(frame)
def windowmodes_shade(original,frame,shaded):
    if shaded and windowmodes_state(frame):
        windowmodes_leave(frame)
    original(frame,shaded)
def windowmodes_minimize(original,manager,frame):
    windowmodes_leave(frame)
    original(manager,frame)
def windowmodes_remove(original,manager,frame):
    windowmodes_leave(frame)
    original(manager,frame)
def windowmodes_activate(original,manager,frame):
    previous=manager.active
    if previous is not None and previous is not frame:
        windowmodes_leave(previous)
    return original(manager,frame)
def windowmodes_magnetic_geometry(x,y,width,height,others,
                                 distance=MAGNET_DISTANCE):
    right,bottom=x + width,y + height
    x_options,y_options=[],[]
    def candidate(options,delta,priority):
        if abs(delta) <= distance:
            options.append((abs(delta),priority,delta))
    for ox,oy,ow,oh in others:
        other_right,other_bottom=ox + ow,oy + oh
        horizontal_overlap=min(right,other_right) - max(x,ox)
        vertical_overlap=min(bottom,other_bottom) - max(y,oy)
        horizontal_join=(other_right - x,ox - right)
        vertical_join=(other_bottom - y,oy - bottom)
        if vertical_overlap >= 0:
            for delta in horizontal_join:
                candidate(x_options,delta,0)
        if horizontal_overlap >= 0:
            for delta in vertical_join:
                candidate(y_options,delta,0)
        if (min(abs(d) for d in horizontal_join) <= distance
                and vertical_overlap >= -distance):
            for delta in (oy - y,other_bottom - bottom,*vertical_join):
                candidate(y_options,delta,1)
        if (min(abs(d) for d in vertical_join) <= distance
                and horizontal_overlap >= -distance):
            for delta in (ox - x,other_right - right,*horizontal_join):
                candidate(x_options,delta,1)
    dx=min(x_options)[2] if x_options else 0
    dy=min(y_options)[2] if y_options else 0
    return x + dx,y + dy
def windowmodes_magnet(frame):
    manager=frame.manager
    parent=frame.parentWidget()
    if manager is None or parent is None or frame.maximized or windowmodes_state(frame):
        return
    others=[]
    for other in list(manager.windows):
        if (other is frame or other.isHidden() or other.maximized
                or other.parentWidget() is not parent or windowmodes_state(other)):
            continue
        rect=other.geometry()
        others.append((rect.x(),rect.y(),rect.width(),rect.height()))
    x,y=windowmodes_magnetic_geometry(
        frame.x(),frame.y(),frame.width(),frame.height(),others)
    frame.move_inside(QPoint(x,y))
def windowmodes_title_press(original,titlebar,event):
    original(titlebar,event)
    if event.button() != Qt.MouseButton.LeftButton:
        return
    frame=titlebar.frame
    point=event.globalPosition().toPoint()
    local=frame.mapFromGlobal(point)
    titlebar.drag_start=point
    titlebar.drag_ratio=min(
        max(local.x() / max(frame.width(),1),0.0),
        1.0,
    )
    titlebar.drag_height=min(max(local.y(),0),30)
    titlebar.drag_snap=False
def windowmodes_drag_started(titlebar,point):
    start=getattr(titlebar, "drag_start",point)
    if start is None:
        return False
    distance=(point - start).manhattanLength()
    return distance >= QApplication.startDragDistance()
def windowmodes_restore_drag(titlebar,point):
    frame=titlebar.frame
    if windowmodes_state(frame):
        windowmodes_leave(frame)
    if frame.maximized:
        frame.toggle_maximize()
    parent=frame.parentWidget()
    anchor=round(frame.width() * titlebar.drag_ratio)
    offset=QPoint(anchor,titlebar.drag_height)
    frame.move_inside(parent.mapFromGlobal(point) - offset)
    titlebar.grab_offset=point - frame.pos()
def windowmodes_title_move(original,titlebar,event):
    if titlebar.grab_offset is None:
        return
    if not event.buttons() & Qt.MouseButton.LeftButton:
        return
    frame=titlebar.frame
    parent=frame.parentWidget()
    if parent is None:
        return
    point=event.globalPosition().toPoint()
    if not windowmodes_drag_started(titlebar,point):
        return
    local=parent.mapFromGlobal(point)
    edge=titlebar.drag_height + 12
    if frame.maximized:
        if local.y() <= edge:
            return
        windowmodes_restore_drag(titlebar,point)
        local=parent.mapFromGlobal(point)
    original(titlebar,event)
    titlebar.drag_snap=(
        frame.y() == 0
        and local.y() <= titlebar.drag_height + 6
        and not frame.maximized
    )
    if not titlebar.drag_snap:
        windowmodes_magnet(frame)
def windowmodes_title_release(original,titlebar,event):
    snap=(
        event.button() == Qt.MouseButton.LeftButton
        and getattr(titlebar, "drag_snap",False)
    )
    original(titlebar,event)
    titlebar.drag_snap=False
    titlebar.drag_start=None
    if snap and not titlebar.frame.maximized:
        titlebar.frame.toggle_maximize()
def windowmodes_setup():
    for owner,name,hook in (
        (DocumentWindow, "toggle_fullscreen",
         windowmodes_document_toggle),
        (DocumentWindow, "enter_fullscreen",
         windowmodes_document_enter),
        (DocumentWindow, "leave_fullscreen",
         windowmodes_document_leave),
        (WindowsFrame, "toggle_maximize",
         windowmodes_maximize),
        (WindowsFrame, "set_shaded",
         windowmodes_shade),
        (WindowsManager, "minimize",
         windowmodes_minimize),
        (WindowsManager, "remove",
         windowmodes_remove),
        (WindowsManager, "activate",
         windowmodes_activate),
        (WindowsTitleBar, "mousePressEvent",
         windowmodes_title_press),
        (WindowsTitleBar, "mouseMoveEvent",
         windowmodes_title_move),
        (WindowsTitleBar, "mouseReleaseEvent",
         windowmodes_title_release),
    ):
        animations_wrap(owner,name,hook)
