from dialogs import dialogs_exec,dialogs_warning
import sys
import importlib.util
from pathlib import Path
from datetime import datetime
from PyQt6.QtCore import QTimer
from PyQt6.QtGui import QCursor,QGuiApplication
from PyQt6.QtWidgets import QApplication,QMessageBox
from core import core_instance
from folders import folders_desktop_dir
from i18n import i18n_app
from log import log_info,log_warning
i18n_text=i18n_app('utility/screenshot')
def screenshot_overlay_class():
    name= "screenshot_overlay"
    if name not in sys.modules:
        path=Path(__file__).resolve().parent / "screenshot" / "overlay.py"
        spec=importlib.util.spec_from_file_location(name,path)
        module=importlib.util.module_from_spec(spec)
        sys.modules[name]=module
        try:
            spec.loader.exec_module(module)
        except Exception:
            sys.modules.pop(name,None)
            raise
    return sys.modules[name].ScreenshotOverlay
def screenshot_parent():
    controller=core_instance()
    return controller.window if controller is not None else None
def screenshot_filename():
    return datetime.now().strftime("shot-%d%m%Y-%H%M%S.png")
def screenshot_save(image,filename):
    folder=Path(folders_desktop_dir())
    destination=folder / filename
    try:
        folder.mkdir(parents=True,exist_ok=True)
        if destination.exists():
            log_warning("screenshot", "destination already exists")
            return False
        if not image.save(str(destination), "PNG"):
            raise OSError("cannot save PNG")
        log_info("screenshot",filename)
        return True
    except OSError as error:
        log_warning("screenshot",str(error))
        return False
def screenshot_copy(image):
    QApplication.clipboard().setImage(image)
    log_info("screenshot", "copied to clipboard")
def screenshot_dialog(image,filename):
    box=QMessageBox(screenshot_parent())
    box.setWindowTitle(i18n_text("Screenshot"))
    box.setText(f"{image.width()} × {image.height()} px")
    box.setInformativeText(i18n_text("Save or copy screenshot?"))
    save_button=box.addButton(
        i18n_text("Save to desktop"),
        QMessageBox.ButtonRole.AcceptRole,
    )
    copy_button=box.addButton(
        i18n_text("Copy to clipboard"),
        QMessageBox.ButtonRole.ActionRole,
    )
    about_button=box.addButton(i18n_text("About"),QMessageBox.ButtonRole.HelpRole)
    box.addButton(QMessageBox.StandardButton.Cancel)
    box.setDefaultButton(save_button)
    dialogs_exec(box)
    clicked=box.clickedButton()
    if clicked == save_button:
        if not screenshot_save(image,filename):
            dialogs_warning(
                screenshot_parent(),
                i18n_text("Screenshot"),
                i18n_text("Cannot save screenshot"),
            )
    elif clicked == copy_button:
        screenshot_copy(image)
    elif clicked == about_button:
        from ui.appabout import appabout_show
        appabout_show(screenshot_parent(), "utility/screenshot")
        QTimer.singleShot(0,lambda:screenshot_dialog(image,filename))
def screenshot_finished(image):
    if image is None:
        return
    filename=screenshot_filename()
    QTimer.singleShot(
        0,lambda:screenshot_dialog(image,filename),
    )
def screenshot_clear(*args):
    screenshot_launch.overlay=None
def screenshot_start(cursor=None):
    screenshot_launch.pending=False
    from ui.cursor.capture import cursor_capture_sample,cursor_capture_paint
    cursor=cursor if cursor is not None else cursor_capture_sample()
    screen=QGuiApplication.screenAt(cursor[0])
    if screen is None:
        screen=QGuiApplication.primaryScreen()
    if screen is None:
        log_warning("screenshot", "screen unavailable")
        return
    snapshot=screen.grabWindow(0)
    if snapshot.isNull():
        log_warning("screenshot", "screen capture unavailable")
        dialogs_warning(
            screenshot_parent(),
            i18n_text("Screenshot"),
            i18n_text("Screen capture unavailable"),
        )
        return
    cursor_capture_paint(snapshot,screen.geometry(),cursor)
    overlay=screenshot_overlay_class()(screen,snapshot)
    screenshot_launch.overlay=overlay
    overlay.finished.connect(screenshot_finished)
    overlay.destroyed.connect(screenshot_clear)
    overlay.launch()
def screenshot_launch(path=None):
    if getattr(screenshot_launch, "pending",False):
        return
    if getattr(screenshot_launch, "overlay",None):
        return
    screenshot_launch.pending=True
    from ui.cursor.capture import cursor_capture_sample
    cursor=cursor_capture_sample()
    QTimer.singleShot(150,lambda:screenshot_start(cursor))
