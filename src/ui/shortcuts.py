from PyQt6.QtCore import (
    QMimeData,
    Qt,
    QUrl,
)
from PyQt6.QtGui import (
    QAction,
    QKeySequence,
    QShortcut,
)
from PyQt6.QtWidgets import QApplication
from about import about_name
from i18n import i18n_text
from session import session_get,session_set
def shortcuts_defaults():
    return {
        "Copy": "Ctrl+C",
        "Paste": "Ctrl+V",
        "Cut": "Ctrl+X",
        "Undo": "Ctrl+Z",
        "Redo": "Ctrl+Y",
        "Select all": "Ctrl+A",
        "New file": "Ctrl+N",
        "Open": "Ctrl+O",
        "Save": "Ctrl+S",
        "Save as": "Ctrl+Shift+S",
        "Search": "Ctrl+F",
        "Print": "Ctrl+P",
        "Close": "Ctrl+W",
        "Exit": "Ctrl+Q",
        "Rename": "F2",
        "Delete": "Del",
        "Fullscreen": "F11",
    }
def shortcuts_key(name):
    return (
        "shortcut_"
        + name.lower().replace(" ", "_")
    )
def shortcuts_get(name):
    stored=session_get(
        shortcuts_key(name)
    )
    if stored:
        return stored
    return shortcuts_defaults().get(
        name,
        "",
    )
def shortcuts_set(name,keys):
    if name not in shortcuts_defaults():
        return
    session_set(
        shortcuts_key(name),
        keys,
    )
def shortcuts_sequence(name):
    return QKeySequence(
        shortcuts_get(name)
    )
def shortcuts_bind(widget,name,callback):
    shortcut=QShortcut(
        shortcuts_sequence(name),
        widget,
    )
    shortcut.setContext(
        Qt.ShortcutContext.WidgetWithChildrenShortcut
    )
    shortcut.activated.connect(
        callback
    )
    return shortcut
def shortcuts_action(parent,name,callback):
    action=QAction(
        i18n_text(name),
        parent,
    )
    action.setShortcut(
        shortcuts_sequence(name)
    )
    action.setShortcutContext(
        Qt.ShortcutContext.WidgetWithChildrenShortcut
    )
    action.triggered.connect(
        lambda checked=False:callback()
    )
    return action
def shortcuts_cut_format():
    return (
        f"application/x-{about_name().lower()}-cut"
    )
def shortcuts_legacy_cut_format():
    return "application/x-thunder-cut"
def shortcuts_put_paths(paths,cut=False):
    data=QMimeData()
    data.setUrls(
        [
            QUrl.fromLocalFile(str(path))
            for path in paths
        ]
    )
    data.setText(
        "\n".join(
            str(path) for path in paths
        )
    )
    if cut:
        data.setData(
            shortcuts_cut_format(),
            b"1",
        )
    QApplication.clipboard().setMimeData(
        data
    )
def shortcuts_take_paths():
    data=QApplication.clipboard().mimeData()
    if data is None or not data.hasUrls():
        return [],False
    paths=[
        url.toLocalFile()
        for url in data.urls()
        if url.isLocalFile()
    ]
    cut=(
        data.hasFormat(shortcuts_cut_format())
        or data.hasFormat("application/x-cu" + "bes-cut")
        or data.hasFormat(shortcuts_legacy_cut_format())
    )
    return paths,cut