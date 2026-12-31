from PyQt6.QtCore import Qt
from PyQt6.QtGui import QActionGroup
from PyQt6.QtWidgets import QPushButton
from core import core_instance
from i18n import (
    i18n_cultures,
    i18n_culture,
    i18n_set_culture,
    i18n_text,
)
from menu import MenuApps,MenuModel,MenuPlaces
from retranslate import retranslate_tree,retranslate_window
from windows import windows_manager
class KeyboardButton(QPushButton):
    def __init__(self,taskbar):
        super().__init__()
        self.taskbar=taskbar
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.menu_model=self.build_menu()
        self.clicked.connect(
            lambda checked=False:self.menu_model.popup_above(self)
        )
        self.show_culture()
    def build_menu(self):
        menu=MenuModel(self.taskbar.window())
        group=QActionGroup(menu)
        for code,label in i18n_cultures().items():
            action=menu.add_entry(
                label,lambda code=code:self.select(code)
            )
            action.setCheckable(True)
            action.setChecked(code == i18n_culture())
            group.addAction(action)
        return menu
    def check_culture(self):
        label=i18n_cultures()[i18n_culture()]
        for action in self.menu_model.actions():
            action.setChecked(action.text() == label)
    def wheelEvent(self,event):
        delta=event.angleDelta().y()
        codes=list(i18n_cultures())
        if delta:
            step=-1 if delta > 0 else 1
            index=codes.index(i18n_culture()) + step
            self.select(codes[index % len(codes)])
        event.accept()
    def show_culture(self):
        self.check_culture()
        code=i18n_culture()
        self.setText(code.upper())
        self.setToolTip(i18n_cultures()[code])
    def select(self,code):
        old=i18n_culture()
        i18n_set_culture(code)
        self.show_culture()
        self.retranslate()
        self.retranslate_apps(old)
        core_instance().post("culture",code)
    def retranslate(self):
        bar=self.taskbar
        window=bar.window()
        bar.apps_button.setText(i18n_text("apps"))
        bar.places_button.setText(i18n_text("places"))
        bar.fullscreen_button.setToolTip(i18n_text("Fullscreen"))
        bar.apps_menu.deleteLater()
        bar.places_menu.deleteLater()
        bar.apps_menu=MenuApps(window)
        bar.places_menu=MenuPlaces(window)
        window.desktop.update()
    def retranslate_apps(self,old):
        retranslate_tree(self.taskbar.areas["tasktray"],old)
        for window in windows_manager().windows:
            retranslate_window(window,old)
def keyboard_setup(taskbar):
    button=KeyboardButton(taskbar)
    taskbar.add_item("keyboard",button)
    return button