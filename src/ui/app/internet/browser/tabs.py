from ui.tabs import CoubicalsTabBar,CoubicalsTabs
class BrowserTabBar(CoubicalsTabBar):
    pass
class BrowserTabs(CoubicalsTabs):
    bar_type=BrowserTabBar
    def __init__(self,parent=None):
        super().__init__(parent,new_label="New tab")
