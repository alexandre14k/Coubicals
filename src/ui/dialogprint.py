from PyQt6.QtPrintSupport import QPrinter,QPrinterInfo,QPrintPreviewWidget
from PyQt6.QtWidgets import (QCheckBox,QComboBox,QDialog,QDialogButtonBox,
    QFormLayout,QHBoxLayout,QLabel,QPushButton,QSpinBox,QVBoxLayout)
from dialogs import dialogs_exec
from i18n import i18n_text
class CoubicalsPrintDialog(QDialog):
    def __init__(self,printer,owner):
        super().__init__(owner)
        self.printer=printer
        self.setWindowTitle(i18n_text("Print"))
        layout=QVBoxLayout(self)
        form=QFormLayout()
        layout.addLayout(form)
        self.destination=QComboBox()
        for name in QPrinterInfo.availablePrinterNames():
            self.destination.addItem(name,name)
        selected=self.destination.findData(printer.printerName())
        if selected >= 0:
            self.destination.setCurrentIndex(selected)
        self.destination.addItem("PDF", "")
        form.addRow(i18n_text("Print"),self.destination)
        self.copies=QSpinBox()
        self.copies.setRange(1,999)
        self.copies.setValue(max(1,printer.copyCount()))
        form.addRow(i18n_text("Copies"),self.copies)
        self.range=QCheckBox(i18n_text("Pages"))
        self.first=QSpinBox()
        self.last=QSpinBox()
        self.range.hide()
        self.first.hide()
        self.last.hide()
        row=QHBoxLayout()
        row.addWidget(self.range)
        row.addWidget(self.first)
        row.addWidget(self.last)
        layout.addLayout(row)
        self.first.valueChanged.connect(self.last.setMinimum)
        self.range.toggled.connect(self.first.setEnabled)
        self.range.toggled.connect(self.last.setEnabled)
        buttons=QDialogButtonBox(QDialogButtonBox.StandardButton.Ok |
                                   QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)
    def setMinMax(self,first,last):
        for spin in (self.first,self.last):
            spin.setRange(first,last)
            spin.show()
            spin.setEnabled(False)
        self.first.setValue(first)
        self.last.setValue(last)
        self.range.show()
    def accept(self):
        name=self.destination.currentData()
        page_layout=self.printer.pageLayout()
        if name:
            self.printer.setOutputFormat(QPrinter.OutputFormat.NativeFormat)
            self.printer.setPrinterName(name)
        else:
            from dialogpaths import dialogs_qt_pick
            path,_=dialogs_qt_pick(self, "PDF", "save",filters="PDF (*.pdf)",name="document.pdf")
            if not path:
                return
            from pathlib import Path
            path=Path(path)
            if path.suffix.casefold() != ".pdf":
                path=path.with_suffix(".pdf")
                if path.exists():
                    from dialogs import dialogs_question
                    from PyQt6.QtWidgets import QMessageBox
                    if dialogs_question(self, "PDF",str(path)) != QMessageBox.StandardButton.Yes:
                        return
            self.printer.setOutputFormat(QPrinter.OutputFormat.PdfFormat)
            self.printer.setOutputFileName(str(path))
        self.printer.setPageLayout(page_layout)
        self.printer.setCopyCount(self.copies.value())
        if self.range.isChecked():
            self.printer.setPrintRange(QPrinter.PrintRange.PageRange)
            self.printer.setFromTo(self.first.value(),self.last.value())
        else:
            self.printer.setPrintRange(QPrinter.PrintRange.AllPages)
        super().accept()
class CoubicalsPrintPreviewDialog(QDialog):
    def __init__(self,printer,owner,all_pages=False):
        super().__init__(owner)
        self.printer=printer
        self.resize(800,600)
        layout=QVBoxLayout(self)
        controls=QHBoxLayout()
        layout.addLayout(controls)
        self.preview=QPrintPreviewWidget(printer,self)
        self.paintRequested=self.preview.paintRequested
        self.page=QLabel()
        actions=[
                ("‹",lambda:self.preview.setCurrentPage(max(1,self.preview.currentPage()-1))),
                ("›",lambda:self.preview.setCurrentPage(min(self.preview.pageCount(),self.preview.currentPage()+1))),
                ("−",lambda:self.preview.zoomOut()),
                ("+",lambda:self.preview.zoomIn()),
                (i18n_text("Fit page"),self.fit_page),
                (i18n_text("Print"),self.print_document),
                (i18n_text("Close"),self.reject)]
        if all_pages:
            actions.insert(4,(i18n_text("All pages"),self.preview.setAllPagesViewMode))
        for label,callback in actions:
            button=QPushButton(label)
            button.setAutoDefault(False)
            button.clicked.connect(lambda checked=False,run=callback:run())
            controls.addWidget(button)
        controls.addWidget(self.page)
        layout.addWidget(self.preview,1)
        self.preview.previewChanged.connect(self.update_page)
        if all_pages:
            self.preview.setAllPagesViewMode()
    def fit_page(self):
        self.preview.setSinglePageViewMode()
        self.preview.setZoomMode(QPrintPreviewWidget.ZoomMode.FitInView)
    def showEvent(self,event):
        super().showEvent(event)
        self.preview.updatePreview()
    def update_page(self):
        self.page.setText(f"{self.preview.currentPage()} / {self.preview.pageCount()}")
    def print_document(self):
        dialog=CoubicalsPrintDialog(self.printer,self)
        try:
            if dialogs_exec(dialog) == QDialog.DialogCode.Accepted:
                self.preview.print()
        finally:
            dialog.deleteLater()
