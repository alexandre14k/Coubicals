from dialogprint import CoubicalsPrintDialog,CoubicalsPrintPreviewDialog
from dialogs import dialogs_exec
from PyQt6.QtCore import QRectF,Qt,QTimer
from PyQt6.QtGui import QImage,QPainter
from PyQt6.QtPrintSupport import QPrinter
from PyQt6.QtWidgets import QDialog,QMessageBox
from i18n import i18n_app
i18n_text=i18n_app('internet/browser')
def browser_print_pdf(document,printer,all_pages=False):
    indices=list(range(len(document)))
    if not all_pages and printer.printRange() == QPrinter.PrintRange.PageRange:
        first=max(1,printer.fromPage())
        last=min(len(document),printer.toPage() or len(document))
        indices=list(range(first - 1,last))
    if printer.pageOrder() == QPrinter.PageOrder.LastPageFirst:
        indices.reverse()
    if not indices:
        return
    printer.setFullPage(True)
    painter=QPainter()
    if not painter.begin(printer):
        raise OSError("Cannot print page")
    try:
        for index,number in enumerate(indices):
            if index and not printer.newPage():
                raise OSError("Cannot print page")
            page=document[number]
            dpi=min(180,max(72,printer.resolution()),
                      4096 * 72 / max(page.rect.width,page.rect.height))
            pix=page.get_pixmap(dpi=max(1,int(dpi)),alpha=False)
            image=QImage(pix.samples,pix.width,pix.height,pix.stride,
                           QImage.Format.Format_RGB888).copy()
            area=QRectF(printer.pageLayout().fullRectPixels(printer.resolution()))
            ratio=min(area.width() / image.width(),area.height() / image.height())
            width,height=image.width() * ratio,image.height() * ratio
            painter.drawImage(QRectF(area.x() + (area.width() - width) / 2,
                                     area.y() + (area.height() - height) / 2,
                                     width,height),image)
    finally:
        painter.end()
class BrowserPrinting:
    def __init__(self,window):
        self.window=window
        self.job=None
    def cancel(self,view=None):
        if self.job is not None and (view is None or self.job[1] is view):
            self.job=None
            if not self.window._closing:
                self.window.update_history()
    def start(self,preview):
        window=self.window
        view=window.view
        if window._closing or window.clearing or view is None or self.job is not None:
            return
        printer=QPrinter(QPrinter.PrinterMode.HighResolution)
        token=object()
        self.job=(token,view,printer,preview)
        window.update_history()
        window.status_bar.showMessage(i18n_text("Preparing print"))
        def complete(data):
            payload=bytes(data)
            QTimer.singleShot(0,lambda:self.finish(token,payload))
        try:
            view.page().printToPdf(complete,printer.pageLayout())
        except (RuntimeError,TypeError):
            self.cancel()
            self.error()
    def error(self):
        window=self.window
        if not window._closing:
            window.status_bar.showMessage(i18n_text("Cannot print page"),5000)
    def finish(self,token,data):
        window=self.window
        if window._closing or self.job is None or self.job[0] is not token:
            return
        _,_,printer,preview=self.job
        try:
            if not data:
                raise ValueError("Cannot print page")
            import pymupdf
            with pymupdf.open(stream=data,filetype="pdf") as document:
                if not len(document):
                    raise ValueError("Cannot print page")
                parent=window.overlay or window
                if preview:
                    dialog=CoubicalsPrintPreviewDialog(printer,parent)
                    dialog.setWindowTitle(i18n_text("Print preview"))
                    def paint(device):
                        try:
                            browser_print_pdf(document,device,all_pages=True)
                        except (OSError,ValueError,RuntimeError):
                            self.error()
                    dialog.paintRequested.connect(paint)
                    dialogs_exec(dialog)
                    dialog.paintRequested.disconnect(paint)
                    dialog.deleteLater()
                else:
                    dialog=CoubicalsPrintDialog(printer,parent)
                    dialog.setWindowTitle(i18n_text("Print"))
                    dialog.setMinMax(1,len(document))
                    if dialogs_exec(dialog) == QDialog.DialogCode.Accepted:
                        browser_print_pdf(document,printer)
                    dialog.deleteLater()
            if not window._closing:
                window.status_bar.clearMessage()
        except (ImportError,OSError,ValueError,RuntimeError):
            self.error()
        finally:
            self.cancel()
