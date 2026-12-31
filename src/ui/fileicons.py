import sys
from pathlib import Path
from PyQt6.QtCore import QPoint,QRect,Qt
from PyQt6.QtGui import QColor,QFont,QIcon,QLinearGradient,QPainter,QPen,QPixmap
from PyQt6.QtGui import QPolygon
from PyQt6.QtWidgets import (QApplication,QFileIconProvider,QStyle,
                             QStyleFactory,QStyleOption)
from animations import animations_wrap
from desktop import Desktop
import filemanager
from files import files_image_suffixes,files_media_kind,files_is_display,files_is_archive
from iconstyle import blue_icon,blue_named_icon,pdf_icon,display_icon,archive_icon
from themes import themes_palette
def fileicons_bin():
    if hasattr(fileicons_bin, "cached"):
        return QIcon(fileicons_bin.cached)
    icon=QIcon()
    for size in (16,20,24,32,48,64,96,128):
        pixmap=QPixmap(size,size)
        pixmap.fill(Qt.GlobalColor.transparent)
        painter=QPainter(pixmap)
        try:
            painter.setRenderHint(QPainter.RenderHint.Antialiasing)
            painter.scale(size / 128,size / 128)
            painter.setPen(QPen(QColor("#465d70"),2.5))
            body=QLinearGradient(25,0,103,0)
            for stop,color in ((0, "#8b9eae"),(0.25, "#edf3f7"),
                                (0.65, "#b9c9d5"),(1, "#70889b")):
                body.setColorAt(stop,QColor(color))
            painter.setBrush(body)
            painter.drawPolygon(QPolygon([QPoint(27,38),QPoint(101,38),
                                          QPoint(94,114),QPoint(34,114)]))
            painter.setPen(QPen(QColor("#738a9c"),3))
            for x in (47,64,81):
                painter.drawLine(x,48,x,102)
            painter.setPen(QPen(QColor("#465d70"),2.5))
            painter.setBrush(QColor("#d7e3eb"))
            painter.drawRoundedRect(QRect(50,12,28,17),5,5)
            painter.setBrush(QColor("#b7c9d7"))
            painter.drawRoundedRect(QRect(20,26,88,14),4,4)
            painter.setPen(QPen(QColor("#eff7fc"),2))
            painter.drawLine(26,29,101,29)
        finally:
            painter.end()
        icon.addPixmap(pixmap)
    fileicons_bin.cached=icon
    return QIcon(icon)
def fileicons_standard(name):
    if name == "SP_TrashIcon":
        return fileicons_bin()
    if not hasattr(fileicons_standard, "style"):
        fileicons_standard.style=QStyleFactory.create("Fusion")
        fileicons_standard.cache={}
    if name not in fileicons_standard.cache:
        style=fileicons_standard.style or QApplication.style()
        option=QStyleOption()
        option.palette=themes_palette("light")
        option.state=QStyle.StateFlag.State_Enabled
        pixmap=getattr(QStyle.StandardPixmap,name)
        icon=style.standardIcon(pixmap,option)
        if sys.platform == "win32" and name in ("SP_DirIcon", "SP_DirOpenIcon", "SP_DirClosedIcon", "SP_DirHomeIcon"):
            icon=blue_icon(icon,("standard-folder",name))
        fileicons_standard.cache[name]=icon
    return QIcon(fileicons_standard.cache[name])
def fileicons_default(info):
    if isinstance(info,QFileIconProvider.IconType):
        folder=info == QFileIconProvider.IconType.Folder
    else:
        folder=info.isDir()
    return fileicons_standard("SP_DirIcon" if folder else "SP_FileIcon")
def fileicons_code_suffixes():
    return {
        ".py", ".pyw", ".c", ".h", ".cpp", ".cc", ".cxx", ".hpp",
        ".hh", ".rs", ".pl", ".pm",
    }
def fileicons_script_suffixes():
    return {".sh", ".bash", ".bat", ".cmd"}
def fileicons_kind(path):
    path=Path(path)
    suffix=path.suffix.lower()
    if files_is_archive(path):
        return "archive"
    if files_is_display(path):
        return "display"
    if suffix == ".pdf":
        return "pdf"
    if files_media_kind(path):
        return "media:" + suffix.lstrip(".")
    if suffix in fileicons_script_suffixes():
        return "script"
    if suffix in fileicons_code_suffixes():
        return "code"
    return "image" if suffix in files_image_suffixes() else None
def fileicons_paint_page(painter,color):
    painter.setPen(QColor("#555555"))
    painter.setBrush(QColor(color))
    painter.drawPolygon(QPolygon([
        QPoint(22,6),QPoint(82,6),QPoint(106,30),
        QPoint(106,122),QPoint(22,122),
    ]))
def fileicons_paint_text(painter,text,color):
    font=QFont("Monospace")
    font.setStyleHint(QFont.StyleHint.TypeWriter)
    font.setPixelSize(36)
    font.setBold(True)
    painter.setFont(font)
    painter.setPen(QColor(color))
    painter.drawText(
        QRect(22,40,84,70),Qt.AlignmentFlag.AlignCenter,text
    )
def fileicons_paint_image(painter):
    fileicons_paint_page(painter, "#cfe8ff")
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(QColor("#f5b700"))
    painter.drawEllipse(36,38,20,20)
    painter.setBrush(QColor("#2a9d55"))
    painter.drawPolygon(QPolygon([
        QPoint(28,108),QPoint(58,66),QPoint(72,86),
        QPoint(84,72),QPoint(100,108),
    ]))
def fileicons_paint_code(painter):
    fileicons_paint_page(painter, "#ffffff")
    fileicons_paint_text(painter, "</>", "#145ca6")
def fileicons_paint_script(painter):
    fileicons_paint_page(painter, "#2d2e30")
    fileicons_paint_text(painter, ">_", "#57e389")
def fileicons_paint_media(painter,extension):
    kind=files_media_kind("file." + extension)
    colors={"audio":("#cfeaff", "#1766ab"),
              "video":("#e6dcff", "#6741b0"),
              "playlist":("#d5f3df", "#247746")}
    page,accent=colors[kind]
    fileicons_paint_page(painter,page)
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(QColor(accent))
    if kind == "audio":
        painter.drawEllipse(35,75,23,16)
        painter.drawEllipse(70,65,23,16)
        painter.drawRect(53,38,6,43)
        painter.drawRect(88,30,6,42)
        painter.drawPolygon(QPolygon([
            QPoint(53,38),QPoint(94,30),QPoint(94,42),QPoint(53,50)
        ]))
    elif kind == "video":
        painter.drawRoundedRect(QRect(31,32,66,56),5,5)
        painter.setBrush(QColor("#ffffff"))
        painter.drawPolygon(QPolygon([
            QPoint(57,43),QPoint(57,77),QPoint(82,60)
        ]))
    else:
        for index in range(3):
            y=41 + index * 16
            painter.drawEllipse(34,y,9,9)
            painter.drawRoundedRect(QRect(48,y,44,9),3,3)
    font=QFont("Sans Serif")
    font.setBold(True)
    font.setPixelSize(19)
    painter.setFont(font)
    painter.setPen(QColor(accent))
    painter.drawText(QRect(23,93,82,25),Qt.AlignmentFlag.AlignCenter,
                     extension.upper())
def fileicons_draw(kind):
    if kind == "pdf":
        return pdf_icon()
    if kind == "display":
        return display_icon()
    if kind == "archive":
        return archive_icon()
    if not hasattr(fileicons_draw, "cache"):
        fileicons_draw.cache={}
    if kind in fileicons_draw.cache:
        return QIcon(fileicons_draw.cache[kind])
    pixmap=QPixmap(128,128)
    pixmap.fill(Qt.GlobalColor.transparent)
    painter=QPainter(pixmap)
    try:
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        if kind.startswith("media:"):
            fileicons_paint_media(painter,kind.split(":",1)[1])
        else:
            paint={
                "image":fileicons_paint_image,
                "code":fileicons_paint_code,
                "script":fileicons_paint_script,
            }[kind]
            paint(painter)
    finally:
        painter.end()
    icon=QIcon(pixmap)
    fileicons_draw.cache[kind]=icon
    return QIcon(icon)
def fileicons_document_icon(path):
    path=Path(path)
    if path.is_file():
        if files_is_archive(path):
            return archive_icon()
        if files_is_display(path):
            return display_icon()
    if path.suffix.casefold() == ".pdf":
        return pdf_icon()
    return fileicons_media_icon(path)
def fileicons_media_icon(path):
    if files_media_kind(path) is None:
        return QIcon()
    return fileicons_draw("media:" + Path(path).suffix.lower().lstrip("."))
def fileicons_desktop(original,desktop,path):
    kind=fileicons_kind(path)
    if kind and path != desktop.trash and path.is_file():
        return fileicons_draw(kind)
    return fileicons_standard("SP_TrashIcon" if path == desktop.trash
                              else "SP_DirIcon" if path.is_dir() else "SP_FileIcon")
def fileicons_provider(original,provider,info):
    if not isinstance(info,QFileIconProvider.IconType):
        kind=fileicons_kind(Path(info.filePath()))
        if kind and info.isFile():
            return fileicons_draw(kind)
    return fileicons_default(info)
class DialogFileIcons(QFileIconProvider):
    def icon(self,info):
        if not isinstance(info,QFileIconProvider.IconType) and info.isFile():
            kind=fileicons_kind(Path(info.filePath()))
            if kind:
                return fileicons_draw(kind)
        return fileicons_default(info)
def fileicons_dialog_model(original,dialog,*args,**kwargs):
    model=original(dialog,*args,**kwargs)
    provider=DialogFileIcons()
    model.setIconProvider(provider)
    dialog._coubicals_fileicons_provider=provider
    return model
def fileicons_install_filemanager(module):
    provider=getattr(module, "FilemanagerIcons",None)
    if provider is not None and not getattr(provider, "_coubicals_original_fileicons",False):
        animations_wrap(provider, "icon",fileicons_provider)
        provider._coubicals_original_fileicons=True
    if callable(getattr(module, "filemanager_standard_icon",None)):
        module.filemanager_standard_icon=fileicons_standard
def fileicons_setup():
    if getattr(fileicons_setup, "installed",False):
        return
    fileicons_setup.installed=True
    tasklist=sys.modules.get("tasklist")
    if tasklist is not None and hasattr(tasklist, "icons_get"):
        tasklist.icons_get=blue_named_icon
    animations_wrap(Desktop, "icon",fileicons_desktop)
    fileicons_install_filemanager(filemanager)
    from dialogs import DialogsFile
    if callable(getattr(DialogsFile, "build_model",None)):
        animations_wrap(DialogsFile, "build_model",fileicons_dialog_model)
