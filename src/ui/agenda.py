from PyQt6.QtCore import QDate,QDateTime,QLocale,QPoint,Qt,QTimer
from PyQt6.QtGui import QColor,QTextCharFormat
from PyQt6.QtWidgets import (
    QCalendarWidget,
    QLabel,
    QMenu,
    QPushButton,
    QVBoxLayout,
    QWidget,
    QWidgetAction,
)
from i18n import i18n_culture
from themes import themes_accent
def agenda_locale():
    return QLocale(i18n_culture())
def agenda_clock_text(moment):
    locale=agenda_locale()
    weekday=locale.toString(moment, "ddd").rstrip(".")
    return f"{weekday}. {locale.toString(moment, 'MMM d, HH:mm')}"
def agenda_date_text(date):
    kind=QLocale.FormatType.LongFormat
    return agenda_locale().toString(date,kind)
class AgendaPanel(QWidget):
    def __init__(self,parent=None):
        super().__init__(parent)
        layout=QVBoxLayout(self)
        self.heading=QLabel()
        self.heading.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.calendar=QCalendarWidget()
        self.calendar.setVerticalHeaderFormat(
            QCalendarWidget.VerticalHeaderFormat.ISOWeekNumbers
        )
        self.calendar.setSelectionMode(
            QCalendarWidget.SelectionMode.NoSelection
        )
        self.marked=QDate()
        layout.addWidget(self.heading)
        layout.addWidget(self.calendar)
    def mark_today(self,today):
        style=QTextCharFormat()
        style.setBackground(QColor(themes_accent()))
        style.setForeground(QColor("#ffffff"))
        blank=QTextCharFormat()
        self.calendar.setDateTextFormat(self.marked,blank)
        self.calendar.setDateTextFormat(today,style)
        self.marked=today
    def reset(self):
        today=QDate.currentDate()
        self.calendar.setLocale(agenda_locale())
        self.calendar.setFirstDayOfWeek(Qt.DayOfWeek.Monday)
        self.calendar.setCurrentPage(today.year(),today.month())
        self.heading.setText(agenda_date_text(today))
        self.mark_today(today)
class AgendaButton(QPushButton):
    def __init__(self,parent=None):
        super().__init__(parent)
        self.panel=None
        self.menu_holder=None
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.clicked.connect(lambda checked=False:self.open_panel())
        self.timer=QTimer(self)
        self.timer.timeout.connect(self.refresh)
        self.timer.start(1000)
        self.refresh()
    def refresh(self):
        self.setText(agenda_clock_text(QDateTime.currentDateTime()))
    def build_panel(self):
        self.menu_holder=QMenu(self.window())
        self.panel=AgendaPanel()
        action=QWidgetAction(self.menu_holder)
        action.setDefaultWidget(self.panel)
        self.menu_holder.addAction(action)
    def open_panel(self):
        if self.menu_holder is None:
            self.build_panel()
        self.panel.reset()
        from panel import panel_popup_position
        self.menu_holder.popup(panel_popup_position(
            self,self.menu_holder.sizeHint(),right=True))
def agenda_setup(taskbar):
    button=AgendaButton()
    taskbar.add_item("agenda",button)
    return button
