import importlib.util
import sys
import time
from pathlib import Path
from PyQt6.QtCore import QPointF,QRectF,Qt,QTimer,QSize
from PyQt6.QtGui import QColor,QFont,QPainter,QPalette,QPen
from PyQt6.QtWidgets import (
    QCheckBox,QComboBox,QGridLayout,QHBoxLayout,QLabel,
    QPushButton,QVBoxLayout,QWidget,
)
from dialogs import DialogsMessage
from i18n import i18n_app,i18n_subscribe,i18n_unsubscribe
from windows import WindowsFrame,windows_manager
i18n_text=i18n_app("game/numbers")
def numbers_puzzle_module():
    name= "coubicals_numbers_puzzle"
    if name not in sys.modules:
        path=Path(__file__).with_name("numbers") / "puzzle.py"
        spec=importlib.util.spec_from_file_location(name,path)
        module=importlib.util.module_from_spec(spec)
        sys.modules[name]=module
        try:
            spec.loader.exec_module(module)
        except Exception:
            sys.modules.pop(name,None)
            raise
    return sys.modules[name]
class NumbersBoard(QWidget):
    def __init__(self,owner):
        super().__init__(owner)
        self.owner=owner
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setMinimumSize(180,180)
    def sizeHint(self):
        return QSize(380,380)
    def board_rect(self):
        side=max(0,min(self.width(),self.height()) - 6)
        return QRectF((self.width() - side) / 2,
                      (self.height() - side) / 2,side,side)
    def mousePressEvent(self,event):
        if event.button() != Qt.MouseButton.LeftButton:
            return super().mousePressEvent(event)
        area=self.board_rect()
        point=event.position()
        if area.width() and area.contains(point):
            col=min(8,int((point.x() - area.x()) * 9 / area.width()))
            row=min(8,int((point.y() - area.y()) * 9 / area.height()))
            self.owner.select(row * 9 + col)
            self.setFocus()
        event.accept()
    def keyPressEvent(self,event):
        key=event.key()
        row,col=divmod(self.owner.selected,9)
        arrows={
            Qt.Key.Key_Left:(row,max(0,col - 1)),
            Qt.Key.Key_Right:(row,min(8,col + 1)),
            Qt.Key.Key_Up:(max(0,row - 1),col),
            Qt.Key.Key_Down:(min(8,row + 1),col),
        }
        if event.modifiers() & (Qt.KeyboardModifier.ControlModifier |
                                Qt.KeyboardModifier.AltModifier |
                                Qt.KeyboardModifier.MetaModifier):
            return super().keyPressEvent(event)
        if key in arrows:
            row,col=arrows[key]
            self.owner.select(row * 9 + col)
        elif event.text() in tuple("123456789"):
            self.owner.enter(int(event.text()))
        elif key in (Qt.Key.Key_Delete,Qt.Key.Key_Backspace,Qt.Key.Key_0):
            self.owner.enter(0)
        else:
            return super().keyPressEvent(event)
        event.accept()
    def paintEvent(self,event):
        game=self.owner.game
        if game is None:
            return
        area=self.board_rect()
        step=area.width() / 9
        if step <= 0:
            return
        palette=self.palette()
        base=palette.color(QPalette.ColorRole.Base)
        text=palette.color(QPalette.ColorRole.Text)
        dark=base.lightness() < 128
        given_bg=QColor("#343a42" if dark else "#e7ebf0")
        peer_bg=QColor("#243b50" if dark else "#e4f0ff")
        blue=QColor("#99ccff" if dark else "#1759a3")
        error_bg=QColor("#632d34" if dark else "#ffd7d9")
        error_text=QColor("#ffb5b8" if dark else "#9d1727")
        grid=QColor("#69737c" if dark else "#adb5be")
        chosen=self.owner.selected
        related=self.owner.model.PEERS[chosen]
        errors=game.conflicts | self.owner.checked
        painter=QPainter(self)
        try:
            for index in range(81):
                row,col=divmod(index,9)
                rect=QRectF(area.x() + col * step,area.y() + row * step,
                              step,step)
                background=given_bg if game.puzzle[index] else base
                if index in related:
                    background=peer_bg
                if index in errors:
                    background=error_bg
                painter.fillRect(rect,background)
                value=game.values[index]
                if value:
                    font=QFont(self.font())
                    font.setPixelSize(max(8,int(step * 0.53)))
                    font.setBold(bool(game.puzzle[index]))
                    painter.setFont(font)
                    painter.setPen(error_text if index in errors else
                                   text if game.puzzle[index] else blue)
                    painter.drawText(rect,int(Qt.AlignmentFlag.AlignCenter),str(value))
                elif game.notes[index]:
                    font=QFont(self.font())
                    font.setPixelSize(max(7,int(step / 4)))
                    font.setBold(False)
                    painter.setFont(font)
                    painter.setPen(text)
                    for note in game.notes[index]:
                        nr,nc=divmod(note - 1,3)
                        tiny=QRectF(rect.x() + nc * step / 3,
                                      rect.y() + nr * step / 3,step / 3,step / 3)
                        painter.drawText(tiny,int(Qt.AlignmentFlag.AlignCenter),str(note))
            for i in range(10):
                painter.setPen(QPen(text if i % 3 == 0 else grid,
                                    2 if i % 3 == 0 else 1))
                x=area.x() + i * step
                y=area.y() + i * step
                painter.drawLine(QPointF(x,area.top()),QPointF(x,area.bottom()))
                painter.drawLine(QPointF(area.left(),y),QPointF(area.right(),y))
            row,col=divmod(chosen,9)
            selected=QRectF(area.x() + col * step,area.y() + row * step,
                              step,step).adjusted(2,2,-2,-2)
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.setPen(QPen(blue,3))
            painter.drawRect(selected)
        finally:
            painter.end()
class NumbersWindow(WindowsFrame):
    icon_name= "computer"
    _coubicals_i18n_route= "game/numbers"
    def __init__(self):
        super().__init__(i18n_text("Number Place"))
        self.model=numbers_puzzle_module()
        self.game=None
        self.selected=0
        self.checked=set()
        self.feedback= ""
        self.started=time.monotonic()
        self.finished=None
        self.resize(490,570)
        page=QWidget()
        layout=QVBoxLayout(page)
        layout.setContentsMargins(6,6,6,6)
        layout.setSpacing(5)
        top=QHBoxLayout()
        self.difficulty_label=QLabel()
        self.difficulty=QComboBox()
        for key in self.model.CLUES:
            self.difficulty.addItem(i18n_text(key),key)
        self.difficulty.setCurrentIndex(1)
        self.new_button=QPushButton()
        self.new_button.clicked.connect(self.request_new)
        top.addWidget(self.difficulty_label)
        top.addWidget(self.difficulty,1)
        top.addWidget(self.new_button)
        layout.addLayout(top)
        self.board=NumbersBoard(self)
        layout.addWidget(self.board,1)
        self.pencil=QCheckBox()
        self.pencil.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        layout.addWidget(self.pencil)
        keypad=QGridLayout()
        for value in range(1,10):
            button=QPushButton(str(value))
            button.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            button.clicked.connect(lambda checked=False,n=value:self.enter(n))
            keypad.addWidget(button,0,value - 1)
        layout.addLayout(keypad)
        bottom=QGridLayout()
        self.buttons={}
        for index,(key,callback) in enumerate((
            ("Erase",lambda:self.enter(0)),("Undo",self.undo),
            ("Redo",self.redo),("Hint",self.hint),("Check puzzle",self.check),
        )):
            button=QPushButton()
            button.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            button.clicked.connect(callback)
            bottom.addWidget(button,index // 3,index % 3)
            self.buttons[key]=button
        layout.addLayout(bottom)
        self.set_work(page)
        self.add_action("File", "New game",self.request_new)
        self.add_action("File", "Restart puzzle",self.request_restart)
        self.add_action("File", "Close",self.close_window)
        self.undo_action=self.add_action("Edit", "Undo",self.undo)
        self.redo_action=self.add_action("Edit", "Redo",self.redo)
        self.add_action("Edit", "Hint",self.hint)
        self.add_action("Edit", "Check puzzle",self.check)
        self.clock=QTimer(self)
        self.clock.timeout.connect(self.update_status)
        i18n_subscribe(self.refresh_translation)
        self.closed.connect(lambda:i18n_unsubscribe(self.refresh_translation))
        self.new_game()
        self.refresh_translation()
    def refresh_translation(self):
        self.set_title(i18n_text("Number Place"))
        self.difficulty_label.setText(i18n_text("Difficulty"))
        self.new_button.setText(i18n_text("New game"))
        self.pencil.setText(i18n_text("Pencil notes"))
        for index in range(self.difficulty.count()):
            self.difficulty.setItemText(index,i18n_text(self.difficulty.itemData(index)))
        for key,button in self.buttons.items():
            button.setText(i18n_text(key))
        self.board.setToolTip(i18n_text("Select a cell and enter 1–9"))
        self.update_status()
    def confirm(self,callback):
        if (self.game is None or self.game.solved or
                (tuple(self.game.values) == self.game.puzzle and not any(self.game.notes))):
            callback()
            return
        DialogsMessage(self,i18n_text("Number Place"),
                       i18n_text("Discard current game?"),True).launch(
            lambda accepted:callback() if accepted else None)
    def request_new(self):
        self.confirm(self.new_game)
    def request_restart(self):
        self.confirm(self.restart)
    def new_game(self):
        puzzle,solution=self.model.generate(self.difficulty.currentData())
        self.game=self.model.NumbersGame(puzzle,solution)
        self.restart()
    def restart(self):
        self.game.restart()
        self.selected=next(i for i,value in enumerate(self.game.puzzle) if not value)
        self.started=time.monotonic()
        self.finished=None
        self.checked.clear()
        self.feedback= ""
        self.pencil.setChecked(False)
        self.clock.start(500)
        self.refresh()
        self.board.setFocus()
    def select(self,index):
        self.selected=index
        self.board.update()
    def enter(self,value):
        if self.game.change(self.selected,value,self.pencil.isChecked()):
            self.edited()
        self.board.setFocus()
    def undo(self):
        index=self.game.undo()
        if index is not None:
            self.selected=index
            self.edited()
        self.board.setFocus()
    def redo(self):
        index=self.game.redo()
        if index is not None:
            self.selected=index
            self.edited()
        self.board.setFocus()
    def hint(self):
        index=self.game.hint(self.selected)
        if index is not None:
            self.selected=index
            self.edited()
        self.board.setFocus()
    def check(self):
        self.checked=self.game.mistakes
        self.feedback=("Puzzle solved!" if self.game.solved else
                         "Incorrect entries highlighted" if self.checked else
                         "No mistakes so far")
        self.refresh()
        self.board.setFocus()
    def edited(self):
        self.checked.clear()
        self.feedback= ""
        now=time.monotonic()
        if self.game.solved:
            self.finished=now
            self.feedback= "Puzzle solved!"
            self.clock.stop()
        elif self.finished is not None:
            self.started += now - self.finished
            self.finished=None
            self.clock.start(500)
        self.refresh()
    def refresh(self):
        self.buttons["Undo"].setEnabled(bool(self.game.undo_stack))
        self.buttons["Redo"].setEnabled(bool(self.game.redo_stack))
        self.undo_action.setEnabled(bool(self.game.undo_stack))
        self.redo_action.setEnabled(bool(self.game.redo_stack))
        self.buttons["Hint"].setEnabled(not self.game.solved)
        self.board.update()
        self.update_status()
    def update_status(self):
        if self.game is None:
            return
        seconds=int((self.finished if self.finished is not None
                       else time.monotonic()) - self.started)
        minutes,seconds=divmod(seconds,60)
        message = f"{i18n_text('Time')}: {minutes:02d}:{seconds:02d}"
        if self.feedback:
            message += "  |  " + i18n_text(self.feedback)
        self.status_bar.showMessage(message)
    def show_about(self):
        from ui.appabout import appabout_show
        appabout_show(self, "game/numbers")
def numbers_launch(path=None):
    return windows_manager().open(NumbersWindow())
