from dialogs import dialogs_information,dialogs_warning,dialogs_question,dialogs_text
import importlib.util
import os
import sys
from pathlib import Path
from PyQt6.QtCore import QEvent,QPointF,QTimer,QUrl,Qt
from PyQt6.QtGui import QColor,QIcon,QKeySequence,QPainter,QPainterPath,QPen,QPixmap,QShortcut
from PyQt6.QtWidgets import (QApplication,QLineEdit,QMenu,QMessageBox,QStyle,
                             QToolButton,QVBoxLayout,QWidget)
from i18n import i18n_app
from iconstyle import action_icon
from session import session_set
from windows import WindowsFrame,windows_manager
i18n_text=i18n_app('internet/browser')
def browser_helper(name="state"):
    key = f"coubicals_browser_{name}"
    if key not in sys.modules:
        path = Path(__file__).parent / "browser" / f"{name}.py"
        spec=importlib.util.spec_from_file_location(key,path)
        module=importlib.util.module_from_spec(spec)
        sys.modules[key]=module
        try:
            spec.loader.exec_module(module)
        except Exception:
            sys.modules.pop(key,None)
            raise
    return sys.modules[key]
def browser_engine():
    from PyQt6.QtWebEngineCore import (QWebEnginePage,QWebEngineProfile,
                                     QWebEngineScript,QWebEngineSettings,
                                     QWebEngineNewWindowRequest)
    from PyQt6.QtWebEngineWidgets import QWebEngineView
    return (QWebEnginePage,QWebEngineProfile,QWebEngineSettings,QWebEngineView,
            QWebEngineScript,QWebEngineNewWindowRequest)
def browser_profile(profile_type,privacy):
    if getattr(browser_profile, "instance",None) is None:
        root=Path(__file__).resolve().parents[4]
        inventory=privacy.privacy_purge_legacy(root)
        profile=profile_type(QApplication.instance())
        if not profile.isOffTheRecord():
            profile.deleteLater()
            raise RuntimeError("Private browser profile could not be created")
        profile.setHttpCacheType(profile_type.HttpCacheType.MemoryHttpCache)
        profile.setPersistentCookiesPolicy(
            profile_type.PersistentCookiesPolicy.NoPersistentCookies)
        profile.setPersistentPermissionsPolicy(
            profile_type.PersistentPermissionsPolicy.AskEveryTime)
        profile.coubicals_windows=[]
        profile.coubicals_pages=set()
        profile.coubicals_retiring=False
        profile.coubicals_origins=[]
        profile.coubicals_downloads=set()
        profile.downloadRequested.connect(
            lambda request:browser_download(profile,request))
        profile.coubicals_legacy_inventory=inventory
        browser_profile.instance=profile
    return browser_profile.instance
def browser_download(profile,request):
    from ui.dialogpaths import dialogs_qt_pick
    page=request.page()
    owner=next((w for w in profile.coubicals_windows
                  if any(view.page() is page for view in w.views())),None)
    if owner is None:
        owner=next(iter(profile.coubicals_windows),None)
    if owner is None:
        request.cancel()
        return
    filename=Path(request.downloadFileName() or "download").name
    path,_=dialogs_qt_pick(owner.overlay or owner,i18n_text("Save download"),
                              "save",name=filename)
    if not path:
        request.cancel()
        return
    target=Path(path)
    request.setDownloadDirectory(str(target.parent))
    request.setDownloadFileName(target.name)
    profile.coubicals_downloads.add(request)
    def finished():
        if not request.isFinished():
            return
        profile.coubicals_downloads.discard(request)
        if owner in profile.coubicals_windows:
            completed=request.state() == request.DownloadState.DownloadCompleted
            owner.status_bar.showMessage(
                i18n_text("Download complete" if completed else "Download not completed")
                + ": " + target.name,5000)
        browser_retire_if_ready(profile)
    request.isFinishedChanged.connect(finished)
    request.accept()
def browser_retire_if_ready(profile):
    if (profile.coubicals_retiring and not profile.coubicals_pages
            and not profile.coubicals_downloads
            and not profile.property("coubicalsClearingCache")):
        profile.deleteLater()
def browser_page_destroyed(profile,token):
    profile.coubicals_pages.discard(token)
    browser_retire_if_ready(profile)
class BrowserWindow(WindowsFrame):
    icon_name= "desktop"
    def __init__(self):
        super().__init__(i18n_text("Web browser"))
        self.overlay=None
        self.state=browser_helper()
        self.privacy=browser_helper("privacy")
        self.privacy_ui=browser_helper("privacy_ui")
        self.policy=self.privacy.privacy_settings()
        (page_type,profile_type,self.settings_type,self.view_type,
         self.script_type,self.request_type)=browser_engine()
        self.profile=browser_profile(profile_type,self.privacy)
        self.close_pending=False
        self._closing=False
        self.clearing=bool(self.profile.property("coubicalsClearingCache"))
        self.install_privacy_script()
        owner=self
        class BrowserPage(page_type):
            def acceptNavigationRequest(self,url,kind,is_main_frame):
                if is_main_frame and (owner._closing or owner.clearing or
                        (url.scheme().lower() not in ("http", "https") and
                         url.toString() != "about:blank")):
                    return False
                return super().acceptNavigationRequest(url,kind,is_main_frame)
            def javaScriptAlert(self,origin,message):
                dialogs_information(owner.overlay or owner,origin.host() or i18n_text("Web browser"),message)
            def javaScriptConfirm(self,origin,message):
                return dialogs_question(owner.overlay or owner,origin.host() or i18n_text("Web browser"),
                                        message) == QMessageBox.StandardButton.Yes
            def javaScriptPrompt(self,origin,message,default):
                text,accepted=dialogs_text(owner.overlay or owner,
                    origin.host() or i18n_text("Web browser"),message,text=default)
                return accepted,text
            def chooseFiles(self,mode,old_files,accepted_mime_types):
                from ui.dialogpaths import dialogs_qt_pick
                modes=page_type.FileSelectionMode
                choice=("multiple" if mode == modes.FileSelectOpenMultiple else
                          "folder" if mode.name == "FileSelectUploadFolder" else "open")
                result,_=dialogs_qt_pick(owner.overlay or owner,i18n_text("Open"),choice)
                return result if isinstance(result,list) else [result] if result else []
            def javaScriptConsoleMessage(self,level,message,line,source):
                if os.environ.get("COUBICALS_BROWSER_CONSOLE",os.environ.get("CU" + "BES_BROWSER_CONSOLE")) == "1":
                    super().javaScriptConsoleMessage(level,message,line,source)
        self.page_type=BrowserPage
        self.tabs=browser_helper("tabs").BrowserTabs(self)
        self.set_work(self.tabs)
        self.address=QLineEdit()
        self.address.setPlaceholderText(i18n_text("Enter web address"))
        self.address.setClearButtonEnabled(True)
        self.address.returnPressed.connect(self.open_address)
        self.printing=browser_helper("printing").BrowserPrinting(self)
        self.build_controls()
        self.tabs.currentChanged.connect(self.tab_changed)
        self.tabs.tabCloseRequested.connect(self.close_tab)
        self.tabs.newRequested.connect(lambda:self.new_tab())
        self.closed.connect(self.close_browser)
        self.shortcuts=self.make_shortcuts(self)
        self.profile.coubicals_windows.append(self)
        self.new_tab(load=False)
        self.resize(1000,680)
        if self.clearing:
            self.set_cache_controls(False)
    @property
    def view(self):
        return self.tabs.currentWidget()
    def views(self):
        return [self.tabs.widget(i) for i in range(self.tabs.count())]
    def new_tab(self,value=None,activate=True,load=True):
        if self.clearing or self._closing:
            return None
        view=self.view_type(self.tabs)
        page=self.page_type(self.profile,view)
        view.setPage(page)
        token=object()
        self.profile.coubicals_pages.add(token)
        page.destroyed.connect(
            lambda _obj=None,profile=self.profile,key=token:
            browser_page_destroyed(profile,key))
        settings=page.settings()
        for attribute in ("LocalContentCanAccessFileUrls",
                          "LocalContentCanAccessRemoteUrls", "JavascriptCanOpenWindows"):
            settings.setAttribute(getattr(self.settings_type.WebAttribute,attribute),False)
        view.coubicals_progress=None
        page.newWindowRequested.connect(
            lambda request,source=view:self.open_requested_tab(source,request))
        page.windowCloseRequested.connect(
            lambda source=view:self.close_tab(self.tabs.indexOf(source)))
        view.urlChanged.connect(lambda url,source=view:self.update_url(source,url))
        view.titleChanged.connect(lambda title,source=view:self.update_title(source,title))
        view.iconChanged.connect(lambda icon,source=view:self.update_icon(source,icon))
        view.loadProgress.connect(lambda percent,source=view:self.progress(source,percent))
        view.loadFinished.connect(lambda ok,source=view:self.finished(source,ok))
        index=self.tabs.addTab(view,i18n_text("New tab"))
        if activate:
            self.tabs.setCurrentIndex(index)
        if load:
            self.navigate(value or self.state.HOME,view)
        self.tab_changed()
        return view
    def open_requested_tab(self,source,request):
        if (self._closing or self.clearing or self.tabs.indexOf(source) < 0
                or not request.isUserInitiated()):
            return
        url=request.requestedUrl()
        if (not url.isEmpty() and url.scheme().lower() not in ("http", "https")
                and url.toString() != self.state.HOME):
            return
        background=(request.destination() ==
                      self.request_type.DestinationType.InNewBackgroundTab)
        view=self.new_tab(activate=not background,load=False)
        if view is not None:
            request.openIn(view.page())
    def close_tab(self,index=None):
        if self.clearing or self._closing:
            return
        if index is None:
            index=self.tabs.currentIndex()
        if not 0 <= index < self.tabs.count():
            return
        view=self.tabs.widget(index)
        self.printing.cancel(view)
        self.tabs.removeTab(index)
        view.stop()
        view.deleteLater()
        if not self.tabs.count():
            self.new_tab()
        self.tab_changed()
    def step_tab(self,direction):
        if not self.clearing:
            self.tabs.step(direction)
    def tab_changed(self,*_):
        if self._closing:
            return
        view=self.view
        url=view.url() if view is not None else QUrl()
        blank=url.isEmpty() or url.toString() == self.state.HOME
        self.address.setText("" if blank else url.toDisplayString())
        title=view.title() if view is not None and not blank else ""
        self.set_title(f"{title} — {i18n_text('Web browser')}" if title else i18n_text("Web browser"))
        self.zoom_button.setText(f"{view.zoomFactor() * 100:.0f}%" if view is not None else "100%")
        self.update_history()
        if not self.clearing:
            progress=view.coubicals_progress if view is not None else None
            if progress is None:
                self.status_bar.clearMessage()
            elif progress < 0:
                self.status_bar.showMessage(i18n_text("Cannot load page"),5000)
            else:
                self.status_bar.showMessage(f"{i18n_text('Loading')} {progress}%")
    def navigate_action(self,method):
        if not self.clearing and self.view is not None:
            getattr(self.view,method)()
    def zoom(self,step):
        if self.clearing or self.view is None:
            return
        factor=1.0 if step == 0 else self.view.zoomFactor() + step * 0.1
        self.view.setZoomFactor(min(5.0,max(0.25,round(factor,2))))
        self.zoom_button.setText(f"{self.view.zoomFactor() * 100:.0f}%")
    def new_window(self):
        if not self.clearing and not self._closing:
            browser_open(windows_manager())
    def make_shortcuts(self,parent,overlay=False):
        entries=[
            ("Ctrl+T",lambda:self.new_tab()),
            ("Ctrl+N",self.new_window),
            ("Ctrl+W",self.close_tab),
            ("Ctrl+Tab",lambda:self.step_tab(1)),
            ("Ctrl+Shift+Tab",lambda:self.step_tab(-1)),
            ("Ctrl+L",lambda:(self.address.setFocus(),self.address.selectAll())),
            ("Ctrl+P",lambda:self.printing.start(False)),
            ("Ctrl+=",lambda:self.zoom(1)),
            ("Ctrl+-",lambda:self.zoom(-1)),
            ("Ctrl+0",lambda:self.zoom(0)),
            ("F11",self.fullscreen),
        ]
        if overlay:
            entries.append(("Escape",self.leave_fullscreen))
        result=[]
        for key,callback in entries:
            shortcut=QShortcut(QKeySequence(key),parent)
            shortcut.setContext(Qt.ShortcutContext.WidgetWithChildrenShortcut)
            shortcut.activated.connect(callback)
            result.append(shortcut)
        return result
    def icon(self,name):
        return action_icon(self.style().standardIcon(getattr(QStyle.StandardPixmap,name)))
    def home_icon(self):
        pixmap=QPixmap(32,32)
        pixmap.fill(Qt.GlobalColor.transparent)
        painter=QPainter(pixmap)
        try:
            painter.setRenderHint(QPainter.RenderHint.Antialiasing)
            pen=QPen(QColor("#ffffff"),2.4)
            pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
            pen.setCapStyle(Qt.PenCapStyle.RoundCap)
            painter.setPen(pen)
            roof=QPainterPath(QPointF(3,15))
            roof.lineTo(16,4)
            roof.lineTo(29,15)
            painter.drawPath(roof)
            body=QPainterPath(QPointF(7,13))
            body.lineTo(7,28)
            body.lineTo(13,28)
            body.lineTo(13,20)
            body.lineTo(19,20)
            body.lineTo(19,28)
            body.lineTo(25,28)
            body.lineTo(25,13)
            painter.drawPath(body)
        finally:
            painter.end()
        return action_icon(QIcon(pixmap))
    def browser_action(self,menu,name,callback,icon):
        action=self.add_action(menu,name,callback,self.icon(icon))
        action.setShortcutContext(Qt.ShortcutContext.WidgetWithChildrenShortcut)
        return action
    def build_controls(self):
        self.back_action=self.browser_action("View", "Back",lambda:self.navigate_action("back"), "SP_ArrowBack")
        self.forward_action=self.browser_action("View", "Forward",lambda:self.navigate_action("forward"), "SP_ArrowForward")
        self.refresh_action=self.browser_action("View", "Refresh",lambda:self.navigate_action("reload"), "SP_BrowserReload")
        self.full_action=self.browser_action("View", "Fullscreen",self.fullscreen, "SP_TitleBarMaxButton")
        self.full_action.setShortcuts([])
        self.zoom_button=QToolButton()
        self.zoom_button.setText("100%")
        self.zoom_button.setToolTip(i18n_text("Zoom"))
        self.zoom_button.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        self.zoom_menu=QMenu(self.zoom_button)
        for label,amount in (("Zoom ++",1),("Zoom --",-1),("Zoom reset",0)):
            action=self.add_action("View",label,lambda checked=False,step=amount:self.zoom(step))
            action.setShortcuts([])
            self.zoom_menu.addAction(action)
        self.zoom_button.setMenu(self.zoom_menu)
        self.tool_bar.addWidget(self.zoom_button)
        self.home_action=self.add_action("View", "Home",self.home,self.home_icon())
        self.home_action.setToolTip(i18n_text("Home page"))
        self.tool_bar.addWidget(self.address)
        self.favourites=QToolButton()
        self.favourites.setIcon(self.icon("SP_DirIcon"))
        self.favourites.setToolTip(i18n_text("Favourites"))
        self.favourites.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        self.favourites_menu=QMenu(self.favourites)
        self.favourites_menu.aboutToShow.connect(self.build_favourites)
        self.favourites.setMenu(self.favourites_menu)
        self.tool_bar.addWidget(self.favourites)
        self.cache_action=self.browser_action("Edit", "Clear cache",self.clear_cache, "SP_TrashIcon")
        self.settings_action=self.add_action(
            "Edit", "Settings",self.open_privacy_settings)
        self.new_tab_action=self.add_action("File", "New tab",lambda:self.new_tab())
        self.new_window_action=self.add_action("File", "New window",self.new_window)
        self.preview_action=self.add_action("File", "Print preview",lambda:self.printing.start(True))
        self.print_action=self.add_action("File", "Print",lambda:self.printing.start(False))
        self.close_tab_action=self.add_action("File", "Close tab",lambda:self.close_tab())
        close_action=self.add_action("File", "Close",self.close_window)
        for action in (self.new_tab_action,self.new_window_action,
                       self.preview_action,self.print_action,
                       self.close_tab_action,close_action):
            action.setShortcuts([])
        self.favourites_bar_menu=QMenu(i18n_text("Favourites"),self.menu_bar)
        help_menu=self.menus.get("Help")
        if help_menu is not None:
            self.menu_bar.insertMenu(help_menu.menuAction(),self.favourites_bar_menu)
        else:
            self.menu_bar.addMenu(self.favourites_bar_menu)
        self.menus["Favourites"]=self.favourites_bar_menu
        self.favourites_bar_menu.aboutToShow.connect(
            lambda:self.build_favourites(self.favourites_bar_menu))
    def install_privacy_script(self):
        collection=self.profile.scripts()
        for old in collection.toList():
            if old.name() == "coubicals-form-privacy":
                collection.remove(old)
        script=self.script_type()
        script.setName("coubicals-form-privacy")
        script.setInjectionPoint(self.script_type.InjectionPoint.DocumentCreation)
        script.setWorldId(self.script_type.ScriptWorldId.ApplicationWorld.value)
        script.setRunsOnSubFrames(True)
        script.setSourceCode(self.privacy.privacy_script(self.policy))
        collection.insert(script)
    def open_privacy_settings(self):
        if self.clearing:
            return
        selected=self.privacy_ui.privacy_settings_dialog(
            self.overlay or self,self.policy)
        if selected is None:
            return
        changed=any(selected[key] != self.policy[key]
                      for key in selected if key != "clear_on_close")
        self.save_policy(selected)
        if changed:
            self.install_privacy_script()
            for window in list(self.profile.coubicals_windows):
                for view in window.views():
                    view.reload()
    def save_policy(self,selected):
        policy=self.privacy.privacy_save(selected)
        for window in list(self.profile.coubicals_windows):
            window.policy=dict(policy)
    def navigate(self,value,view=None):
        if view is None:
            view=self.view
        if self.clearing or self._closing or view is None:
            return
        try:
            address=self.state.browser_address(value)
            url=QUrl(address)
            if not url.isValid():
                raise ValueError("Invalid web address")
            view.setUrl(url)
        except ValueError as error:
            self.status_bar.showMessage(i18n_text(str(error)),4000)
    def open_address(self):
        self.navigate(self.address.text())
        if self.view is not None:
            self.view.setFocus()
    def update_url(self,view,url):
        if self._closing or self.tabs.indexOf(view) < 0:
            return
        if not self.clearing:
            origin=self.privacy.privacy_origin(url.toString())
            origins=self.profile.coubicals_origins
            if origin and origin not in origins:
                origins.append(origin)
                del origins[:-self.privacy.ORIGIN_LIMIT]
        self.update_title(view,view.title())
        if view is self.view:
            self.address.setText("" if url.toString() == self.state.HOME else url.toDisplayString())
            self.update_history()
    def update_title(self,view,title):
        if self._closing:
            return
        index=self.tabs.indexOf(view)
        if index < 0:
            return
        url=view.url()
        text=(i18n_text("New tab") if url.isEmpty() or url.toString() == self.state.HOME
                else (title or url.host() or i18n_text("New tab")))
        self.tabs.setTabText(index,text.replace("&", "&&"))
        self.tabs.setTabToolTip(index,text)
        if view is self.view:
            self.set_title(f"{text} — {i18n_text('Web browser')}")
    def update_icon(self,view,icon):
        if not self._closing:
            index=self.tabs.indexOf(view)
            if index >= 0:
                self.tabs.setTabIcon(index,icon)
    def update_history(self):
        if self._closing:
            return
        view=self.view
        ready=not self.clearing and view is not None
        self.back_action.setEnabled(ready and view.history().canGoBack())
        self.forward_action.setEnabled(ready and view.history().canGoForward())
        self.close_tab_action.setEnabled(ready)
        printing=ready and self.printing.job is None
        self.print_action.setEnabled(printing)
        self.preview_action.setEnabled(printing)
    def progress(self,view,percent):
        if self._closing or self.tabs.indexOf(view) < 0:
            return
        view.coubicals_progress=percent
        if view is self.view and not self.clearing:
            self.status_bar.showMessage(f"{i18n_text('Loading')} {percent}%")
    def finished(self,view,ok):
        if self._closing or self.tabs.indexOf(view) < 0:
            return
        view.coubicals_progress=None if ok or self.clearing else -1
        if view is self.view:
            self.update_history()
            if not self.clearing:
                if ok:
                    self.status_bar.clearMessage()
                else:
                    self.status_bar.showMessage(i18n_text("Cannot load page"),5000)
    def home(self):
        self.navigate(self.state.browser_home())
    def set_home(self):
        if self.clearing or self.view is None:
            return
        value=self.view.url().toString()
        try:
            session_set("browser_home",self.state.browser_address(value))
            self.status_bar.showMessage(i18n_text("Home page saved"),3000)
        except ValueError:
            self.status_bar.showMessage(i18n_text("Invalid web address"),3000)
    def add_favourite(self):
        if self.clearing or self.view is None:
            return
        try:
            url=self.state.browser_address(self.view.url().toString())
        except ValueError:
            return
        if url == self.state.HOME:
            return
        entries=self.state.browser_favourites()
        if not any(item["url"] == url for item in entries):
            entries.append({"title":self.view.title() or url, "url":url})
            self.state.browser_save_favourites(entries)
    def remove_favourite(self,url):
        if self.clearing:
            return
        self.state.browser_save_favourites([item for item in self.state.browser_favourites()
                                           if item["url"] != url])
    def build_favourites(self,menu=None):
        if menu is None:
            menu=self.favourites_menu
        menu.clear()
        current=self.view.url().toString() if self.view is not None else ""
        entries=self.state.browser_favourites()
        try:
            current=self.state.browser_address(current)
        except ValueError:
            current=None
        saved=any(item["url"] == current for item in entries)
        add=menu.addAction(i18n_text("Add to favourites"),self.add_favourite)
        add.setEnabled(not self.clearing and bool(current)
                       and current != self.state.HOME and not saved)
        remove=menu.addAction(
            i18n_text("Remove from favourites"),
            lambda checked=False,url=current:self.remove_favourite(url))
        remove.setEnabled(not self.clearing and saved)
        home=menu.addAction(i18n_text("Set home page"),self.set_home)
        home.setEnabled(not self.clearing and bool(current))
        if entries:
            menu.addSeparator()
        for item in entries:
            action=menu.addAction(item["title"].replace("&", "&&"),
                                    lambda checked=False,url=item["url"]:self.navigate(url))
            action.setEnabled(not self.clearing)
    def set_cache_controls(self,enabled):
        for widget in (self.address,self.favourites,self.tabs,self.zoom_button,
                       self.home_action,self.refresh_action,self.cache_action,
                       self.settings_action,self.favourites_bar_menu,
                       self.new_tab_action,self.new_window_action):
            widget.setEnabled(enabled)
        self.update_history()
    def clear_cache(self):
        if self.clearing or self._closing:
            return
        self.profile.setProperty("coubicalsClearingCache",True)
        for window in list(self.profile.coubicals_windows):
            window.clearing=True
            window.printing.cancel()
            window.set_cache_controls(False)
            for view in window.views():
                view.stop()
            window.status_bar.showMessage(i18n_text("Clearing cache"))
        self.profile.clearHttpCacheCompleted.connect(self.cache_finished)
        self.profile.clearHttpCache()
    def cache_finished(self):
        profile=self.profile
        profile.clearHttpCacheCompleted.disconnect(self.cache_finished)
        profile.setProperty("coubicalsClearingCache",False)
        origins=list(profile.coubicals_origins)
        profile.coubicals_origins.clear()
        for window in list(profile.coubicals_windows):
            window.clearing=False
            if not window.tabs.count():
                window.new_tab()
            window.set_cache_controls(True)
            window.status_bar.showMessage(i18n_text("Cache cleared"),3000)
        if not self._closing and not self.close_pending:
            selected=self.privacy_ui.privacy_cache_dialog(
                self.overlay or self,origins,profile.coubicals_legacy_inventory,
                self.policy["clear_on_close"])
            self.save_policy(dict(self.policy,clear_on_close=selected))
        for window in list(profile.coubicals_windows):
            if window.close_pending:
                QTimer.singleShot(0,window.close_window)
        browser_retire_if_ready(profile)
    def fullscreen(self):
        if self.overlay is not None:
            self.leave_fullscreen()
            return
        host=self.window()
        root=host.centralWidget() if hasattr(host, "centralWidget") else host
        self.toolbar_layout=self.tool_bar.parentWidget().layout()
        if self.toolbar_layout is None:
            return
        self.toolbar_index=self.toolbar_layout.indexOf(self.tool_bar)
        self.overlay=QWidget(root)
        self.overlay.setStyleSheet("background: palette(window);")
        self.overlay.setGeometry(root.rect())
        layout=QVBoxLayout(self.overlay)
        layout.setContentsMargins(0,0,0,0)
        self.toolbar_layout.removeWidget(self.tool_bar)
        self.work_layout.removeWidget(self.tabs)
        layout.addWidget(self.tool_bar)
        layout.addWidget(self.tabs,1)
        self.overlay_shortcuts=self.make_shortcuts(self.overlay,overlay=True)
        root.installEventFilter(self)
        self.overlay.show()
        self.overlay.raise_()
        self.tool_bar.show()
        self.tabs.show()
        self.full_action.setIcon(self.icon("SP_TitleBarNormalButton"))
        self.full_action.setToolTip(i18n_text("Exit fullscreen"))
        if self.view is not None:
            self.view.setFocus()
    def leave_fullscreen(self,focus=True):
        if self.overlay is None:
            return
        overlay,self.overlay=self.overlay,None
        overlay.parentWidget().removeEventFilter(self)
        for shortcut in self.overlay_shortcuts:
            shortcut.setEnabled(False)
        self.overlay_shortcuts=[]
        overlay.layout().removeWidget(self.tool_bar)
        overlay.layout().removeWidget(self.tabs)
        self.toolbar_layout.insertWidget(self.toolbar_index,self.tool_bar)
        self.work_layout.addWidget(self.tabs)
        self.tool_bar.show()
        self.tabs.show()
        overlay.hide()
        overlay.deleteLater()
        self.full_action.setIcon(self.icon("SP_TitleBarMaxButton"))
        self.full_action.setToolTip(i18n_text("Fullscreen"))
        if focus and self.view is not None:
            self.view.setFocus()
    def set_active(self,active):
        super().set_active(active)
        if not active and getattr(self, "overlay",None) is not None:
            self.leave_fullscreen(focus=False)
    def eventFilter(self,watched,event):
        if (getattr(self, "overlay",None) is not None and
                watched is self.overlay.parentWidget() and event.type() == QEvent.Type.Resize):
            self.overlay.setGeometry(watched.rect())
            self.overlay.raise_()
        return super().eventFilter(watched,event)
    def changeEvent(self,event):
        super().changeEvent(event)
        if event.type() == QEvent.Type.PaletteChange and hasattr(self, "full_action"):
            for action,icon in ((self.back_action, "SP_ArrowBack"),
                                 (self.forward_action, "SP_ArrowForward"),
                                 (self.refresh_action, "SP_BrowserReload"),
                                 (self.cache_action, "SP_TrashIcon"),
                                 (self.full_action, "SP_TitleBarNormalButton" if self.overlay else "SP_TitleBarMaxButton")):
                action.setIcon(self.icon(icon))
            self.home_action.setIcon(self.home_icon())
            self.favourites.setIcon(self.icon("SP_DirIcon"))
    def can_close(self):
        if self.clearing:
            self.close_pending=True
            return False
        return True
    def close_browser(self):
        if self._closing:
            return
        self._closing=True
        self.printing.cancel()
        self.leave_fullscreen(focus=False)
        profile=self.profile
        if self in profile.coubicals_windows:
            profile.coubicals_windows.remove(self)
        if not profile.coubicals_windows and self.policy["clear_on_close"]:
            if browser_profile.instance is profile:
                browser_profile.instance=None
            profile.coubicals_retiring=True
        for view in self.views():
            self.tabs.removeTab(self.tabs.indexOf(view))
            view.stop()
            view.deleteLater()
        browser_retire_if_ready(profile)
    def show_about(self):
        dialogs_information(self,i18n_text("Web browser"),
                                i18n_text("Basic web browser powered by Qt WebEngine"))
def browser_open(manager,path=None):
    if manager is None:
        return None
    try:
        window=manager.open(BrowserWindow())
    except ImportError as error:
        dialogs_warning(getattr(manager, "host",None),
                            i18n_text("Web browser"),
                            i18n_text("Web engine unavailable; run setup") + "\n" + type(error).__name__)
        return None
    except (OSError,RuntimeError):
        dialogs_warning(getattr(manager, "host",None),
                            i18n_text("Web browser"),
                            i18n_text("Browser privacy setup failed; old browser data may remain"))
        return None
    window.navigate(path if path else window.state.browser_home())
    return window
def browser_launch(path=None):
    manager=windows_manager()
    if manager is None:
        return None
    for window in reversed(list(manager.windows)):
        if isinstance(window,BrowserWindow) and not window._closing:
            manager.activate(window)
            if path:
                window.new_tab(path)
            return window
    return browser_open(manager,path)
