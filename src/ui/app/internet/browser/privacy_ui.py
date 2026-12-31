from dialogs import dialogs_exec
from PyQt6.QtWidgets import (
    QCheckBox,QDialog,QDialogButtonBox,QGroupBox,QLabel,
    QListWidget,QVBoxLayout,
)
from i18n import i18n_app
i18n_text=i18n_app('internet/browser')
def privacy_label(text):
    label=QLabel(i18n_text(text))
    label.setWordWrap(True)
    return label
def privacy_settings_dialog(parent,settings):
    dialog=QDialog(parent)
    dialog.setWindowTitle(i18n_text("Browser privacy settings"))
    dialog.resize(510,420)
    layout=QVBoxLayout(dialog)
    layout.addWidget(privacy_label("Private browsing is always enabled. Website data stays in memory."))
    group=QGroupBox(i18n_text("Form protection"))
    form=QVBoxLayout(group)
    boxes={}
    for key,label in (
        ("password", "Disable password autocomplete"),
        ("address", "Disable address autocomplete"),
        ("payment", "Disable credit card autocomplete"),
        ("personal", "Disable personal information autocomplete"),
        ("strict", "Block protected form fields entirely"),
    ):
        box=QCheckBox(i18n_text(label))
        box.setChecked(settings[key])
        form.addWidget(box)
        boxes[key]=box
    form.addWidget(privacy_label("Autocomplete settings are hints. Strict mode blocks recognized standard fields, but websites can still use custom forms."))
    form.addWidget(privacy_label("Changing form protection reloads all open browser tabs."))
    layout.addWidget(group)
    close_box=QCheckBox(i18n_text("Clear all browsing data when the last browser window closes"))
    close_box.setChecked(settings["clear_on_close"])
    boxes["clear_on_close"]=close_box
    layout.addWidget(close_box)
    layout.addWidget(privacy_label("Saved favourites and home page are kept. Submitted information may still be stored by websites."))
    layout.addStretch(1)
    buttons=QDialogButtonBox(QDialogButtonBox.StandardButton.Ok |
                               QDialogButtonBox.StandardButton.Cancel)
    buttons.accepted.connect(dialog.accept)
    buttons.rejected.connect(dialog.reject)
    layout.addWidget(buttons)
    if not dialogs_exec(dialog):
        return None
    return {key:box.isChecked() for key,box in boxes.items()}
def privacy_cache_dialog(parent,origins,legacy,clear_on_close):
    dialog=QDialog(parent)
    dialog.setWindowTitle(i18n_text("Cache cleared"))
    dialog.resize(570,440)
    layout=QVBoxLayout(dialog)
    layout.addWidget(privacy_label("HTTP cache cleared. The active cache is memory-only."))
    layout.addWidget(privacy_label("WebEngine does not expose a list of individual cached resources."))
    layout.addWidget(QLabel(i18n_text("Previously visited sites (not cache entries)")))
    sites=QListWidget()
    for origin in origins:
        sites.addItem(origin)
    if not origins:
        sites.addItem(i18n_text("No sites recorded"))
    layout.addWidget(sites,1)
    layout.addWidget(QLabel(i18n_text("Removed legacy disk data")))
    files=QListWidget()
    for name,size in legacy.get("files",()):
        files.addItem(f"{name} — {size:,} B")
    if not legacy.get("count"):
        files.addItem(i18n_text("No legacy disk files"))
    elif legacy["count"] > len(legacy["files"]):
        files.addItem(f"+ {legacy['count'] - len(legacy['files'])} {i18n_text('items')}")
    layout.addWidget(files,1)
    if legacy.get("count"):
        layout.addWidget(QLabel(f"{legacy['count']:,} {i18n_text('items')} — {legacy['bytes']:,} B"))
    box=QCheckBox(i18n_text("Clear all browsing data when the last browser window closes"))
    box.setChecked(clear_on_close)
    layout.addWidget(box)
    buttons=QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
    buttons.rejected.connect(dialog.reject)
    layout.addWidget(buttons)
    dialogs_exec(dialog)
    return box.isChecked()
