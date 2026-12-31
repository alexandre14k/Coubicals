import os
import xml.etree.ElementTree as ElementTree
from pathlib import Path
from about import about_name
from init import UI_FONT_FAMILY,UI_FONT_SIZE,CONSOLE_FONT_FAMILY,CONSOLE_FONT_SIZE
from log import log_warning
def session_dir():
    return Path.home() / ".config" / about_name().lower()
def session_profile_path():
    return session_dir() / "profile.xml"
def session_legacy_path():
    return Path.home() / ".config" / "thunder" / "profile.xml"
def session_fixed_family():
    return CONSOLE_FONT_FAMILY
def session_defaults():
    return {
        "culture": "en",
        "theme": "dark",
        "background": "img/bg.svg",
        "background_color": "#5f5f5f",
        "background_mode": "zoomed",
        "ui_font_family":UI_FONT_FAMILY,
        "ui_font_size":str(UI_FONT_SIZE),
        "fixed_font_family":session_fixed_family(),
        "fixed_font_size":str(CONSOLE_FONT_SIZE),
        "cursor_style": "default",
        "cursor_size": "24",
        "icon_size": "48",
        "desktop_positions": "{}",
        "ide_editor_style": "Contrast Dark",
        "ide_terminal_style": "Standard Dark",
    }
def session_parse(path=None):
    if path is None:
        path=session_profile_path()
    root=ElementTree.parse(path).getroot()
    return {item.get("key"):item.text or "" for item in root.findall("item")
            if item.get("key")}
def session_backup_broken():
    source=session_profile_path()
    destination=source.with_suffix(".xml.bak")
    os.replace(source,destination)
    log_warning("session", "invalid profile moved to profile.xml.bak")
def session_migrate():
    current=session_profile_path()
    if current.exists() or (session_dir() / ".profile-migrated").exists():
        return
    candidates=(Path.home() / ".config" / ("cu" + "bes") / "profile.xml",
                  session_legacy_path())
    previous=next((path for path in candidates if path.is_file()),None)
    if previous is None:
        return
    try:
        stored=session_parse(previous)
    except (OSError,ElementTree.ParseError):
        log_warning("session", "previous profile cannot be migrated")
        return
    values=session_defaults()
    if not stored.get("background"):
        if not stored.get("background_color"):
            stored["background"]= "img/bg.svg"
    normalized=stored.get("background", "").replace("\\", "/")
    if (normalized.casefold().endswith(("/thunder/img/bg.svg", "/thunder/out/res/bg.svg",
                                       "/cu" + "bes/img/bg.svg", "/cu" + "bes/out/res/bg.svg",
                                       "/coubicals/img/bg.svg", "/coubicals/out/res/bg.svg"))
            or normalized == "out/res/bg.svg"):
        stored["background"]= "img/bg.svg"
    values.update(stored)
    session_save(values)
def session_load():
    values=session_defaults()
    if not session_profile_path().exists():
        return values
    try:
        values.update(session_parse())
    except ElementTree.ParseError:
        session_backup_broken()
    except OSError:
        log_warning("session", "profile cannot be read")
    return values
def session_save(values):
    session_dir().mkdir(parents=True,exist_ok=True)
    root=ElementTree.Element("profile")
    for key,value in sorted(values.items()):
        item=ElementTree.SubElement(root, "item",key=key)
        item.text=str(value)
    temporary=session_profile_path().with_suffix(".xml.tmp")
    ElementTree.ElementTree(root).write(temporary,encoding="utf-8",xml_declaration=True)
    os.replace(temporary,session_profile_path())
def session_setup():
    session_migrate()
    values=session_load()
    session_save(values)
    (session_dir() / ".profile-migrated").touch(exist_ok=True)
    return values
def session_get(key):
    return session_load().get(key, "")
def session_set(key,value):
    values=session_load()
    values[key]=str(value)
    session_save(values)
