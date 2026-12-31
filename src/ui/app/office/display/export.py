from dialogprint import CoubicalsPrintDialog,CoubicalsPrintPreviewDialog
from dialogs import dialogs_exec
import os
import tempfile
from pathlib import Path
from PyQt6.QtCore import QMarginsF,QRectF,QSizeF,Qt
from PyQt6.QtGui import QImage,QPageLayout,QPageSize,QPainter,QPdfWriter
from PyQt6.QtPrintSupport import QPrinter
from coubicals_display_numbering import (
    default_settings,checked_settings,slide_number,paint_numbered,print_bounds,
)
def page_layout(slide,settings=None):
    w,h=slide.width*25.4/96,slide.height*25.4/96
    size=QPageSize(QSizeF(min(w,h),max(w,h)),QPageSize.Unit.Millimeter,
                   "Coubicals slide",QPageSize.SizeMatchPolicy.ExactMatch)
    orientation=QPageLayout.Orientation.Landscape if w>h else QPageLayout.Orientation.Portrait
    layout=QPageLayout(size,orientation,QMarginsF(0,0,0,0),QPageLayout.Unit.Millimeter)
    layout.setMode(QPageLayout.Mode.FullPageMode)
    return layout
def fit_geometry(width,height,x,y,available_width,available_height):
    scale=min(available_width/width,available_height/height)
    return (x+(available_width-width*scale)/2,
            y+(available_height-height*scale)/2,
            width*scale,height*scale,scale)
def paper_geometry(slide,area,margins):
    x,y,w,h,scale=fit_geometry(
        slide.width,slide.height,area.x(),area.y(),area.width(),area.height())
    left,top,right,bottom=print_bounds(slide.width,slide.height,margins)
    frame=QRectF(x,y,w,h)
    printable=QRectF(x+left*scale,y+top*scale,(right-left)*scale,(bottom-top)*scale)
    return frame,printable
def paint_paper(painter,slide,area,settings,index,count,hard_clip=None):
    frame,printable=paper_geometry(slide,area,settings["margins"])
    if hard_clip is not None:
        printable=printable.intersected(hard_clip)
    if printable.isEmpty():
        return
    painter.save()
    try:
        painter.setClipRect(printable,Qt.ClipOperation.IntersectClip)
        paint_numbered(painter,slide,frame,slide_number(settings,index,count),
                       settings["position"],settings["margins"],print_clip=True)
    finally:
        painter.restore()
def png(slide,path,number="",position="bottom-right",margins=None):
    image=QImage(slide.width,slide.height,QImage.Format.Format_ARGB32)
    image.fill(0xffffffff)
    painter=QPainter(image)
    try:
        paint_numbered(painter,slide,QRectF(image.rect()),number,position,margins)
    finally:
        painter.end()
    atomic(path,lambda dest:image.save(str(dest),"PNG"))
def atomic(path,write):
    path=Path(path)
    fd,name=tempfile.mkstemp(prefix=".display-",suffix=path.suffix,dir=path.parent)
    os.close(fd)
    try:
        if write(name) is False or not Path(name).stat().st_size:
            raise OSError("Cannot export presentation")
        os.replace(name,path)
    finally:
        if os.path.exists(name):
            os.unlink(name)
def set_virtual_page(device,slide):
    if not device.setPageLayout(page_layout(slide)):
        raise ValueError("Print margins are not supported")
def pdf(slides,path,settings=None):
    settings=checked_settings(settings or default_settings())
    def write(dest):
        writer=QPdfWriter(str(dest))
        writer.setResolution(96)
        set_virtual_page(writer,slides[0])
        painter=QPainter(writer)
        if not painter.isActive():
            return False
        try:
            for index,slide in enumerate(slides):
                if index:
                    set_virtual_page(writer,slide)
                    if not writer.newPage():
                        return False
                paint_paper(painter,slide,QRectF(painter.viewport()),settings,index,len(slides))
        finally:
            painter.end()
        del writer
        return True
    atomic(path,write)
def hard_print_bounds(printer,area):
    layout=printer.pageLayout()
    layout.setUnits(QPageLayout.Unit.Millimeter)
    limits=layout.minimumMargins()
    scale=printer.resolution()/25.4
    left,top,right,bottom=(max(0.,v)*scale for v in
        (limits.left(),limits.top(),limits.right(),limits.bottom()))
    return area.adjusted(left,top,-right,-bottom)
def print_pages(printer,slides,settings=None,virtual=False):
    settings=checked_settings(settings or default_settings())
    if not slides:
        return
    if not virtual:
        printer.setFullPage(True)
    painter=QPainter(printer)
    if not painter.isActive():
        raise ValueError("Cannot begin printing")
    try:
        for index,slide in enumerate(slides):
            if index and not printer.newPage():
                raise ValueError("Cannot create print page")
            area=QRectF(painter.viewport())
            native=printer.outputFormat()==QPrinter.OutputFormat.NativeFormat
            hard_clip=hard_print_bounds(printer,area) if native else None
            paint_paper(painter,slide,area,settings,index,len(slides),hard_clip)
    finally:
        painter.end()
def print_setup(printer,slide,settings):
    layout=printer.pageLayout()
    layout.setOrientation(QPageLayout.Orientation.Landscape if slide.width>slide.height else QPageLayout.Orientation.Portrait)
    printer.setPageLayout(layout)
def print_preview(owner,slides,title,settings=None):
    settings=checked_settings(settings or default_settings())
    printer=QPrinter(QPrinter.PrinterMode.HighResolution)
    if not slides:
        return
    printer.setOutputFormat(QPrinter.OutputFormat.PdfFormat)
    set_virtual_page(printer,slides[0])
    printer.setFullPage(True)
    preview=CoubicalsPrintPreviewDialog(printer,owner,all_pages=True)
    preview.setWindowTitle(title)
    errors=[]
    def render(device):
        errors.clear()
        try:
            print_pages(device,slides,settings,virtual=True)
        except (ValueError,OSError,RuntimeError) as error:
            errors.append(str(error))
            from log import log_warning
            log_warning(title,str(error))
    preview.paintRequested.connect(render)
    dialogs_exec(preview)
    if errors:
        raise ValueError(errors[-1])
def print_dialog(owner,slides,settings=None):
    settings=checked_settings(settings or default_settings())
    printer=QPrinter(QPrinter.PrinterMode.HighResolution)
    print_setup(printer,slides[0],settings)
    dialog=CoubicalsPrintDialog(printer,owner)
    if dialogs_exec(dialog):
        print_pages(printer,slides,settings)
    return True
