from string import Template
from PyQt6.QtGui import QColor,QPalette
from PyQt6.QtWidgets import QApplication
from session import session_get,session_set
def themes_names():
    return ["light", "dark"]
def themes_colors(name):
    if name == "dark":
        return {
            "bg": "#3b3e3f",
            "fg": "#eeeeec",
            "base": "#2d2e30",
            "text": "#ffffff",
            "alternate": "#323436",
            "border": "#1d1f1f",
            "top": "#44484a",
            "bottom": "#343738",
            "menu": "#303133",
            "accent": "#145ca6",
            "muted": "#949695",
        }
    return {
        "bg": "#cecece",
        "fg": "#3c3c3c",
        "base": "#fcfcfc",
        "text": "#212121",
        "alternate": "#f3f3f3",
        "border": "#828282",
        "top": "#dadada",
        "bottom": "#c4c4c4",
        "menu": "#fcfcfc",
        "accent": "#398ee7",
        "muted": "#858585",
    }
def themes_accent(name=None):
    return themes_colors(name or themes_current())["accent"]
def themes_roles(name):
    colors=themes_colors(name)
    roles=QPalette.ColorRole
    return {
        roles.Window:colors["bg"],
        roles.WindowText:colors["fg"],
        roles.Base:colors["base"],
        roles.AlternateBase:colors["alternate"],
        roles.Text:colors["text"],
        roles.Button:colors["bg"],
        roles.ButtonText:colors["fg"],
        roles.ToolTipBase: "#242424",
        roles.ToolTipText: "#fcfcfc",
        roles.PlaceholderText:colors["muted"],
        roles.Highlight:colors["accent"],
        roles.HighlightedText: "#ffffff",
    }
def themes_disable(name,palette):
    muted=QColor(themes_colors(name)["muted"])
    roles=QPalette.ColorRole
    for role in (roles.Text,roles.WindowText,roles.ButtonText):
        palette.setColor(
            QPalette.ColorGroup.Disabled,role,muted
        )
def themes_palette(name):
    palette=QPalette()
    for role,color in themes_roles(name).items():
        palette.setColor(role,QColor(color))
    themes_disable(name,palette)
    return palette
def themes_button_style():
    return """
        QPushButton {
            background: qlineargradient(x1:0, y1:0, x2:0, y2:1,
                stop:0 $top, stop:1 $bottom);
            border: 1px solid $border;
            border-radius: 3px;
            padding: 4px 12px;
        }
        QPushButton:hover { border-color: $accent; }
        QPushButton:pressed, QPushButton:checked {
            background: $bottom;
        }
    """
def themes_input_style():
    return """
        QLineEdit, QComboBox {
            background: $base;
            color: $text;
            border: 1px solid $border;
            border-radius: 3px;
            padding: 3px 6px;
        }
        QLineEdit:focus, QComboBox:focus {
            border-color: $accent;
        }
    """
def themes_menu_style():
    return """
        QMenuBar, QToolBar, QStatusBar {
            background: $bg;
            color: $fg;
            border: none;
        }
        QMenu {
            background: $menu;
            color: $fg;
            border: 1px solid $border;
            padding: 4px 0;
        }
        QMenu::item { padding: 4px 24px; }
        QMenu::item:selected, QMenuBar::item:selected {
            background: $accent;
            color: #ffffff;
        }
    """
def themes_tab_style():
    return """
        QTabWidget::pane { border: 1px solid $border; }
        QTabBar::tab {
            background: $bg;
            color: $fg;
            padding: 5px 14px;
            border-bottom: 2px solid transparent;
        }
        QTabBar::tab:selected { border-bottom-color: $accent; }
    """
def themes_panel_style():
    return """
        #taskbar, #taskbar QWidget {
            background: #242424;
            color: #fcfcfc;
        }
        #taskbar QPushButton { border: none; border-radius: 0; }
        #taskbar QPushButton:hover { background: #454545; }
        #taskbar QPushButton:checked { background: #555555; }
    """
def themes_style(name):
    parts=[
        themes_button_style(),
        themes_input_style(),
        themes_menu_style(),
        themes_tab_style(),
        themes_panel_style(),
    ]
    return Template("".join(parts)).substitute(themes_colors(name))
def themes_current():
    name=session_get("theme")
    return name if name in themes_names() else "light"
def themes_apply(name=None):
    name=name or themes_current()
    application=QApplication.instance()
    application.setPalette(themes_palette(name))
    application.setStyleSheet(themes_style(name))
def themes_set(name):
    if name not in themes_names():
        return
    session_set("theme",name)
    themes_apply(name)