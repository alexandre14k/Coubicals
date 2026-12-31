import importlib.util
import logging
import os
import sys
from datetime import datetime
from pathlib import Path
from about import about_name
from init import LOG_ENABLED,LOG_FFMPEG_INFO,LOG_QT_FFMPEG_DISCONNECT
def log_configure_native():
    if LOG_FFMPEG_INFO:
        os.environ["QT_FFMPEG_DEBUG"]= "1"
    else:
        os.environ.pop("QT_FFMPEG_DEBUG",None)
    rules=os.environ.get("QT_LOGGING_RULES", "").replace("\n", ";")
    switch= "true" if LOG_ENABLED and LOG_FFMPEG_INFO else "false"
    extra = [f"{category}.{level}={switch}"
             for category in ("qt.multimedia.ffmpeg", "qt.multimedia.ffmpeg.*")
             for level in ("debug", "info")]
    os.environ["QT_LOGGING_RULES"]= ";".join(
        [rule.strip() for rule in rules.split(";") if rule.strip()] + extra)
    if not LOG_ENABLED:
        logging.disable(logging.CRITICAL)
def log_ignore_qt_message(message):
    prefix= "QObject::disconnect: wildcard call disconnects from destroyed signal of QFFmpeg::"
    return not LOG_QT_FFMPEG_DISCONNECT and message.startswith(prefix)
def log_install_qt_handler():
    from PyQt6 import QtCore
    qInstallMessageHandler=QtCore.qInstallMessageHandler
    qFormatLogMessage=getattr(QtCore, "qFormatLogMessage",None)
    if hasattr(log_install_qt_handler, "handler"):
        return
    def handler(kind,context,message):
        if not LOG_ENABLED or log_ignore_qt_message(message):
            return
        previous=log_install_qt_handler.previous
        if previous is not None:
            previous(kind,context,message)
        else:
            formatted=(qFormatLogMessage(kind,context,message)
                         if qFormatLogMessage else message)
            sys.stderr.write(formatted + "\n")
            sys.stderr.flush()
    log_install_qt_handler.previous=None
    log_install_qt_handler.handler=handler
    log_install_qt_handler.previous=qInstallMessageHandler(handler)
def log_load_paths():
    path=Path(__file__).resolve().parent.parent / "opt" / "paths.py"
    spec=importlib.util.spec_from_file_location("_coubicals_log_paths",path)
    module=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.paths_text
log_paths_text=log_load_paths()
class LogRelativeFormatter(logging.Formatter):
    def format(self,record):
        return log_paths_text(super().format(record))
def log_listeners():
    if not hasattr(log_listeners, "items"):
        log_listeners.items=[]
    return log_listeners.items
def log_subscribe(callback):
    if callback not in log_listeners():
        log_listeners().append(callback)
def log_unsubscribe(callback):
    if callback in log_listeners():
        log_listeners().remove(callback)
def log_logger():
    logger=logging.getLogger(about_name().lower())
    if not logger.handlers:
        handler=logging.StreamHandler(sys.stderr)
        handler.setFormatter(LogRelativeFormatter(
            "%(asctime)s %(levelname)s %(message)s"
        ))
        logger.addHandler(handler)
        logger.setLevel(logging.INFO)
        logger.propagate=False
    return logger
def log_publish(level,title,message):
    title=log_paths_text(title)
    message=log_paths_text(message)
    for callback in list(log_listeners()):
        try:
            callback(level,title,message)
        except Exception:
            log_logger().exception("log listener failed")
def log_event(level,title,message):
    if (
        level == logging.INFO
        and title == "boot"
        and str(message).strip().endswith("started")
    ):
        title= "session"
        message=datetime.now().strftime("started at %H:%M")
        log_logger().log(level, "%s %s",title,message)
    else:
        log_logger().log(level, "%s: %s",title,message)
    log_publish(level,title,message)
def log_info(title,message):
    log_event(logging.INFO,title,message)
def log_warning(title,message):
    log_event(logging.WARNING,title,message)
def log_error(title,message):
    log_event(logging.ERROR,title,message)
