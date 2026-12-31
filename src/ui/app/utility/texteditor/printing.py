from dialogprint import CoubicalsPrintPreviewDialog
from dialogs import dialogs_exec
from PyQt6.QtGui import QAction,QTextDocument,QTextOption
from PyQt6.QtPrintSupport import QPrinter
from PyQt6.QtWidgets import QPlainTextEdit,QTabWidget,QTextEdit
from fonts import fonts_fixed
from i18n import i18n_app,i18n_table
i18n_text=i18n_app('utility/texteditor')
def printing_editor_in(widget):
    if isinstance(widget,(QPlainTextEdit,QTextEdit)):
        return widget
    if widget is None:
        return None
    editors=[*widget.findChildren(QPlainTextEdit),*widget.findChildren(QTextEdit)]
    visible=[editor for editor in editors if editor.isVisibleTo(widget)]
    candidates=visible or editors
    return next((editor for editor in candidates if callable(getattr(editor, "raw_text",None))),
                candidates[0] if candidates else None)
def printing_current_editor(window):
    tabs=list(window.findChildren(QTabWidget))
    primary=getattr(window, "tabs",None)
    if isinstance(primary,QTabWidget):
        editor=printing_editor_in(primary.currentWidget())
        if editor is not None:
            return editor
        tabs=[tab for tab in tabs if tab is not primary]
    for tab in tabs:
        if not tab.isVisibleTo(window):
            continue
        editor=printing_editor_in(tab.currentWidget())
        if editor is not None:
            return editor
    view=getattr(window, "view",None)
    if isinstance(view,(QPlainTextEdit,QTextEdit)) and view.isVisibleTo(window):
        return view
    return printing_editor_in(window)
def printing_document(text):
    document=QTextDocument()
    document.setDefaultFont(fonts_fixed())
    option=document.defaultTextOption()
    option.setWrapMode(QTextOption.WrapMode.WrapAtWordBoundaryOrAnywhere)
    document.setDefaultTextOption(option)
    document.setPlainText(text)
    return document
def printing_preview(window):
    editor=printing_current_editor(window)
    if editor is None:
        return
    raw=getattr(editor, "raw_text",None)
    text=raw() if callable(raw) else editor.toPlainText()
    document=printing_document(text)
    printer=QPrinter(QPrinter.PrinterMode.HighResolution)
    preview=CoubicalsPrintPreviewDialog(printer,window)
    preview.setWindowTitle(i18n_text("Print preview"))
    preview.paintRequested.connect(document.print)
    dialogs_exec(preview)
def printing_key(text):
    return text.replace("&", "").strip().rstrip(".…").strip().casefold()
def printing_labels(key):
    return {printing_key(value) for value in (key,*i18n_table().get(key,()))}
def printing_attach(window):
    if getattr(window, "_coubicals_printing_installed",False):
        return
    menus=getattr(window, "menus",{})
    menu=menus.get("File")
    if menu is None:
        return
    actions=menu.actions()
    print_action=next((action for action in actions
                         if printing_key(action.text()) in printing_labels("Print")),None)
    if print_action is None:
        return
    preview_action=next((action for action in actions
                           if printing_key(action.text()) in printing_labels("Print preview")),None)
    if preview_action is None:
        preview_action=QAction(i18n_text("Print preview"),window)
    else:
        menu.removeAction(preview_action)
    menu.insertAction(print_action,preview_action)
    for action in (preview_action,print_action):
        try:
            action.triggered.disconnect()
        except TypeError:
            pass
        action.triggered.connect(lambda checked=False:printing_preview(window))
    window._coubicals_printing_installed=True
