from dialogs import dialogs_exec,dialogs_warning
from pathlib import Path
from about import about_info,about_configured,about_legal_dir,about_license_path
from i18n import I18nModel,i18n_app,i18n_text
APP_ABOUT={
    "develop/ide":("IDE", "Advanced code editor with project tree, Git status and integrated terminal"),
    "game/driving":("Driving simulator", "Relaxed driving simulator with city and ring road scenarios"),
    "game/numbers":("Number Place", "Number puzzle with three difficulty levels"),
    "image/paint":("Image editor", "Layered bitmap drawing and image editing"),
    "image/viewer":("Image viewer", "Polyvalent image viewer"),
    "internet/browser":("Web browser", "Basic web browser powered by Qt WebEngine"),
    "media/player":("Media player", "Polyvalent audio and video player"),
    "office/display":("Display", "Create and present slides"),
    "office/pdfviewer":("PDF viewer", "Polyvalent PDF viewer and page editor"),
    "utility/archive":("Archive manager", "Open, create and extract ZIP, 7z, TAR and TAR.GZ archives"),
    "utility/calculator":("Calculator", "Arithmetic calculator"),
    "utility/filemanager":("File manager", "Browse, organize and manage files and folders"),
    "utility/hexeditor":("Hex editor", "Binary hex editor"),
    "utility/screenshot":("Screenshot", "polyvalent screenshot utility"),
    "utility/terminal":("Terminal", "Tabbed terminal with independently resizable split panes"),
    "utility/texteditor":("Text editor", "Polyvalent text editor"),
    "settings":("Settings", "Configure the Coubicals desktop and preferences"),
}
class AppAboutI18n(I18nModel):
    translations={
        "Project source license":("Licence du code source", "Lizenz des Projektquellcodes", "Licenza del codice sorgente", "Licencia del código fuente"),
        "Copyright":("Droits d’auteur", "Urheberrecht", "Copyright", "Derechos de autor"),
        "Project license":("Licence du projet", "Projektlizenz", "Licenza del progetto", "Licencia del proyecto"),
        "Third-party licenses":("Licences tierces", "Drittlizenzen", "Licenze di terze parti", "Licencias de terceros"),
        "Installed dependencies":("Dépendances installées", "Installierte Abhängigkeiten", "Dipendenze installate", "Dependencias instaladas"),
        "Cannot open license document":("Impossible d’ouvrir le document de licence", "Lizenzdokument kann nicht geöffnet werden", "Impossibile aprire il documento di licenza", "No se puede abrir el documento de licencia"),
    }
tr=AppAboutI18n()
def appabout_root():
    return Path(__file__).resolve().parents[2]
def appabout_documents():
    root=appabout_root()
    directory=about_legal_dir(root)
    return {
        "Project license":about_license_path(root),
        "Third-party licenses":directory / "THIRD-PARTY-NOTICES.md",
        "Installed dependencies":root / "out" / "res" / "THIRD-PARTY-INSTALLED.md",
    }
def appabout_notices():
    return appabout_documents()["Third-party licenses"].relative_to(appabout_root()).as_posix()
def appabout_value(value,default):
    return str(value).strip() if about_configured(value) else default
def appabout_content(route,include_paths=True):
    info=about_info()
    translate=i18n_app(route) if "/" in route else i18n_text
    title,description=APP_ABOUT.get(route,(
        route.rsplit("/",1)[-1].replace("_", " ").capitalize(),
        "Coubicals application",
    ))
    developer=appabout_value(info.get("developer"),i18n_text("Not configured"))
    holder=appabout_value(info.get("copyright_holder"),i18n_text("Not configured"))
    year=info.get("copyright_year", "")
    license_name=appabout_value(info.get("license"),i18n_text("Not configured"))
    lines=[
        f"{translate(title)} — {info.get('name', 'Coubicals')} {info.get('version', '')}".rstrip(),
        translate(description),
        "",
        f"{i18n_text('Developer')}: {developer}",
        f"{tr('Copyright')}: © {year}, {holder}",
        f"{tr('Project source license')}: {license_name}",
    ]
    if about_configured(info.get("email")):
        lines.append(str(info["email"]))
    if include_paths:
        lines.extend(("", *(f"{tr(label)}: {path.relative_to(appabout_root()).as_posix()}"
                            for label,path in appabout_documents().items() if path.is_file())))
    return translate(title), "\n".join(lines)
def appabout_document(owner,path,title):
    from PyQt6.QtCore import QUrl
    from PyQt6.QtGui import QDesktopServices
    from PyQt6.QtWidgets import QDialog,QDialogButtonBox,QMessageBox,QTextBrowser,QVBoxLayout
    root=appabout_root()
    allowed=(about_legal_dir(root).resolve(),(root/"out"/"res").resolve())
    project_license=about_license_path(root).resolve()
    dialog=QDialog(owner)
    dialog.setWindowTitle(title)
    dialog._coubicals_dialog_limit=(500,500)
    dialog.resize(480,460)
    layout=QVBoxLayout(dialog)
    browser=QTextBrowser(dialog)
    browser.setOpenLinks(False)
    browser.setOpenExternalLinks(False)
    layout.addWidget(browser)
    buttons=QDialogButtonBox(QDialogButtonBox.StandardButton.Close,dialog)
    buttons.rejected.connect(dialog.reject)
    layout.addWidget(buttons)
    current=[None]
    def show(candidate):
        try:
            candidate=Path(candidate).resolve()
            if candidate != project_license and not any(candidate.is_relative_to(folder) for folder in allowed):
                raise OSError("Outside license directory")
            if not candidate.is_file() or candidate.stat().st_size>8*1024*1024:
                raise OSError("Invalid license document")
            text=candidate.read_text(encoding="utf-8")
        except (OSError,UnicodeError):
            dialogs_warning(dialog,title,tr("Cannot open license document"))
            return False
        current[0]=candidate
        if candidate.suffix.lower()==".md":
            browser.setMarkdown(text)
        else:
            browser.setPlainText(text)
        return True
    def follow(url):
        if url.scheme() in ("https","http"):
            QDesktopServices.openUrl(url)
        elif url.isRelative() and current[0] is not None:
            relative=url.path()
            if relative:
                show(current[0].parent / relative)
        elif url.isLocalFile():
            show(url.toLocalFile())
    browser.anchorClicked.connect(follow)
    if show(path):
        dialogs_exec(dialog)
    dialog.deleteLater()
def appabout_show(owner,route):
    from PyQt6.QtCore import Qt
    from PyQt6.QtWidgets import QDialog,QLabel,QPushButton,QVBoxLayout
    title,text=appabout_content(route,include_paths=False)
    dialog=QDialog(owner)
    dialog._coubicals_dialog_limit=(500,500)
    dialog.setWindowTitle(i18n_text("About") + " — " + title)
    dialog.resize(460,450)
    layout=QVBoxLayout(dialog)
    label=QLabel(text)
    label.setTextFormat(Qt.TextFormat.PlainText)
    label.setWordWrap(True)
    label.setMaximumWidth(450)
    layout.addWidget(label)
    for name,path in appabout_documents().items():
        if name=="Installed dependencies" and not path.is_file():
            continue
        button=QPushButton(tr(name))
        button.setEnabled(path.is_file())
        button.clicked.connect(lambda checked=False,p=path,n=tr(name):appabout_document(dialog,p,n))
        layout.addWidget(button)
    close=QPushButton(i18n_text("Close"))
    close.clicked.connect(dialog.reject)
    layout.addWidget(close)
    dialogs_exec(dialog)
    dialog.deleteLater()
def appabout_register(module,route):
    if module is None:
        return module
    from windows import WindowsFrame
    if not getattr(WindowsFrame, "_coubicals_action_translation",False):
        original_action=WindowsFrame.add_action
        def add_action(self,menu,name,callback,icon=None):
            action=original_action(self,menu,name,callback,icon)
            app_route=getattr(self, "_coubicals_i18n_route", "")
            translate=i18n_app(app_route) if "/" in app_route else i18n_text
            action.setText(translate(name))
            action._coubicals_translation_fields={"text":(name,action.text())}
            return action
        WindowsFrame.add_action=add_action
        WindowsFrame._coubicals_action_translation=True
    if route not in APP_ABOUT and "/" not in route:
        route=next((name for name in APP_ABOUT if name.endswith("/" + route)),route)
    for cls in vars(module).values():
        if (isinstance(cls,type) and cls is not WindowsFrame
                and cls.__module__ == module.__name__
                and issubclass(cls,WindowsFrame)):
            def show_about(self,app_route=route):
                appabout_show(self,app_route)
            cls._coubicals_i18n_route=route
            cls.show_about=show_about
    return module
