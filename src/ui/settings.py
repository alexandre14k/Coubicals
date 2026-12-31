from PyQt6.QtCore import QRectF,QSizeF,Qt
from PyQt6.QtGui import (
    QColor,
    QFont,
    QIcon,
    QKeySequence,
    QPainter,
    QPixmap,
)
from PyQt6.QtWidgets import (
    QColorDialog,
    QComboBox,
    QFontComboBox,
    QFormLayout,
    QHBoxLayout,
    QKeySequenceEdit,
    QLabel,
    QPushButton,
    QRadioButton,
    QScrollArea,
    QSpinBox,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)
from background import (
    BackgroundWidget,
    background_color,
    background_default_color,
    background_mode,
    background_modes,
    background_notifier,
    background_paint,
    background_pick,
    background_set_color,
    background_set_mode,
)
from dialogs import DialogsBase
from fonts import (
    fonts_family,
    fonts_set_fixed,
    fonts_set_ui,
    fonts_size,
)
from i18n import i18n_text
from mouse import (
    mouse_set,
    mouse_size,
    mouse_sizes,
    mouse_style,
    mouse_styles,
)
from session import session_get
from shortcuts import (
    shortcuts_defaults,
    shortcuts_get,
    shortcuts_set,
)
from themes import themes_current,themes_names,themes_set
from windows import WindowsFrame,windows_manager
def settings_font_row(kind,store):
    row=QWidget()
    layout=QHBoxLayout(row)
    layout.setContentsMargins(0,0,0,0)
    family=QFontComboBox()
    if kind == "fixed":
        family.setFontFilters(
            QFontComboBox.FontFilter.MonospacedFonts
        )
    family.setCurrentFont(QFont(fonts_family(kind)))
    size=QSpinBox()
    size.setRange(6,48)
    size.setKeyboardTracking(True)
    size.setValue(fonts_size(kind))
    layout.addWidget(family,1)
    layout.addWidget(size)
    def apply(*ignored):
        store(family.currentFont().family(),size.value())
    family.currentFontChanged.connect(apply)
    size.valueChanged.connect(apply)
    return row
def settings_fonts_tab():
    page=QWidget()
    layout=QFormLayout(page)
    layout.addRow(
        "UI",settings_font_row("ui",fonts_set_ui)
    )
    layout.addRow(
        i18n_text("Terminal"),
        settings_font_row("fixed",fonts_set_fixed),
    )
    return page
def settings_swatch(color):
    pixmap=QPixmap(16,16)
    pixmap.fill(QColor(color))
    return QIcon(pixmap)
class SettingsBackgroundPreview(BackgroundWidget):
    def __init__(self,parent=None):
        super().__init__(parent)
        self.setMinimumHeight(120)
    def desktop_size(self):
        manager=windows_manager()
        if manager is not None:
            size=QSizeF(manager.host.size())
            if not size.isEmpty():
                return size
        return QSizeF(1600,900)
    def preview_rect(self):
        size=self.desktop_size()
        size.scale(
            QSizeF(self.size()),
            Qt.AspectRatioMode.KeepAspectRatio,
        )
        return QRectF(
            (self.width() - size.width()) / 2,
            (self.height() - size.height()) / 2,
            size.width(),
            size.height(),
        )
    def paintEvent(self,event):
        painter=QPainter(self)
        painter.fillRect(self.rect(),QColor("#242424"))
        area=self.preview_rect()
        desktop=self.desktop_size()
        if area.isEmpty() or desktop.isEmpty():
            return
        painter.translate(area.topLeft())
        painter.scale(
            area.width() / desktop.width(),
            area.height() / desktop.height(),
        )
        target=QRectF(
            0,0,desktop.width(),desktop.height()
        )
        background_paint(
            painter,
            self.source,
            target,
            self.tile,
        )
class SettingsColorDialog(DialogsBase):
    def __init__(self,owner):
        super().__init__(owner,i18n_text("Background"))
        self.picker=QColorDialog(QColor(background_color()))
        options=QColorDialog.ColorDialogOption
        self.picker.setOptions(
            options.DontUseNativeDialog | options.NoButtons
        )
        self.picker.setWindowFlags(Qt.WindowType.Widget)
        area=QScrollArea()
        area.setWidgetResizable(True)
        area.setMinimumHeight(200)
        area.setWidget(self.picker)
        self.content.addWidget(area)
    def value(self):
        return self.picker.currentColor().name()
class SettingsBackground(QWidget):
    def __init__(self,owner):
        super().__init__()
        self.owner=owner
        layout=QVBoxLayout(self)
        self.preview=SettingsBackgroundPreview()
        layout.addWidget(self.preview,1)
        self.path=QLabel()
        self.path.setWordWrap(True)
        layout.addWidget(self.path)
        row=QHBoxLayout()
        self.add_button(
            row,i18n_text("Open"),
            lambda:background_pick(self.owner),
        )
        self.color=self.add_button(
            row, "",self.pick_color
        )
        self.add_button(
            row,
            i18n_text("Default"),
            lambda:background_set_color(
                background_default_color()
            ),
        )
        layout.addLayout(row)
        layout.addLayout(self.build_mode())
        background_notifier().changed.connect(self.refresh)
        self.refresh()
    def build_mode(self):
        row=QFormLayout()
        self.mode=QComboBox()
        for value,label in background_modes().items():
            self.mode.addItem(i18n_text(label),value)
        self.mode.currentIndexChanged.connect(
            self.apply_mode
        )
        row.addRow(
            i18n_text("Display mode"),self.mode
        )
        return row
    def apply_mode(self,*ignored):
        value=self.mode.currentData()
        if value is not None:
            background_set_mode(value)
    def add_button(self,layout,text,callback):
        button=QPushButton(text)
        button.clicked.connect(
            lambda checked=False:callback()
        )
        layout.addWidget(button)
        return button
    def pick_color(self):
        SettingsColorDialog(self.owner).launch(
            self.apply_color
        )
    def apply_color(self,text):
        if text:
            background_set_color(text.strip())
    def refresh(self):
        stored=session_get("background")
        color=background_color()
        self.path.setText(stored or color)
        self.color.setText(color)
        self.color.setIcon(settings_swatch(color))
        blocked=self.mode.blockSignals(True)
        try:
            index=self.mode.findData(background_mode())
            self.mode.setCurrentIndex(index)
        finally:
            self.mode.blockSignals(blocked)
        self.preview.update()
def settings_themes_tab():
    page=QWidget()
    layout=QVBoxLayout(page)
    for name in themes_names():
        button=QRadioButton(i18n_text(name.capitalize()))
        button.setChecked(name == themes_current())
        button.toggled.connect(
            lambda checked,name=name:checked and themes_set(name)
        )
        layout.addWidget(button)
    layout.addStretch(1)
    return page
def settings_mouse_tab():
    page=QWidget()
    layout=QFormLayout(page)
    style=QComboBox()
    for name in mouse_styles():
        style.addItem(i18n_text(name.capitalize()),name)
    style.setCurrentIndex(style.findData(mouse_style()))
    size=QComboBox()
    for value in mouse_sizes():
        size.addItem(str(value),value)
    size.setCurrentIndex(size.findData(mouse_size()))
    def apply(*ignored):
        mouse_set(style.currentData(),size.currentData())
    style.currentIndexChanged.connect(apply)
    size.currentIndexChanged.connect(apply)
    layout.addRow(i18n_text("Style"),style)
    layout.addRow(i18n_text("Size"),size)
    return page
def settings_shortcut_field(name):
    field=QKeySequenceEdit(
        QKeySequence(shortcuts_get(name))
    )
    field.editingFinished.connect(
        lambda:shortcuts_set(name,field.keySequence().toString())
    )
    return field
def settings_shortcuts_tab():
    page=QWidget()
    layout=QFormLayout(page)
    for name in shortcuts_defaults():
        layout.addRow(
            i18n_text(name),settings_shortcut_field(name)
        )
    area=QScrollArea()
    area.setWidgetResizable(True)
    area.setWidget(page)
    return area
class SettingsWindow(WindowsFrame):
    icon_name= "info"
    def __init__(self):
        super().__init__(i18n_text("Settings"))
        self.tabs=QTabWidget()
        pages=[
            ("Fonts",settings_fonts_tab()),
            ("Background",SettingsBackground(self)),
            ("Themes",settings_themes_tab()),
            ("Mouse",settings_mouse_tab()),
            ("Shortcuts",settings_shortcuts_tab()),
        ]
        for label,page in pages:
            self.tabs.addTab(page,i18n_text(label))
        self.add_action("File", "Close",self.close_window)
        self.set_work(self.tabs)
def settings_launch(path=None):
    manager=windows_manager()
    for window in manager.windows:
        if isinstance(window,SettingsWindow):
            manager.activate(window)
            return window
    return manager.open(SettingsWindow())