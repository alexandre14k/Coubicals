import codecs
import re
from pathlib import Path
from PyQt6.QtGui import QImageReader
from folders import folders_unique_path,folders_require_name
from log import log_warning
def files_openers():
    if not hasattr(files_openers, "items"):
        files_openers.items={}
    return files_openers.items
def files_register(kind,opener):
    files_openers()[kind]=opener
def files_image_suffixes():
    formats=QImageReader.supportedImageFormats()
    names={bytes(item).decode().lower() for item in formats}
    return {f".{name}" for name in names}
def files_is_image(path):
    return path.suffix.lower() in files_image_suffixes()
def files_head(path,size=8192):
    with open(path, "rb") as stream:
        return stream.read(size)
def files_decodes(data,encoding,final):
    decoder=codecs.getincrementaldecoder(encoding)()
    try:
        decoder.decode(data,final)
    except UnicodeDecodeError:
        return False
    return True
def files_is_text(path):
    data=files_head(path)
    final=len(data) < 8192
    if data.startswith((codecs.BOM_UTF16_LE,codecs.BOM_UTF16_BE)):
        return files_decodes(data, "utf-16",final)
    if b"\0" in data:
        return False
    return files_decodes(data, "utf-8",final)
def files_audio_suffixes():
    return {".mp3", ".wav", ".aac", ".m4a", ".ogg", ".oga", ".flac",
            ".opus", ".aiff", ".aif", ".wma"}
def files_video_suffixes():
    return {".mp4", ".webm", ".ogv", ".mkv", ".mov", ".avi", ".m4v",
            ".mpeg", ".mpg", ".wmv"}
def files_playlist_suffixes():
    return {".pls"}
def files_media_suffixes():
    return files_audio_suffixes() | files_video_suffixes() | files_playlist_suffixes()
def files_media_kind(path):
    suffix=Path(path).suffix.lower()
    if suffix in files_audio_suffixes():
        return "audio"
    if suffix in files_video_suffixes():
        return "video"
    if suffix in files_playlist_suffixes():
        return "playlist"
    return None
def files_text_read(path,limit=10 * 2**20):
    path=Path(path)
    if not path.is_file():
        raise ValueError(f"{path.name}: not a regular file")
    with path.open("rb") as stream:
        data=stream.read(limit + 1)
    if len(data) > limit:
        raise ValueError(f"{path.name}: file exceeds the 10 MiB text limit")
    if data.startswith((codecs.BOM_UTF32_LE,codecs.BOM_UTF32_BE)):
        raise ValueError(f"{path.name}: UTF-32 is not supported")
    encoding= "utf-8"
    if data.startswith((codecs.BOM_UTF16_LE,codecs.BOM_UTF16_BE)):
        encoding= "utf-16"
    elif data.startswith(codecs.BOM_UTF8):
        encoding= "utf-8-sig"
    try:
        text=data.decode(encoding)
    except UnicodeError as error:
        raise ValueError(f"{path.name}: Not a text file") from error
    if any((ord(char) < 32 or 127 <= ord(char) <= 159)
           and char not in "\t\r\n\f\v" for char in text):
        raise ValueError(f"{path.name}: Not a text file")
    return text
def files_is_archive(path):
    name=Path(path).name.casefold()
    return name.endswith((".zip",".7z",".tar",".tar.gz",".tgz",".tar.bz2",".tbz2",".tar.xz",".txz"))
def files_is_display(path):
    path=Path(path)
    suffix=path.suffix.casefold()
    if suffix in (".disp", ".cdisplay"):
        return True
    if suffix != ".xml":
        return False
    try:
        head=files_head(path,8192)
    except OSError:
        return False
    return bool(re.match(
        rb"^(?:\xef\xbb\xbf)?\s*(?:<\?xml[^?]*\?>\s*)?<(?:coubicals|cu(?:bes))-display(?:\s|>)",
        head,
    ))
def files_kind(path):
    path=Path(path)
    if path.is_dir():
        return "folder"
    if not path.is_file():
        return None
    if files_is_archive(path):
        return "archive"
    if path.suffix.lower() == ".pdf":
        return "pdf"
    if files_is_display(path):
        return "display"
    if path.suffix.lower() == ".cpaint":
        return "paint"
    if path.suffix.lower() in files_media_suffixes():
        return "media"
    if files_is_image(path):
        return "image"
    return "text" if files_is_text(path) else "binary"
def files_open(path):
    path=Path(path)
    try:
        kind=files_kind(path)
    except OSError as error:
        log_warning("files",str(error))
        return False
    opener=files_openers().get(kind)
    if opener is None and kind == "archive":
        from menu import menu_launch
        return menu_launch("utility/archive",path) is not None
    if opener is None and kind == "display":
        from menu import menu_launch
        return menu_launch("office/display",path) is not None
    if opener is None and kind == "pdf":
        from menu import menu_launch
        return menu_launch("office/pdfviewer",path) is not None
    if opener is None:
        log_warning("files", f"no application for {path.name}")
        return False
    opener(path)
    return True
def files_create(folder,name):
    folders_require_name(name)
    target=folders_unique_path(folder,name)
    target.touch(exist_ok=False)
    return target
