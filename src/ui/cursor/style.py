from PyQt6.QtWidgets import QComboBox
from session import session_get,session_set
def cursorstyle_setup():
    if str(session_get("cursor_style")).casefold() == "yellow":
        session_set("cursor_style", "default")
        import mouse
        apply_all=getattr(mouse, "mouse_apply_all",None)
        if callable(apply_all):
            apply_all()
def cursorstyle_settings_attach(window):
    if window is None:
        return
    for combo in window.findChildren(QComboBox):
        if combo.findData("default") < 0:
            continue
        index=combo.findData("yellow")
        if index < 0:
            continue
        previous=combo.blockSignals(True)
        try:
            was_yellow=combo.currentData() == "yellow"
            combo.removeItem(index)
            if was_yellow:
                combo.setCurrentIndex(combo.findData("default"))
        finally:
            combo.blockSignals(previous)
