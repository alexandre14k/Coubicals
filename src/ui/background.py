from pathlib import Path
from PyQt6.QtCore import (
    QObject,QPointF,QRect,QRectF,QSizeF,Qt,pyqtSignal,
)
from PyQt6.QtGui import QColor,QImage,QPainter,QPixmap
from PyQt6.QtSvg import QSvgRenderer
from PyQt6.QtWidgets import QAbstractButton,QWidget
from dialogs import DialogsFile
from i18n import i18n_text
from log import log_warning
from session import session_get,session_set
def background_root():
    return Path(__file__).resolve().parents[2]
def background_default_path():
    return background_root() / "out" / "res" / "bg.svg"
def background_default_color():
    return "#5f5f5f"
def background_default_mode():
    return "zoomed"
def background_filters():
    return ["*.png", "*.jpeg", "*.jpg", "*.svg"]
def background_supported(path):
    return f"*{Path(path).suffix.lower()}" in background_filters()
def background_modes():
    return {
        "central": "Central",
        "zoomed": "Zoomed",
        "stretch": "Stretch",
        "scaled": "Scaled",
        "tiled": "Tiled",
    }
def background_normalize_mode(mode):
    aliases={
        "center": "central",
        "centered": "central",
        "centre": "central",
        "zoom": "zoomed",
        "fill": "zoomed",
        "stretched": "stretch",
        "scale": "scaled",
        "fit": "scaled",
        "tile": "tiled",
    }
    mode=str(mode).strip().lower()
    mode=aliases.get(mode,mode)
    if mode not in background_modes():
        return background_default_mode()
    return mode
def background_mode():
    return background_normalize_mode(session_get("background_mode"))
def background_set_mode(mode):
    session_set("background_mode",background_normalize_mode(mode))
    background_notifier().changed.emit()
def background_display_modes():
    return background_modes()
def background_display_mode():
    return background_mode()
def background_set_display_mode(mode):
    background_set_mode(mode)
def background_color():
    stored=session_get("background_color")
    if QColor.isValidColorName(stored):
        return stored
    return background_default_color()
def background_set_color(text):
    if not QColor.isValidColorName(text):
        log_warning("background", f"invalid color {text}")
        return False
    session_set("background_color",QColor(text).name())
    session_set("background", "")
    session_set("background_kind", "color")
    background_notifier().changed.emit()
    return True
def background_resolve(path):
    path=Path(path).expanduser()
    if not path.is_absolute():
        path=background_root() / path
    return path.resolve()
def background_relative(path):
    path=background_resolve(path)
    try:
        return path.relative_to(background_root()).as_posix()
    except ValueError:
        return str(path)
def background_default_candidates():
    root=background_root()
    return [
        background_default_path(),
        root / "img" / "bg.svg",
        root / "out" / "res" / "bg.png",
        root / "img" / "bg.png",
    ]
def background_candidates():
    stored=session_get("background")
    if not stored:
        if session_get("background_kind") == "color":
            return []
        return [
            path for path in background_default_candidates()
            if path.is_file()
        ]
    resolved=background_resolve(stored)
    defaults=(
        background_default_path().resolve(),
        (background_root() / "img" / "bg.svg").resolve(),
    )
    if resolved in defaults:
        paths=background_default_candidates()
    else:
        paths=[
            resolved,
            *background_default_candidates(),
        ]
    result=[]
    for path in paths:
        if path not in result and path.is_file():
            if background_supported(path):
                result.append(path)
    return result
def background_read(path):
    path=Path(path)
    if path.suffix.lower() == ".svg":
        renderer=QSvgRenderer(str(path))
        if not renderer.isValid():
            return None
        if hasattr(renderer, "setAspectRatioMode"):
            renderer.setAspectRatioMode(
                Qt.AspectRatioMode.IgnoreAspectRatio
            )
        return renderer
    image=QImage(str(path))
    return None if image.isNull() else image
def background_load():
    for path in background_candidates():
        source=background_read(path)
        if source is not None:
            return source
        log_warning(
            "background",
            "unreadable image " + background_relative(path),
        )
    return None
def background_path():
    for path in background_candidates():
        if background_read(path) is not None:
            return str(path)
    return ""
def background_source_size(source):
    if isinstance(source,(QImage,QPixmap)):
        return QSizeF(source.size())
    if isinstance(source,QSvgRenderer):
        size=QSizeF(source.defaultSize())
        if size.isEmpty():
            size=source.viewBoxF().size()
        return size
    return QSizeF()
def background_center_rect(source_size,area):
    area=QRectF(area)
    size=QSizeF(source_size)
    return QRectF(
        area.x() + (area.width() - size.width()) / 2,
        area.y() + (area.height() - size.height()) / 2,
        size.width(),
        size.height(),
    )
def background_zoom_rect(source_size,area):
    size=QSizeF(source_size)
    size.scale(
        QSizeF(area.size()),
        Qt.AspectRatioMode.KeepAspectRatioByExpanding,
    )
    return background_center_rect(size,area)
def background_scaled_rect(source_size,area):
    size=QSizeF(source_size)
    size.scale(
        QSizeF(area.size()),
        Qt.AspectRatioMode.KeepAspectRatio,
    )
    return background_center_rect(size,area)
def background_target_rect(source_size,area,mode):
    mode=background_normalize_mode(mode)
    if mode == "central":
        return background_center_rect(source_size,area)
    if mode == "stretch":
        return QRectF(area)
    if mode == "scaled":
        return background_scaled_rect(source_size,area)
    return background_zoom_rect(source_size,area)
def background_draw_source(painter,source,target):
    if isinstance(source,QImage):
        painter.drawImage(target,source)
    elif isinstance(source,QPixmap):
        painter.drawPixmap(target,source,QRectF(source.rect()))
    elif isinstance(source,QSvgRenderer):
        source.render(painter,target)
def background_tile_pixmap(source):
    if isinstance(source,QPixmap):
        return source
    if isinstance(source,QImage):
        return QPixmap.fromImage(source)
    size=background_source_size(source)
    if size.isEmpty():
        return QPixmap()
    pixmap=QPixmap(
        max(round(size.width()),1),
        max(round(size.height()),1),
    )
    pixmap.fill(Qt.GlobalColor.transparent)
    painter=QPainter(pixmap)
    try:
        background_draw_source(painter,source,QRectF(pixmap.rect()))
    finally:
        painter.end()
    return pixmap
def background_draw_tiles(painter,source,area):
    pixmap=background_tile_pixmap(source)
    if not pixmap.isNull():
        painter.drawTiledPixmap(QRectF(area),pixmap,QPointF())
def background_draw(painter,source,area,mode=None,color=None):
    area=QRectF(area)
    mode=background_normalize_mode(mode or background_mode())
    color=QColor(background_color() if color is None else color)
    painter.save()
    try:
        painter.setRenderHint(
            QPainter.RenderHint.SmoothPixmapTransform
        )
        painter.setClipRect(area,Qt.ClipOperation.IntersectClip)
        painter.fillRect(area,color)
        if source is None or area.isEmpty():
            return
        size=background_source_size(source)
        if size.isEmpty():
            return
        if mode == "tiled":
            background_draw_tiles(painter,source,area)
        else:
            target=background_target_rect(size,area,mode)
            background_draw_source(painter,source,target)
    finally:
        painter.restore()
_BACKGROUND_UNSET=object()
def background_paint(
    painter,area,source=_BACKGROUND_UNSET,mode=None,color=None
):
    if not isinstance(area,(QRect,QRectF)):
        if isinstance(source,(QRect,QRectF)):
            area,source=source,area
    if source is _BACKGROUND_UNSET:
        source=background_load()
    elif isinstance(source,(str,Path)):
        source=background_read(background_resolve(source)) if source else None
    background_draw(painter,source,area,mode,color)
def background_render(painter,source,area,mode=None):
    background_paint(painter,area,source,mode)
class BackgroundNotifier(QObject):
    changed=pyqtSignal()
def background_notifier():
    if not hasattr(background_notifier, "instance"):
        background_notifier.instance=BackgroundNotifier()
    return background_notifier.instance
def background_set(path):
    if not path:
        session_set("background", "")
        session_set("background_kind", "color")
        background_notifier().changed.emit()
        return True
    path=background_resolve(path)
    if not background_supported(path):
        return False
    if background_read(path) is None:
        log_warning(
            "background",
            "unreadable image " + background_relative(path),
        )
        return False
    session_set("background",background_relative(path))
    session_set("background_kind", "image")
    background_notifier().changed.emit()
    return True
def background_reset():
    session_set("background",background_default_path().relative_to(background_root()).as_posix())
    session_set("background_kind", "image")
    session_set("background_color",background_default_color())
    session_set("background_mode",background_default_mode())
    background_notifier().changed.emit()
def background_pick(owner):
    folder=background_root() / "out"
    if not folder.is_dir():
        folder=background_root()
    dialog=DialogsFile(
        owner,i18n_text("Background"),
        filters=background_filters(),
        folder=folder,
    )
    dialog.launch(
        lambda path:background_set(path) if path else None
    )
    return dialog
class BackgroundWidget(QWidget):
    def __init__(self,parent=None):
        super().__init__(parent)
        self.source=background_load()
        background_notifier().changed.connect(self.reload)
    def reload(self):
        self.source=background_load()
        self.update()
    def paintEvent(self,event):
        painter=QPainter(self)
        try:
            background_paint(painter,self.rect(),self.source)
        finally:
            painter.end()
class BackgroundPreview(BackgroundWidget):
    def __init__(self,parent=None):
        super().__init__(parent)
        self.setMinimumSize(240,135)
def background_settings_default_setup(module):
    page=getattr(module, "SettingsBackground",None)
    if page is None or getattr(page, "_coubicals_default_background",False):
        return
    original=page.__init__
    def init(self,*args,**kwargs):
        original(self,*args,**kwargs)
        labels={"Default",i18n_text("Default")}
        for button in self.findChildren(QAbstractButton):
            if button.text().replace("&", "").strip() not in labels:
                continue
            try:
                button.clicked.disconnect()
            except (TypeError,RuntimeError):
                pass
            button.clicked.connect(lambda checked=False:background_reset())
    page.__init__=init
    page._coubicals_default_background=True
def background_settings_setup(module=None):
    import sys
    module=module or sys.modules.get("settings")
    background_settings_default_setup(module)
    preview=getattr(module, "SettingsBackgroundPreview",None)
    if preview is None or getattr(preview, "_coubicals_safe_paint",False):
        return
    def safe_paint(self,event):
        painter=QPainter(self)
        if not painter.isActive():
            return
        try:
            candidates=background_candidates()
            key=tuple((str(path),path.stat().st_mtime_ns) for path in candidates)
            if getattr(self, "_coubicals_preview_key",None) != key:
                self._coubicals_preview_source=background_load()
                self._coubicals_preview_key=key
            source=self._coubicals_preview_source
            background_paint(painter,self.rect(),source,
                             background_mode(),background_color())
        except Exception as error:
            if getattr(self, "_coubicals_preview_error",None) != str(error):
                log_warning("background",str(error))
                self._coubicals_preview_error=str(error)
        finally:
            painter.end()
    preview.paintEvent=safe_paint
    preview._coubicals_safe_paint=True
