from dialogs import dialogs_text
import json
from pathlib import Path
from PyQt6 import sip
from PyQt6.QtCore import QEvent,QObject,Qt,QTimer,pyqtSignal
from PyQt6.QtGui import QIcon
from PyQt6.QtWidgets import QApplication,QInputDialog,QMenu,QToolBar,QWidget
from i18n import i18n_text
from iconstyle import action_icon
from session import session_get,session_set
FAVOURITES_KEY= "filemanager_favourites"
class FavouritesNotifier(QObject):
    changed=pyqtSignal()
def favourites_notifier():
    if not hasattr(favourites_notifier, "instance"):
        favourites_notifier.instance=FavouritesNotifier()
    return favourites_notifier.instance
def favourites_list():
    try:
        entries=json.loads(session_get(FAVOURITES_KEY) or "[]")
    except (ValueError,TypeError):
        return []
    if not isinstance(entries,list):
        return []
    return [
        {"path":item["path"], "name":item["name"], "places":item.get("places",True) is not False}
        for item in entries
        if isinstance(item,dict) and isinstance(item.get("path"),str)
        and Path(item["path"]).is_absolute() and isinstance(item.get("name"),str)
    ]
def favourites_save(entries):
    session_set(FAVOURITES_KEY,json.dumps(entries,ensure_ascii=False))
    favourites_notifier().changed.emit()
def favourites_add(folder):
    try:
        folder=Path(folder).expanduser().resolve()
        if not folder.is_dir():
            return False
    except (OSError,RuntimeError):
        return False
    entries=favourites_list()
    if any(item["path"] == str(folder) for item in entries):
        return False
    entries.append({"path":str(folder), "name":folder.name or str(folder), "places":True})
    favourites_save(entries)
    return True
def favourites_update(path,**values):
    entries=favourites_list()
    for entry in entries:
        if entry["path"] == str(path):
            entry.update(values)
            favourites_save(entries)
            return True
    return False
def favourites_remove(path):
    favourites_save([item for item in favourites_list() if item["path"] != str(path)])
def favourites_reorder(path,target=None,after=False):
    entries=favourites_list()
    paths=[entry["path"] for entry in entries]
    path=str(path)
    target=str(target) if target is not None else None
    if path not in paths or (target is not None and target not in paths) or path==target:
        return False
    old_order=paths[:]
    item=entries.pop(paths.index(path))
    paths.remove(path)
    index=len(entries) if target is None else paths.index(target)+int(after)
    entries.insert(index,item)
    if [entry["path"] for entry in entries]==old_order:
        return False
    favourites_save(entries)
    return True
def favourites_move(path,direction):
    paths=[entry["path"] for entry in favourites_list()]
    path=str(path)
    if path not in paths or direction not in (-1,1):
        return False
    index=paths.index(path)
    target=index+direction
    return (0<=target<len(paths) and
            favourites_reorder(path,paths[target],after=direction>0))
def favourites_sidebar_refresh(sidebar):
    if hasattr(sidebar,"_favourite_drop"):
        sidebar._favourite_drop=None
        sidebar.viewport().update()
    selected=sidebar.currentItem()
    path=selected.data(Qt.ItemDataRole.UserRole) if selected else None
    for row in reversed(range(sidebar.count())):
        if sidebar.item(row).data(Qt.ItemDataRole.UserRole.value + 1):
            sidebar.takeItem(row)
    sidebar.add_header("Favourites")
    sidebar.item(sidebar.count() - 1).setData(Qt.ItemDataRole.UserRole.value + 1,True)
    for entry in favourites_list():
        sidebar.add_place(entry["name"],Path(entry["path"]), "SP_DirIcon")
        item=sidebar.item(sidebar.count() - 1)
        item.setText(entry["name"])
        item.setData(Qt.ItemDataRole.UserRole.value + 1,True)
        item.setFlags(item.flags() | Qt.ItemFlag.ItemIsDragEnabled)
        item.setToolTip(entry["path"])
        if not Path(entry["path"]).is_dir():
            item.setFlags(item.flags() & ~Qt.ItemFlag.ItemIsEnabled)
    if path:
        sidebar.mark(Path(path))
def favourites_sidebar_menu(sidebar,point):
    item=sidebar.itemAt(point)
    if not item:
        return
    path=item.data(Qt.ItemDataRole.UserRole)
    if not path:
        return
    entry=next((entry for entry in favourites_list() if entry["path"] == path),None)
    menu=QMenu(sidebar)
    if entry is None or not item.data(Qt.ItemDataRole.UserRole.value + 1):
        action=menu.addAction(i18n_text("Add to favourites"),lambda:favourites_add(path))
        action.setEnabled(entry is None)
    else:
        def rename():
            name,ok=dialogs_text(sidebar,i18n_text("Rename favourite"),
                                           i18n_text("Name"),text=entry["name"])
            if ok and name.strip():
                favourites_update(path,name=name.strip())
        menu.addAction(i18n_text("Rename favourite"),rename)
        show=menu.addAction(i18n_text("Show in Places"))
        show.setCheckable(True)
        show.setChecked(entry["places"])
        show.triggered.connect(lambda checked:favourites_update(path,places=checked))
        menu.addSeparator()
        order=[record["path"] for record in favourites_list()]
        index=order.index(path)
        up=menu.addAction(i18n_text("Move favourite up"),lambda:favourites_move(path,-1))
        down=menu.addAction(i18n_text("Move favourite down"),lambda:favourites_move(path,1))
        up.setEnabled(index>0)
        down.setEnabled(index<len(order)-1)
        menu.addSeparator()
        menu.addAction(i18n_text("Remove favourite"),lambda:favourites_remove(path))
    menu.exec(sidebar.viewport().mapToGlobal(point))
    menu.deleteLater()
def favourites_attach(window):
    if getattr(window, "_coubicals_favourites",False):
        return
    sidebar=getattr(window, "sidebar",None)
    if sidebar is None or not hasattr(window, "menu_bar") or not hasattr(window, "tab") or not all(hasattr(sidebar,name) for name in
                                 ("add_header", "add_place", "mark")):
        return
    window._coubicals_favourites=True
    sidebar.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
    sidebar.customContextMenuRequested.connect(lambda point:favourites_sidebar_menu(sidebar,point))
    def refresh():
        if not sip.isdeleted(sidebar):
            favourites_sidebar_refresh(sidebar)
    favourites_notifier().changed.connect(refresh)
    def disconnect(*args):
        try:
            favourites_notifier().changed.disconnect(refresh)
        except (TypeError,RuntimeError):
            pass
    sidebar.destroyed.connect(disconnect)
    refresh()
    menu=window.menu_bar.addMenu(i18n_text("Favourites"))
    def add_current():
        tab=window.tab()
        if tab is not None:
            favourites_add(tab.folder)
    def add_selected():
        tab=window.tab()
        if tab is not None:
            for path in tab.selected():
                if Path(path).is_dir():
                    favourites_add(path)
    menu.addAction(i18n_text("Add current folder"),add_current)
    menu.addAction(i18n_text("Add selected folders"),add_selected)
class FilemanagerIntegration(QObject):
    """Attach to the existing explorer without replacing its source."""
    def __init__(self,app):
        super().__init__(app)
        self.pending=False
    def eventFilter(self,watched,event):
        kind=event.type()
        if kind in (QEvent.Type.Show,QEvent.Type.Polish) and isinstance(watched,QWidget):
            if type(watched).__name__.lower() == "filemanagerwindow":
                favourites_attach(watched)
                self.schedule()
            elif isinstance(watched,QToolBar):
                self.schedule()
        if kind == QEvent.Type.ActionAdded and isinstance(watched,QToolBar):
            self.schedule()
        if kind in (QEvent.Type.ApplicationPaletteChange,QEvent.Type.PaletteChange,
                    QEvent.Type.StyleChange):
            self.schedule()
        return False
    def schedule(self):
        if not self.pending:
            self.pending=True
            QTimer.singleShot(0,self.refresh)
    def refresh(self):
        self.pending=False
        for widget in QApplication.allWidgets():
            if sip.isdeleted(widget):
                continue
            if type(widget).__name__.lower() == "filemanagerwindow":
                favourites_attach(widget)
            if not isinstance(widget,QToolBar):
                continue
            owner=widget.parentWidget()
            while owner is not None and not hasattr(owner, "work_layout"):
                owner=owner.parentWidget()
            if owner is None:
                continue
            for action in widget.actions():
                icon=action.icon()
                if icon.isNull():
                    continue
                if (not hasattr(action, "_coubicals_tinted_key")
                        or icon.cacheKey() != action._coubicals_tinted_key):
                    action._coubicals_original_icon=QIcon(icon)
                new=action_icon(action._coubicals_original_icon)
                action.setIcon(new)
                action._coubicals_tinted_key=new.cacheKey()
def favourites_setup(module=None):
    from ui.dialogpaths import dialogs_setup
    dialogs_setup()
    if module is not None:
        from fileicons import fileicons_install_filemanager
        fileicons_install_filemanager(module)
    app=QApplication.instance()
    if app is None:
        return
    if not hasattr(favourites_setup, "filter"):
        favourites_setup.filter=FilemanagerIntegration(app)
        app.installEventFilter(favourites_setup.filter)
    favourites_setup.filter.schedule()
