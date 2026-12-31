import os
import shutil
from pathlib import Path
from PyQt6.QtCore import QStandardPaths
def folders_trash_dir():
    return Path(__file__).resolve().parents[2] / "trash"
def folders_desktop_dir():
    location=QStandardPaths.StandardLocation.DesktopLocation
    text=QStandardPaths.writableLocation(location)
    path=Path(text) if text else Path.home() / "Desktop"
    path.mkdir(parents=True,exist_ok=True)
    return path
def folders_real(path):
    path=Path(os.path.abspath(path))
    return path.parent.resolve() / path.name
def folders_contains(parent,child):
    parent=Path(os.path.normcase(parent))
    child=Path(os.path.normcase(child))
    return child == parent or parent in child.parents
def folders_is_protected(path):
    trash=folders_trash_dir()
    real=folders_real(path)
    if folders_contains(real,trash):
        return True
    return real.is_dir() and os.path.samefile(real,trash.parent)
def folders_require_free(path):
    if folders_is_protected(path):
        raise PermissionError(f"protected folder: {path}")
def folders_sort_key(path):
    return (not path.is_dir(),path.name.casefold())
def folders_list(path,hidden=False):
    items=[
        item for item in Path(path).iterdir()
        if hidden or not item.name.startswith(".")
    ]
    return sorted(items,key=folders_sort_key)
def folders_unique_path(folder,name):
    target=Path(folder) / name
    stem,suffix=os.path.splitext(name)
    index=2
    while os.path.lexists(target):
        target = Path(folder) / f"{stem} ({index}){suffix}"
        index += 1
    return target
def folders_valid_name(name):
    if name in ("", ".", ".."):
        return False
    return "/" not in name and os.sep not in name
def folders_require_name(name):
    if not folders_valid_name(name):
        raise ValueError(f"invalid name: {name}")
def folders_create(folder,name):
    folders_require_name(name)
    target=folders_unique_path(folder,name)
    target.mkdir()
    return target
def folders_rename(path,name):
    folders_require_free(path)
    folders_require_name(name)
    path=Path(path)
    target=path.with_name(name)
    if os.path.lexists(target) and not os.path.samefile(path,target):
        raise FileExistsError(f"already exists: {target}")
    os.rename(path,target)
    return target
def folders_require_outside(path,folder):
    if path.is_symlink() or not path.is_dir():
        return
    if folders_contains(path.resolve(),Path(folder).resolve()):
        raise ValueError("cannot place a folder inside itself")
def folders_copy(path,folder):
    path=Path(path)
    folders_require_free(path)
    folders_require_outside(path,folder)
    target=folders_unique_path(folder,path.name)
    if path.is_dir() and not path.is_symlink():
        shutil.copytree(path,target,symlinks=True)
    else:
        shutil.copy2(path,target,follow_symlinks=False)
    return target
def folders_move(path,folder):
    path=Path(path)
    folders_require_free(path)
    folders_require_outside(path,folder)
    if path.parent.resolve() == Path(folder).resolve():
        return path
    target=folders_unique_path(folder,path.name)
    shutil.move(path,target)
    return target
def folders_delete(path):
    from trash import trash_put
    return trash_put(path)