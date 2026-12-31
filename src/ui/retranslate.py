from pathlib import Path
from PyQt6 import sip
from PyQt6.QtCore import Qt
from PyQt6.QtGui import QAction
from PyQt6.QtWidgets import (
    QAbstractButton,QApplication,QComboBox,QFontComboBox,QGroupBox,
    QLabel,QLineEdit,QListWidget,QMenu,QStatusBar,QTabWidget,
    QTableWidget,QWidget,
)
from i18n import i18n_app,i18n_culture,i18n_table,i18n_text
def retranslate_owner(item):
    while item is not None:
        route=getattr(item, "_coubicals_i18n_route",None)
        if route:
            return route
        parent=getattr(item, "parent",None)
        item=parent() if callable(parent) else None
    return None
def retranslate_translator(item):
    route=retranslate_owner(item)
    return i18n_app(route) if route and "/" in route else i18n_text
def retranslate_keys(culture,translator=i18n_text):
    result={}
    local=getattr(translator, "translations",{})
    keys=list(i18n_table())
    keys.extend(key for key in local if key not in keys)
    for key in keys:
        word=translator(key,culture)
        if word not in result:
            result[word]=key
        elif result[word] != key:
            previous=result[word]
            if key in local and previous not in local:
                result[word]=key
            elif previous in local and key not in local:
                continue
            elif previous == word:
                continue
            elif key == word:
                result[word]=key
            else:
                result[word]=None
    return result
def retranslate_word(text,keys,old,translator=i18n_text):
    if not isinstance(text,str) or not text:
        return text
    key=keys.get(text)
    if key is not None:
        return translator(key)
    for suffix in (":", "…", "..."):
        if text.endswith(suffix):
            core=text[:-len(suffix)]
            key=keys.get(core)
            if key is not None:
                return translator(key) + suffix
    return text
def retranslate_field(item,token,value,setter,keys,old,translator):
    cache=getattr(item, "_coubicals_translation_fields",None)
    if cache is None:
        cache={}
        item._coubicals_translation_fields=cache
    previous=cache.get(token)
    if previous and previous[1] == value:
        key=previous[0]
    else:
        key=keys.get(value)
    if key is not None:
        updated=translator(key)
        cache[token]=(key,updated)
    else:
        cache.pop(token,None)
        updated=retranslate_word(value,keys,old,translator)
    if updated != value:
        setter(updated)
def retranslate_sidebar(view,keys,old,translator=i18n_text):
    if type(view).__name__ != "FilemanagerSidebar":
        return
    for row in range(view.count()):
        item=view.item(row)
        path=item.data(Qt.ItemDataRole.UserRole)
        favourite=item.data(Qt.ItemDataRole.UserRole.value + 1)
        if favourite and path:
            continue
        if row == 0:
            item.setText(translator("places").capitalize())
        elif favourite and not path:
            item.setText(translator("Favourites"))
        else:
            retranslate_field(view,("sidebar",row),item.text(),item.setText,
                              keys,old,translator)
def retranslate_item(item,keys,old,translator=i18n_text):
    if sip.isdeleted(item):
        return
    language=i18n_culture()
    if getattr(item, "_coubicals_translation_culture",None) == language:
        return
    item._coubicals_translation_culture=language
    def change(token,getter,setter):
        value=getter()
        if isinstance(value,str) and value:
            retranslate_field(item,token,value,setter,keys,old,translator)
    if isinstance(item,QMenu):
        change("title",item.title,item.setTitle)
        item.menuAction()._coubicals_translation_culture=language
    elif isinstance(item,(QAction,QAbstractButton,QLabel)):
        change("text",item.text,item.setText)
    elif isinstance(item,QGroupBox):
        change("title",item.title,item.setTitle)
    elif isinstance(item,QLineEdit):
        change("placeholder",item.placeholderText,item.setPlaceholderText)
    elif isinstance(item,QComboBox) and not isinstance(item,QFontComboBox):
        previous=item.blockSignals(True)
        try:
            for row in range(item.count()):
                data=item.itemData(row)
                if isinstance(data,str) and (Path(data).is_absolute() or "://" in data):
                    continue
                retranslate_field(item,("combo",row),item.itemText(row),
                                  lambda text,i=row:item.setItemText(i,text),
                                  keys,old,translator)
        finally:
            item.blockSignals(previous)
    elif isinstance(item,QTabWidget):
        if retranslate_owner(item) == "settings":
            for row in range(item.count()):
                retranslate_field(item,("tab",row),item.tabText(row),
                                  lambda text,i=row:item.setTabText(i,text),
                                  keys,old,translator)
    elif isinstance(item,QListWidget):
        retranslate_sidebar(item,keys,old,translator)
    elif isinstance(item,QTableWidget):
        for col in range(item.columnCount()):
            header=item.horizontalHeaderItem(col)
            if header is not None:
                retranslate_field(item,("header",col),header.text(),
                                  header.setText,keys,old,translator)
    elif isinstance(item,QStatusBar):
        change("status",item.currentMessage,item.showMessage)
    for name in ("ToolTip", "StatusTip", "WhatsThis"):
        getter=getattr(item,name[0].lower() + name[1:],None)
        setter=getattr(item, "set" + name,None)
        if callable(getter) and callable(setter):
            change(name,getter,setter)
def retranslate_tree(root,old):
    if root is None or sip.isdeleted(root):
        return
    cache={}
    for item in [root,*root.findChildren(QWidget),*root.findChildren(QAction)]:
        if sip.isdeleted(item):
            continue
        route=retranslate_owner(item)
        if route not in cache:
            translator=retranslate_translator(item)
            cache[route]=(translator,retranslate_keys(old,translator))
        translator,keys=cache[route]
        try:
            retranslate_item(item,keys,old,translator)
        except (RuntimeError,TypeError,ValueError):
            from log import log_logger
            log_logger().exception("Widget translation failed")
def retranslate_refresh(window):
    route=getattr(window, "_coubicals_i18n_route", "")
    if route == "utility/terminal":
        for row in range(window.tabs.count()):
            tab=window.tabs.widget(row)
            number=getattr(tab, "coubicals_default_title_number",None)
            if number is not None:
                title = f"{i18n_app(route)('Terminal')} {number}"
                window.tabs.setTabText(row,title)
        if window.tabs.currentIndex() >= 0:
            window.set_title(window.tabs.tabText(window.tabs.currentIndex()))
        return
    if route == "utility/archive":
        name=window.path.name if window.path else i18n_app(route)("Untitled archive")
        window.set_title(f"{'*' if window.dirty else ''}{name} — {i18n_app(route)('Archive manager')}")
        window.status_bar.showMessage(f"{window.table.rowCount()} {i18n_text('items')}")
        return
    if route == "internet/browser":
        typed=window.address.text()
        cursor=window.address.cursorPosition()
        active=window.address.hasFocus()
        for view in window.views():
            window.update_title(view,view.title())
        window.tab_changed()
        if active:
            window.address.setText(typed)
            window.address.setCursorPosition(cursor)
        return
    if route == "office/display":
        return
    hooks={
        "utility/texteditor":("refresh", "refresh_title", "show_position"),
        "image/viewer":("refresh_title", "show_info"),
        "utility/hexeditor":("update_title", "update_position"),
        "utility/filemanager":("sync",),
        "image/paint":("update_title", "update_status"),
        "office/pdfviewer":("refresh",),
        "media/player":("refresh_status_translation",),
    }
    for name in hooks.get(route,("refresh_title", "show_position")):
        method=getattr(window,name,None)
        if callable(method):
            try:
                method()
            except (RuntimeError,TypeError,ValueError,AttributeError):
                from log import log_logger
                log_logger().exception("Application translation refresh failed")
def retranslate_window(window,old):
    if window is None or sip.isdeleted(window):
        return
    if getattr(window, "_coubicals_window_translation",None) == i18n_culture():
        return
    window._coubicals_window_translation=i18n_culture()
    translator=retranslate_translator(window)
    keys=retranslate_keys(old,translator)
    retranslate_tree(window,old)
    title=getattr(window, "title", "")
    if title and callable(getattr(window, "set_title",None)):
        if " — " in title:
            left,right=title.rsplit(" — ",1)
            translated=left + " — " + retranslate_word(right,keys,old,translator)
        elif retranslate_owner(window) == "utility/terminal":
            translated=title
        else:
            translated=retranslate_word(title,keys,old,translator)
        if translated != title:
            window.set_title(translated)
    retranslate_refresh(window)
def retranslate_application(old):
    app=QApplication.instance()
    if app is None:
        return
    for root in app.topLevelWidgets():
        retranslate_tree(root,old)
    from windows import windows_manager
    manager=windows_manager()
    if manager is not None:
        for window in list(manager.windows):
            try:
                retranslate_window(window,old)
            except (RuntimeError,TypeError,ValueError,AttributeError):
                from log import log_logger
                log_logger().exception("Application translation failed")
