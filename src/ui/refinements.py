from PyQt6.QtCore import QSize,Qt,QRectF
from PyQt6.QtGui import (
    QColor,
    QIcon,
    QIconEngine,
    QPainter,
    QPalette,
    QPen,
    QPixmap,
)
from PyQt6.QtWidgets import QApplication,QProxyStyle,QStyle
import animations
import fileicons
from about import about_info
from animations import animations_wrap
from battery import BatteryWidget
from desktop import Desktop
from dialogs import DialogsMessage
from filemanager import FilemanagerWindow
from folders import folders_is_protected
from i18n import i18n_culture,i18n_text
from trash import trash_holds
from windows import WindowsFrame,WindowsTitleBar
def refinements_descriptions():
    return {
        "texteditor":(
            "polyvalent text editor",
            "éditeur de texte polyvalent",
            "vielseitiger Texteditor",
        ),
        "viewer":(
            "polyvalent image viewer",
            "visionneuse d'images polyvalente",
            "vielseitiger Bildbetrachter",
        ),
        "filemanager":(
            "polyvalent file manager",
            "gestionnaire de fichiers polyvalent",
            "vielseitiger Dateimanager",
        ),
        "hexeditor":(
            "binary file editor",
            "éditeur de fichiers binaires",
            "Binärdatei-Editor",
        ),
        "terminal":(
            "terminal emulator",
            "émulateur de terminal",
            "Terminalemulator",
        ),
        "paint":(
            "image editor",
            "éditeur d'images",
            "Bildeditor",
        ),
        "settings":(
            "desktop environment settings",
            "paramètres du bureau",
            "Desktop-Einstellungen",
        ),
        "browser":(
            "web browser",
            "navigateur web",
            "Webbrowser",
        ),
        "ftpclient":(
            "file transfer client",
            "client de transfert de fichiers",
            "Dateiübertragungsclient",
        ),
        "mail":(
            "email client",
            "client de messagerie",
            "E-Mail-Client",
        ),
        "player":(
            "multimedia player",
            "lecteur multimédia",
            "Multimediaplayer",
        ),
        "presentation":(
            "presentation editor",
            "éditeur de présentations",
            "Präsentationseditor",
        ),
        "spreadsheet":(
            "spreadsheet editor",
            "éditeur de feuilles de calcul",
            "Tabellenkalkulation",
        ),
        "wordwriter":(
            "word processor",
            "traitement de texte",
            "Textverarbeitung",
        ),
        "calculator":(
            "calculator",
            "calculatrice",
            "Taschenrechner",
        ),
        "archive":(
            "archive manager",
            "gestionnaire d'archives",
            "Archivmanager",
        ),
        "screencapture":(
            "screen capture utility",
            "utilitaire de capture d'écran",
            "Bildschirmfoto-Werkzeug",
        ),
        "timedate":(
            "date and time utility",
            "utilitaire de date et heure",
            "Datum- und Zeitwerkzeug",
        ),
    }
def refinements_description(window):
    module=type(window).__module__
    entries=refinements_descriptions()
    value=entries.get(module)
    if value is None:
        return ""
    index={"en":0, "fr":1, "de":2}
    return value[index.get(i18n_culture(),0)]
def refinements_about(original,window):
    info=about_info()
    lines=[
        f"{info['name']} {info['version']}",
        refinements_description(window),
        "",
        info["developer"],
        info["email"],
        info["license"],
    ]
    text= "\n".join(lines)
    DialogsMessage(
        window,i18n_text("About"),text
    ).launch()
def refinements_dark():
    palette=QApplication.palette()
    role=QPalette.ColorRole.Window
    return palette.color(role).lightness() < 128
def refinements_brighten(pixmap):
    if pixmap.isNull() or not refinements_dark():
        return pixmap
    result=QPixmap(pixmap)
    painter=QPainter(result)
    painter.setCompositionMode(
        QPainter.CompositionMode.CompositionMode_SourceAtop
    )
    painter.fillRect(
        result.rect(),QColor(230,240,255,140)
    )
    painter.end()
    return result
class RefinementsIconEngine(QIconEngine):
    def __init__(self,source):
        super().__init__()
        self.source=QIcon(source)
    def clone(self):
        return RefinementsIconEngine(self.source)
    def actualSize(self,size,mode,state):
        return self.source.actualSize(size,mode,state)
    def pixmap(self,size,mode,state):
        pixmap=self.source.pixmap(size,mode,state)
        return refinements_brighten(pixmap)
    def paint(self,painter,rect,mode,state):
        pixmap=self.pixmap(rect.size(),mode,state)
        painter.drawPixmap(rect,pixmap)
def refinements_icon(source):
    if source.isNull():
        return source
    return QIcon(RefinementsIconEngine(source))
class RefinementsStyle(QProxyStyle):
    def standardIcon(self,standard,option=None,widget=None):
        source=super().standardIcon(
            standard,option,widget
        )
        return refinements_icon(source)
def refinements_fileicons():
    original=fileicons.fileicons_draw
    def draw(kind):
        return refinements_icon(original(kind))
    fileicons.fileicons_draw=draw
def refinements_trash_icon():
    original=animations.animations_full_bin_icon
    def draw():
        source=QIcon.fromTheme("user-trash-full")
        if not source.isNull():
            return refinements_icon(source)
        return original()
    animations.animations_full_bin_icon=draw
def refinements_os_icon(application):
    style=application.style()
    kind=QStyle.StandardPixmap.SP_DesktopIcon
    source=style.standardIcon(kind)
    icon=QIcon()
    for size in (16,24,32,48,64,128):
        icon.addPixmap(source.pixmap(size,size))
    application.setWindowIcon(icon)
def refinements_title_icon(symbol):
    colors={
        "✕": "#e75b56",
        "□": "#43b96b",
        "–": "#e9b747",
    }
    pixmap=QPixmap(48,48)
    pixmap.fill(Qt.GlobalColor.transparent)
    painter=QPainter(pixmap)
    painter.setRenderHint(
        QPainter.RenderHint.Antialiasing
    )
    painter.scale(2,2)
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(QColor(colors[symbol]))
    painter.drawEllipse(QRectF(3,3,18,18))
    pen=QPen(QColor("#3b3b3b"),1.5)
    pen.setCapStyle(Qt.PenCapStyle.RoundCap)
    painter.setPen(pen)
    painter.setBrush(Qt.BrushStyle.NoBrush)
    if symbol == "✕":
        painter.drawLine(9,9,15,15)
        painter.drawLine(15,9,9,15)
    elif symbol == "□":
        painter.drawRect(QRectF(9,9,6,6))
    else:
        painter.drawLine(9,12,15,12)
    painter.end()
    return QIcon(pixmap)
def refinements_title_button(
    original,titlebar,layout,symbol,callback
):
    labels={
        "✕": "Close",
        "□": "Maximize",
        "–": "Minimize",
    }
    if symbol not in labels:
        return original(titlebar,layout,symbol,callback)
    original(titlebar,layout, "",callback)
    button=layout.itemAt(layout.count() - 1).widget()
    button.setIcon(refinements_title_icon(symbol))
    button.setIconSize(QSize(20,20))
    button.setToolTip(i18n_text(labels[symbol]))
    button.setAccessibleName(i18n_text(labels[symbol]))
    button.setStyleSheet(
        "QPushButton { background: transparent;"
        " border: none; padding: 0; }"
        "QPushButton:hover {"
        " background: palette(mid); border-radius: 3px; }"
    )
def refinements_battery(taskbar,tray):
    battery=tray.content.findChild(BatteryWidget)
    if battery is None:
        return
    tray.content.layout().removeWidget(battery)
    taskbar.layout().addWidget(battery)
    battery.refresh()
def refinements_can_delete(paths):
    return bool(paths) and all(
        not trash_holds(path)
        and not folders_is_protected(path)
        for path in paths
    )
def refinements_remove_delete(menu):
    for action in menu.actions():
        if action.text() == i18n_text("Delete"):
            menu.removeAction(action)
            action.deleteLater()
def refinements_desktop_menu(original,desktop,point):
    menu=original(desktop,point)
    path=desktop.item_at(point)
    if path is not None:
        selected=list(desktop.selected)
        paths=selected if path in selected else [path]
        if not refinements_can_delete(paths):
            refinements_remove_delete(menu)
    return menu
def refinements_desktop_delete(original,desktop):
    if refinements_can_delete(list(desktop.selected)):
        original(desktop)
def refinements_filemanager_allowed(window):
    tab=window.tab()
    if tab is None or trash_holds(tab.folder):
        return False
    return refinements_can_delete(tab.selected())
def refinements_filemanager_menu(original,window,on_item):
    menu=original(window,on_item)
    if not refinements_filemanager_allowed(window):
        refinements_remove_delete(menu)
    return menu
def refinements_filemanager_delete(original,window):
    if refinements_filemanager_allowed(window):
        original(window)
def refinements_setup():
    refinements_fileicons()
    refinements_trash_icon()
    for owner,name,hook in (
        (WindowsFrame, "show_about",refinements_about),
        (WindowsTitleBar, "add_button",
         refinements_title_button),
        (Desktop, "context_menu",
         refinements_desktop_menu),
        (Desktop, "delete_selected",
         refinements_desktop_delete),
        (FilemanagerWindow, "context_menu",
         refinements_filemanager_menu),
        (FilemanagerWindow, "delete",
         refinements_filemanager_delete),
    ):
        animations_wrap(owner,name,hook)