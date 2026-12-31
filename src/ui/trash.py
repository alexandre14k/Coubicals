from pathlib import Path
from folders import (
    folders_contains,
    folders_move,
    folders_real,
    folders_require_free,
    folders_trash_dir,
)
from i18n import i18n_text
from icons import icons_get
from log import log_info,log_warning
def trash_dir():
    path=folders_trash_dir()
    path.mkdir(exist_ok=True)
    return path
def trash_label():
    return i18n_text("Trash")
def trash_icon():
    return icons_get("trash")
def trash_is_trash(path):
    return folders_real(path) == folders_real(trash_dir())
def trash_holds(path):
    return folders_contains(
        folders_real(trash_dir()),
        folders_real(path),
    )
def trash_require_deletable(path):
    if trash_holds(path):
        raise PermissionError(
            f"cannot delete from Trash: {Path(path).name}"
        )
    folders_require_free(path)
def trash_put(path):
    path=Path(path)
    trash_require_deletable(path)
    target=folders_move(path,trash_dir())
    log_info(trash_label(),path.name)
    return target
def trash_put_all(paths):
    failed=[]
    for path in paths:
        try:
            trash_put(path)
        except (OSError,ValueError) as error:
            log_warning(trash_label(),str(error))
            failed.append(path)
    return failed
def trash_drop(data):
    if not data.hasUrls():
        return False
    paths=[
        url.toLocalFile()
        for url in data.urls()
        if url.isLocalFile()
    ]
    failed=trash_put_all(paths)
    return len(failed) < len(paths)