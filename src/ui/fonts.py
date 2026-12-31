from PyQt6.QtCore import QEvent,QObject,Qt,pyqtSignal
from PyQt6.QtGui import QFont
from PyQt6 import sip
from PyQt6.QtWidgets import (
    QAbstractScrollArea,QApplication,QFontComboBox,QFormLayout,
    QPlainTextEdit,QPushButton,QScrollArea,QSpinBox,QTabWidget,
    QTextEdit,QVBoxLayout,
)
from i18n import i18n_text
from session import session_defaults,session_get,session_set
class FontsNotifier(QObject):
    changed=pyqtSignal()
    ui_changed=pyqtSignal()
    fixed_changed=pyqtSignal()
def fonts_notifier():
    if not hasattr(fonts_notifier, "instance"):
        fonts_notifier.instance=FontsNotifier()
    return fonts_notifier.instance
def fonts_family(kind):
    key = f"{kind}_font_family"
    return session_get(key) or session_defaults()[key]
def fonts_size(kind):
    key = f"{kind}_font_size"
    try:
        size=int(session_get(key))
    except (ValueError,TypeError):
        size=int(session_defaults()[key])
    return min(max(size,6),48)
def fonts_build(kind,hint):
    font=QFont(fonts_family(kind),fonts_size(kind))
    font.setStyleHint(hint)
    return font
def fonts_ui():
    return fonts_build("ui",QFont.StyleHint.SansSerif)
def fonts_fixed():
    font=fonts_build("fixed",QFont.StyleHint.TypeWriter)
    font.setFixedPitch(True)
    return font
def fonts_owner(widget):
    owner=widget.parentWidget()
    while owner is not None:
        name=type(owner).__name__.lower()
        if any(part in name for part in ("texteditor", "terminalwindow", "hexeditor")):
            return owner
        owner=owner.parentWidget()
    return None
def fonts_fixed_root(widget):
    name=type(widget).__name__.lower()
    return (
        widget.property("coubicalsFixedFont") is True
        or name in ("texteditorcodeview", "terminalview")
        or (isinstance(widget,(QPlainTextEdit,QTextEdit))
            and fonts_owner(widget) is not None)
    )
def fonts_is_fixed(widget):
    owner=widget
    while owner is not None:
        if fonts_fixed_root(owner):
            return True
        owner=owner.parentWidget()
    return False
def fonts_widgets():
    app=QApplication.instance()
    return list(app.allWidgets()) if app is not None else []
def fonts_apply_fixed():
    widgets=fonts_widgets()
    for widget in widgets:
        if sip.isdeleted(widget):
            continue
        if "hexeditorwindow" in type(widget).__name__.lower():
            zoom=getattr(widget, "zoom",None)
            if callable(zoom):
                zoom(0)
    for widget in widgets:
        if sip.isdeleted(widget) or not fonts_fixed_root(widget):
            continue
        apply_font=getattr(widget, "apply_font",None)
        owner=fonts_owner(widget)
        if callable(apply_font):
            apply_font()
        elif owner is None or "hexeditor" not in type(owner).__name__.lower():
            widget.setFont(fonts_fixed())
        if isinstance(widget,(QPlainTextEdit,QTextEdit)):
            widget.document().setDefaultFont(widget.font())
            widget.viewport().update()
        widget.updateGeometry()
        widget.update()
def fonts_apply_ui(force=False):
    app=QApplication.instance()
    if app is None:
        return
    selected=fonts_ui()
    app.setFont(selected)
    for widget in fonts_widgets():
        if sip.isdeleted(widget) or fonts_is_fixed(widget):
            continue
        font=QFont(widget.font())
        font.setFamilies([selected.family()])
        font.setPointSize(selected.pointSize())
        if force or widget.font() != font:
            widget.setFont(font)
        widget.updateGeometry()
        widget.update()
def fonts_redraw():
    for widget in fonts_widgets():
        if sip.isdeleted(widget):
            continue
        layout=widget.layout()
        if layout is not None:
            layout.invalidate()
        widget.updateGeometry()
        if isinstance(widget,QAbstractScrollArea):
            widget.viewport().update()
        widget.update()
    QApplication.sendPostedEvents(None,QEvent.Type.LayoutRequest)
def fonts_apply(*ignored,force=False):
    if QApplication.instance() is None or getattr(fonts_apply, "active",False):
        return
    fonts_apply.active=True
    combos=[widget for widget in fonts_widgets() if isinstance(widget,QFontComboBox)]
    blocked=[(combo,combo.blockSignals(True)) for combo in combos]
    try:
        if force:
            for widget in fonts_widgets():
                if sip.isdeleted(widget):
                    continue
                widget.style().unpolish(widget)
                widget.style().polish(widget)
        fonts_apply_ui(force)
        fonts_apply_fixed()
        fonts_redraw()
    finally:
        for combo,previous in blocked:
            if not sip.isdeleted(combo):
                combo.blockSignals(previous)
        fonts_apply.active=False
def fonts_apply_all(*ignored):
    fonts_apply()
def fonts_setup(*ignored):
    fonts_apply()
def fonts_force_redraw():
    fonts_apply(force=True)
    notifier=fonts_notifier()
    notifier.ui_changed.emit()
    notifier.fixed_changed.emit()
    notifier.changed.emit()
def fonts_store(kind,family,size):
    if kind not in ("ui", "fixed"):
        return
    size=min(max(int(size),6),48)
    session_set(f"{kind}_font_family", str(family))
    session_set(f"{kind}_font_size", size)
def fonts_set_ui(family,size):
    if getattr(fonts_apply, "active",False):
        return
    fonts_store("ui",family,size)
    fonts_apply()
    fonts_notifier().ui_changed.emit()
    fonts_notifier().changed.emit()
def fonts_set_fixed(family,size):
    if getattr(fonts_apply, "active",False):
        return
    fonts_store("fixed",family,size)
    fonts_apply()
    fonts_notifier().fixed_changed.emit()
    fonts_notifier().changed.emit()
def fonts_settings_attach(window):
    if window is None:
        return
    tabs=getattr(window, "tabs",None)
    if not isinstance(tabs,QTabWidget):
        tabs=window.findChild(QTabWidget)
    if tabs is None:
        return
    page=None
    labels={"fonts",i18n_text("Fonts").casefold()}
    for index in range(tabs.count()):
        candidate=tabs.widget(index)
        if tabs.tabText(index).replace("&", "").casefold() in labels:
            page=candidate
            break
    if page is None:
        for index in range(tabs.count()):
            candidate=tabs.widget(index)
            if len(candidate.findChildren(QFontComboBox)) >= 2:
                page=candidate
                break
    if page is None or page.property("coubicalsFontsApply"):
        return
    page.setProperty("coubicalsFontsApply",True)
    def apply():
        choices=[]
        combos=page.findChildren(QFontComboBox)
        spins=page.findChildren(QSpinBox)
        for index,combo in enumerate(combos[:2]):
            size=None
            row=combo.parentWidget()
            if row is not None and row is not page:
                candidates=row.findChildren(QSpinBox)
                if len(candidates) == 1:
                    size=candidates[0]
            if size is None and index < len(spins):
                size=spins[index]
            if size is not None:
                choices.append(("ui" if index == 0 else "fixed",
                                combo.currentFont().family(),size.value()))
        for kind,family,size in choices:
            fonts_store(kind,family,size)
        fonts_force_redraw()
    container=page.widget() if isinstance(page,QScrollArea) else page
    if container is None:
        container=page
    layout=container.layout()
    if layout is None:
        layout=QVBoxLayout(container)
    button=QPushButton(i18n_text("Apply"),container)
    button.setObjectName("coubicalsFontsApplyButton")
    button.clicked.connect(lambda checked=False:apply())
    if isinstance(layout,QFormLayout):
        layout.addRow(button)
    else:
        layout.addWidget(button)
