from functools import wraps
from pathlib import Path
from PyQt6.QtCore import QEventLoop,Qt
from PyQt6.QtWidgets import QApplication,QAbstractItemView,QComboBox,QVBoxLayout,QWidget
from i18n import i18n_text
def dialogs_default_folder(folder=None):
    if folder is not None:
        try:
            candidate=Path(folder).expanduser()
            if candidate.is_dir():
                return candidate.resolve()
        except (OSError,RuntimeError,ValueError):
            pass
    root=Path(__file__).resolve().parents[2]
    output=root / "out"
    return output if output.is_dir() else root
def dialogs_favourite_entries():
    from favourites import favourites_list
    entries=[]
    for entry in favourites_list():
        try:
            if Path(entry["path"]).is_dir():
                entries.append(entry)
        except (OSError,ValueError):
            continue
    return entries
class DialogFavourites(QWidget):
    """Compact shared favourites dropdown, including bookmarks hidden in Places."""
    def __init__(self,dialog):
        super().__init__(dialog)
        self.dialog=dialog
        self.choice=QComboBox(self)
        layout=QVBoxLayout(self)
        layout.setContentsMargins(0,0,0,0)
        layout.addWidget(self.choice)
        self.choice.activated.connect(self.navigate)
        from favourites import favourites_notifier
        favourites_notifier().changed.connect(self.refresh)
        self.refresh()
    def refresh(self):
        entries=dialogs_favourite_entries()
        self.choice.clear()
        self.choice.addItem(i18n_text("Favourites"),None)
        for entry in entries:
            self.choice.addItem(entry["name"],entry["path"])
            index=self.choice.count() - 1
            self.choice.setItemData(index,entry["path"],Qt.ItemDataRole.ToolTipRole)
        self.setVisible(bool(entries))
    def navigate(self,index):
        path=self.choice.itemData(index)
        if path:
            target=Path(path)
            if target.is_dir():
                self.dialog.pending=None
                if hasattr(self.dialog, "notice"):
                    self.dialog.notice.clear()
                self.dialog.enter(target)
            else:
                self.refresh()
        self.choice.setCurrentIndex(0)
def dialogs_setup():
    from dialogs import DialogsFile
    if getattr(DialogsFile, "_coubicals_favourite_picker",False):
        return
    original=DialogsFile.__init__
    @wraps(original)
    def initialize(self,owner,title,mode="open",filters=None,folder=None):
        original(self,owner,title,mode,filters,
                 dialogs_default_folder(folder))
        self.favourite_picker=DialogFavourites(self)
        self.content.insertWidget(1,self.favourite_picker)
    DialogsFile.__init__=initialize
    DialogsFile._coubicals_favourite_picker=True
def dialogs_qt_pick(owner,title,mode="open",folder=None,filters="",name=""):
    from dialogs import DialogsFile
    import re
    choices=filters.split(";;") if filters else [""]
    def patterns(label):
        match=re.search(r"\(([^()]*)\)\s*$",label)
        return match.group(1).split() if match else label.split()
    class Picker(DialogsFile):
        def __init__(self):
            super().__init__(owner,title, "open" if mode == "multiple" else mode,
                             patterns(choices[0]),dialogs_default_folder(folder))
            self.filters=QComboBox()
            self.filters.addItems(choices)
            self.filters.currentTextChanged.connect(self.change_filter)
            if filters:
                self.content.addWidget(self.filters)
            if name:
                self.name.setText(name)
            if mode == "multiple":
                self.view.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
                self.view.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        def change_filter(self,value):
            self.model.setNameFilters(patterns(value))
        def paths(self):
            return [Path(self.model.filePath(index))
                    for index in self.view.selectionModel().selectedRows(0)]
        def check_open(self):
            if mode == "multiple":
                paths=self.paths()
                return bool(paths) and all(path.is_file() for path in paths)
            return super().check_open()
        def value(self):
            if mode == "multiple":
                return [str(path) for path in self.paths()]
            return super().value()
    dialog=Picker()
    loop=QEventLoop()
    result=["", ""]
    def finish(value):
        if value is not None:
            result[:]=[value if isinstance(value,list) else str(value),
                         dialog.filters.currentText()]
        loop.quit()
    dialog.destroyed.connect(loop.quit)
    application=QApplication.instance()
    application.aboutToQuit.connect(loop.quit)
    try:
        dialog.launch(finish)
        loop.exec()
    finally:
        application.aboutToQuit.disconnect(loop.quit)
    return tuple(result)
