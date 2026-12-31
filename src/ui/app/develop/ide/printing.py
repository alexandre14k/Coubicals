from dialogprint import CoubicalsPrintDialog,CoubicalsPrintPreviewDialog
from dialogs import dialogs_exec
import os
import tempfile
from pathlib import Path
from PyQt6.QtGui import QTextDocument,QTextOption
from PyQt6.QtPrintSupport import QPrinter
from fonts import fonts_fixed
def document(text):
    doc=QTextDocument()
    doc.setDefaultFont(fonts_fixed())
    option=doc.defaultTextOption()
    option.setWrapMode(QTextOption.WrapMode.WrapAtWordBoundaryOrAnywhere)
    doc.setDefaultTextOption(option)
    doc.setPlainText(text)
    return doc
def preview(owner,text,title):
    doc=document(text)
    printer=QPrinter(QPrinter.PrinterMode.HighResolution)
    dialog=CoubicalsPrintPreviewDialog(printer,owner)
    dialog.setWindowTitle(title)
    dialog.paintRequested.connect(doc.print)
    dialogs_exec(dialog)
def print_file(owner,text):
    doc=document(text)
    printer=QPrinter(QPrinter.PrinterMode.HighResolution)
    if dialogs_exec(CoubicalsPrintDialog(printer,owner)):
        doc.print(printer)
def pdf(text,path):
    path=Path(path)
    fd,name=tempfile.mkstemp(prefix=".ide-",suffix=".pdf",dir=path.parent)
    os.close(fd)
    try:
        printer=QPrinter(QPrinter.PrinterMode.HighResolution)
        printer.setOutputFormat(QPrinter.OutputFormat.PdfFormat)
        printer.setOutputFileName(name)
        document(text).print(printer)
        if not Path(name).stat().st_size:
            raise OSError("Cannot export PDF")
        os.replace(name,path)
    finally:
        Path(name).unlink(missing_ok=True)
