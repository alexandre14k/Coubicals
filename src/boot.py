import importlib.util
import sys
from pathlib import Path
from PyQt6.QtWidgets import QApplication
def boot_source():
    return Path(__file__).resolve().parent
def boot_extend_path():
    source=boot_source()
    apps=["image", "internet", "media", "office", "utility"]
    folders = ["ui"] + [f"ui/app/{name}" for name in apps]
    folders.extend([
        "ui/app/utility/texteditor",
        "ui/app/image/viewer",
        "ui/windows",
    ])
    sys.path.extend(str(source / folder) for folder in folders)
def boot_load_helper(name,relative):
    path=boot_source() / relative
    spec=importlib.util.spec_from_file_location(name,path)
    if spec is None or spec.loader is None:
        raise ImportError(f"cannot load helper: {name}")
    module=importlib.util.module_from_spec(spec)
    sys.modules[name]=module
    try:
        spec.loader.exec_module(module)
    except Exception:
        sys.modules.pop(name,None)
        raise
    return module
def boot_load_helpers():
    entries=[
        (
            "texteditor_tabs",
            "ui/app/utility/texteditor/tabs.py",
        ),
        (
            "viewer_crop",
            "ui/app/image/viewer/crop.py",
        ),
        (
            "viewer_tabs",
            "ui/app/image/viewer/tabs.py",
        ),
        (
            "windows_modes",
            "ui/windows/modes.py",
        ),
    ]
    for name,relative in entries:
        boot_load_helper(name,relative)
boot_extend_path()
boot_load_helpers()
from about import about_name,about_version
from agenda import agenda_setup
from animations import animations_setup
from core import core_start
from desktop import desktop_setup
from fileicons import fileicons_setup
from fonts import fonts_apply
from i18n import i18n_setup
from keyboard import keyboard_setup
from log import log_error,log_info
from mouse import mouse_apply,mouse_setup
from notifications import notifications_setup
from refinements import (
    RefinementsStyle,
    refinements_battery,
    refinements_os_icon,
    refinements_setup,
)
from session import session_setup
from taskbar import taskbar_setup
from tasklist import tasklist_setup
from tasktray import tasktray_setup
from themes import themes_apply
from windows_modes import windowmodes_setup
def boot_report_exception(kind,error,trace):
    log_error("crash", f"{kind.__name__}: {error}")
    sys.__excepthook__(kind,error,trace)
def boot_create_application():
    application=QApplication(sys.argv)
    application.setApplicationName(about_name())
    application.setApplicationVersion(about_version())
    application.setStyle("Fusion")
    refinements_os_icon(application)
    application.setStyle(RefinementsStyle("Fusion"))
    return application
def boot_setup():
    animations_setup()
    fileicons_setup()
    refinements_setup()
    windowmodes_setup()
    i18n_setup()
    themes_apply()
    fonts_apply()
    mouse_setup()
def boot_setup_desktop(window):
    desktop_setup(window)
    taskbar=taskbar_setup(window)
    tasklist_setup(taskbar)
    keyboard_setup(taskbar)
    notifications_setup(window)
    tray=tasktray_setup(taskbar)
    agenda_setup(taskbar)
    refinements_battery(taskbar,tray)
    mouse_apply(window)
def boot_main():
    sys.excepthook=boot_report_exception
    session_setup()
    application=boot_create_application()
    boot_setup()
    window=core_start(application)
    window.setWindowIcon(application.windowIcon())
    boot_setup_desktop(window)
    window.show_initial()
    log_info("boot", f"{about_name()} {about_version()} started")
    return application.exec()
if __name__ == "__main__":
    sys.exit(boot_main())
