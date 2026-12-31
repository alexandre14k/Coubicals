import os
import runpy
import sys
from pathlib import Path
def start_rendering():
    if os.environ.get("COUBICALS_BROWSER_RENDERER",os.environ.get("CU" + "BES_BROWSER_RENDERER", "software")).strip().lower() == "gpu":
        return
    os.environ.setdefault("QT_QUICK_BACKEND", "software")
    flags=os.environ.get("QTWEBENGINE_CHROMIUM_FLAGS", "")
    requested=["--disable-gpu"]
    if sys.platform == "win32":
        os.environ.setdefault("QT_OPENGL", "software")
        requested.extend(("--disable-gpu-compositing", "--disable-gpu-rasterization"))
    for flag in requested:
        if flag not in flags.split():
            flags += " " + flag
    os.environ["QTWEBENGINE_CHROMIUM_FLAGS"]=flags.strip()
def start_multimedia():
    from init import MEDIA_HARDWARE_ACCELERATION
    if not MEDIA_HARDWARE_ACCELERATION:
        os.environ["QT_FFMPEG_DECODING_HW_DEVICE_TYPES"]= ","
        os.environ["QT_FFMPEG_ENCODING_HW_DEVICE_TYPES"]= ","
        os.environ["QT_DISABLE_HW_TEXTURES_CONVERSION"]= "1"
def start_main():
    start_rendering()
    start_multimedia()
    from log import log_configure_native,log_install_qt_handler
    log_configure_native()
    from PyQt6.QtCore import QCoreApplication,Qt
    log_install_qt_handler()
    QCoreApplication.setAttribute(Qt.ApplicationAttribute.AA_ShareOpenGLContexts)
    try:
        import PyQt6.QtWebEngineWidgets
    except (ImportError,OSError):
        pass
    runpy.run_path(str(Path(__file__).with_name("boot.py")),run_name="__main__")
if __name__ == "__main__":
    start_main()
