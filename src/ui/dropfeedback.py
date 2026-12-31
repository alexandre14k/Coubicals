from pathlib import Path
from PyQt6.QtGui import QColor,QPen
from folders import folders_require_free
from themes import themes_accent
def drop_paths(data):
    if not data.hasUrls():
        return []
    urls=data.urls()
    if not urls or any(not url.isLocalFile() for url in urls):
        return []
    return [Path(url.toLocalFile()) for url in urls]
def drop_folder_valid(folder,paths):
    if folder is None or not paths:
        return False
    try:
        folder=Path(folder)
        if not folder.is_dir():
            return False
        target=folder.resolve()
        for path in paths:
            folders_require_free(path)
            if not path.exists() and not path.is_symlink():
                return False
            source=path.resolve()
            if source == target or source in target.parents:
                return False
    except (OSError,RuntimeError,ValueError):
        return False
    return True
def drop_paint(painter,rect):
    if rect.isEmpty():
        return
    accent=QColor(themes_accent())
    fill=QColor(accent)
    fill.setAlpha(36)
    painter.save()
    try:
        painter.setPen(QPen(accent,1))
        painter.setBrush(fill)
        painter.drawRect(rect.adjusted(0,0,-1,-1))
    finally:
        painter.restore()
