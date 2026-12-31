import json
from pathlib import Path
from i18n import I18nModel
from session import session_get,session_set
from log import log_warning
class FileActionsI18n(I18nModel):
    translations={
        "Open with":("Ouvrir avec","Öffnen mit","Apri con","Abrir con"),
        "Add to archive":("Ajouter à une archive","Zum Archiv hinzufügen","Aggiungi all’archivio","Añadir al archivo"),
        "Add to ZIP archive":("Ajouter à une archive ZIP","Zum ZIP-Archiv hinzufügen","Aggiungi all’archivio ZIP","Añadir al archivo ZIP"),
        "Default application":("Application par défaut","Standardanwendung","Applicazione predefinita","Aplicación predeterminada"),
        "Automatic":("Automatique","Automatisch","Automatico","Automático"),
        "Choose the default application for {extension} files":(
            "Choisissez l’application par défaut pour les fichiers {extension}",
            "Standardanwendung für {extension}-Dateien auswählen",
            "Scegli l’applicazione predefinita per i file {extension}",
            "Elige la aplicación predeterminada para los archivos {extension}"),
    }
tr=FileActionsI18n()
PROFILE_KEY="file_associations"
def fileaction_extension(paths):
    if not paths or not all(Path(p).is_file() for p in paths):return None
    extensions={Path(p).suffix.casefold() for p in paths}
    return next(iter(extensions)) if len(extensions)==1 and "" not in extensions else None
def fileaction_associations():
    try:
        data=json.loads(session_get(PROFILE_KEY) or "{}")
    except (TypeError,ValueError):
        return {}
    if not isinstance(data,dict):return {}
    return {k:v for k,v in data.items() if isinstance(k,str) and k.startswith(".")
            and isinstance(v,str) and v}
def fileaction_set_default(extension,route):
    data=fileaction_associations()
    if route:data[extension]=route
    else:data.pop(extension,None)
    try:
        session_set(PROFILE_KEY,json.dumps(data,ensure_ascii=False,sort_keys=True))
    except OSError as error:
        log_warning(tr("Default application"),str(error))
def fileaction_default(extension):
    return fileaction_associations().get(extension,"utility/texteditor" if extension==".xml" else "")
def fileaction_entries(paths):
    from filemanager import filemanager_open_with_entries
    return filemanager_open_with_entries(paths)
def fileaction_open_with(route,paths):
    from menu import menu_launch
    paths=[Path(p) for p in paths if Path(p).is_file() or Path(p).is_dir()]
    if route=="media/player" and len(paths)>1:
        window=menu_launch(route)
        if window is not None:window.open_dropped(paths)
        return
    for path in paths:menu_launch(route,path)
def fileaction_new_archive(paths):
    from menu import menu_launch
    paths=tuple(Path(p) for p in paths)
    if not paths or not all(p.is_file() for p in paths):return
    window=menu_launch("utility/archive")
    if window is not None:
        window.add_paths(paths)
        window.save_as()
def fileaction_choose(owner,paths):
    from dialogs import DialogsBase
    from menu import menu_available,menu_blue_icon
    from PyQt6.QtWidgets import QComboBox,QLabel
    from PyQt6.QtCore import Qt
    from i18n import i18n_text
    extension=fileaction_extension(paths)
    if extension is None:return
    entries=[entry for entry in fileaction_entries(paths) if menu_available(entry[0])]
    dialog=DialogsBase(owner,tr("Default application"))
    label=QLabel(tr("Choose the default application for {extension} files").format(extension=extension))
    label.setTextFormat(Qt.TextFormat.PlainText)
    label.setWordWrap(True)
    dialog.content.addWidget(label)
    choices=QComboBox()
    choices.addItem(tr("Automatic"),"")
    for route,label,icon in entries:
        choices.addItem(menu_blue_icon(icon),i18n_text(label),route)
    index=choices.findData(fileaction_associations().get(extension,""))
    choices.setCurrentIndex(max(0,index))
    dialog.content.addWidget(choices)
    dialog.launch(lambda accepted:fileaction_set_default(extension,choices.currentData()) if accepted else None)
def fileaction_default_entry(menu,owner,paths):
    captured=tuple(paths)
    if fileaction_extension(captured) is None:return
    action=menu.addAction(tr("Default application"))
    action.triggered.connect(lambda checked=False:fileaction_choose(owner,captured))
def fileaction_order(menu,translate):
    actions=list(menu.actions())
    ordered=[]
    for key in ("Open","Open with","Default application","Add to ZIP archive"):
        labels={key,translate(key),tr(key)}
        if key=="Add to ZIP archive":
            labels.update(("Add to archive",translate("Add to archive"),tr("Add to archive")))
        action=next((item for item in actions if item not in ordered and
                     not item.isSeparator() and item.text() in labels),None)
        if action is not None:
            if key=="Add to ZIP archive":action.setText(tr(key))
            ordered.append(action)
    if not ordered:return
    if actions[:len(ordered)]==ordered:return
    for action in ordered:menu.removeAction(action)
    remaining=menu.actions()
    before=remaining[0] if remaining else None
    for action in ordered:
        if before is None:menu.addAction(action)
        else:menu.insertAction(before,action)
def fileaction_desktop_menu(original,desktop,point):
    from menu import menu_available,menu_blue_icon
    from i18n import i18n_text
    menu=original(desktop,point)
    path=desktop.item_at(point) if point is not None else None
    if path is None or not Path(path).is_file():return menu
    paths=tuple(sorted(desktop.selected,key=str))
    if not paths or not all(Path(p).is_file() for p in paths):return menu
    labels={a.text() for a in menu.actions()}
    if tr("Open with") not in labels and i18n_text("Open with") not in labels:
        submenu=menu.addMenu(tr("Open with"))
        entries=fileaction_entries(paths)
        for route,label,icon in entries:
            action=submenu.addAction(menu_blue_icon(icon),i18n_text(label))
            action.setEnabled(menu_available(route))
            action.triggered.connect(lambda checked=False,r=route,p=paths:fileaction_open_with(r,p))
        submenu.setEnabled(any(menu_available(route) for route,_,_ in entries))
    archive_labels={label for key in ("Add to archive","Add to ZIP archive")
                    for label in (key,tr(key),i18n_text(key))}
    if menu_available("utility/archive") and not labels.intersection(archive_labels):
        menu.addAction(tr("Add to ZIP archive")).triggered.connect(lambda checked=False,p=paths:fileaction_new_archive(p))
    fileaction_default_entry(menu,desktop,paths)
    fileaction_order(menu,i18n_text)
    return menu
def fileactions_setup():
    import files
    import desktop
    import filemanager
    if getattr(files.files_open,"_coubicals_associations",False) is True:return
    original=files.files_open
    def open_path(path):
        path=Path(path)
        if path.is_file():
            extension=path.suffix.casefold()
            route=fileaction_default(extension)
            if route or extension==".xml":
                from menu import menu_apps,menu_available,menu_launch
                installed={app[0] for app in menu_apps()}
                fallback="utility/texteditor" if extension==".xml" else ""
                for candidate in dict.fromkeys((route,fallback)):
                    if candidate and candidate in installed and menu_available(candidate):
                        return menu_launch(candidate,path) is not None
                if extension==".xml":
                    return False
        return original(path)
    open_path._coubicals_associations=True
    files.files_open=open_path
    desktop.files_open=open_path
    filemanager.files_open=open_path
    original_menu=desktop.Desktop.context_menu
    def context_menu(self,point):
        return fileaction_desktop_menu(original_menu,self,point)
    desktop.Desktop.context_menu=context_menu
