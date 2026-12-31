from PyQt6.QtCore import QTimer,Qt,pyqtSignal
from PyQt6.QtGui import QColor,QTextCharFormat,QTextCursor
from PyQt6.QtWidgets import QApplication,QPlainTextEdit,QTextEdit
from fonts import fonts_fixed
def terminal_color(value,default,scheme=None):
    colors={
        "black": "#202020",
        "red": "#e66b66",
        "green": "#83c66a",
        "brown": "#e2b45a",
        "blue": "#739ee8",
        "magenta": "#c58de0",
        "cyan": "#79c9cf",
        "white": "#e8e8e8",
        "brightblack": "#777777",
        "brightred": "#ff9090",
        "brightgreen": "#b2e89b",
        "brightbrown": "#ffe28a",
        "brightblue": "#9cc2ff",
        "brightmagenta": "#edb5ff",
        "brightcyan": "#b1f1f1",
        "brightwhite": "#ffffff",
    }
    if value == "default":
        return QColor(default)
    value=(scheme if scheme is not None else colors).get(value,value)
    if len(value) == 6 and all(c in "0123456789abcdefABCDEF" for c in value):
        value= "#" + value
    color=QColor(value)
    return color if color.isValid() else QColor(default)
class TerminalView(QPlainTextEdit):
    focused=pyqtSignal()
    def __init__(self,backend,parent=None):
        super().__init__(parent)
        self.backend=backend
        self.session_started=False
        self.session_closed=False
        self.screen=None
        self.stream=None
        self.zoom_offset=0
        self.rendered_rows=[]
        self.rendered_cursor=None
        self.color_scheme=None
        self.setProperty("coubicalsFixedFont",True)
        self.setReadOnly(True)
        self.setUndoRedoEnabled(False)
        self.setFont(fonts_fixed())
        self.document().setDocumentMargin(0)
        self.setLineWrapMode(QPlainTextEdit.LineWrapMode.NoWrap)
        self.setVerticalScrollBarPolicy(
            Qt.ScrollBarPolicy.ScrollBarAlwaysOff
        )
        self.setHorizontalScrollBarPolicy(
            Qt.ScrollBarPolicy.ScrollBarAlwaysOff
        )
        self.setCursorWidth(0)
        self.setStyleSheet(
            "QPlainTextEdit { background: #17191c; color: #e8e8e8;"
            " selection-background-color: #3a5675; border: 1px solid #333940; }"
            "QPlainTextEdit:focus { border-color: #6195d0; }"
        )
        self.render_timer=QTimer(self)
        self.render_timer.setSingleShot(True)
        self.render_timer.setInterval(30)
        self.render_timer.timeout.connect(self.render)
        self.resize_timer=QTimer(self)
        self.resize_timer.setSingleShot(True)
        self.resize_timer.setInterval(80)
        self.resize_timer.timeout.connect(self.resize_terminal)
        backend.received.connect(self.feed)
        backend.failed.connect(self.failure)
        self.apply_font()
    def set_color_scheme(self,scheme):
        self.color_scheme=scheme
        self.setStyleSheet(
            "QPlainTextEdit { background: %s; color: %s;"
            " selection-background-color: %s; selection-color: %s;"
            " border: 1px solid #777777; }"
            "QPlainTextEdit:focus { border-color: #6195d0; }" %
            tuple(scheme[key] for key in ("background", "foreground", "selection", "selected"))
        )
        self.rendered_rows=[]
        self.rendered_cursor=None
        self.render()
    def dimensions(self):
        metrics=self.fontMetrics()
        width=max(metrics.horizontalAdvance("M"),1)
        height=max(metrics.lineSpacing(),1)
        return (
            max(self.viewport().height() // height,2),
            max(self.viewport().width() // width,10),
        )
    def focusInEvent(self,event):
        super().focusInEvent(event)
        self.focused.emit()
    def close_session(self):
        if self.session_closed:
            return
        self.session_closed=True
        self.render_timer.stop()
        self.resize_timer.stop()
        self.stream=None
        self.screen=None
        self.backend.close()
    def start(self):
        if self.session_closed or self.session_started:
            return
        self.session_started=True
        try:
            import pyte
        except ImportError:
            self.failure("Run setup (s) to install pyte.")
            return
        rows,columns=self.dimensions()
        self.screen=pyte.HistoryScreen(columns,rows,history=2000)
        self.stream=pyte.Stream(self.screen)
        self.backend.start(rows,columns)
        if self.screen is not None:
            self.render()
    def failure(self,message):
        self.screen=None
        self.stream=None
        self.render_timer.stop()
        self.setPlainText(str(message))
    def feed(self,text):
        if not self.session_closed and self.stream is not None:
            self.stream.feed(text)
            if not self.render_timer.isActive():
                self.render_timer.start()
    def format_character(self,char):
        style=QTextCharFormat()
        scheme=self.color_scheme or {}
        fg=terminal_color(char.fg,scheme.get("foreground", "#e8e8e8"),scheme.get("ansi"))
        bg=terminal_color(char.bg,scheme.get("background", "#17191c"),scheme.get("ansi"))
        if char.reverse:
            fg,bg=bg,fg
        style.setForeground(fg)
        style.setBackground(bg)
        style.setFontWeight(700 if char.bold else 400)
        style.setFontItalic(char.italics)
        style.setFontUnderline(char.underscore)
        style.setFontStrikeOut(char.strikethrough)
        return style
    def render_row(self,row,cells):
        block=self.document().findBlockByNumber(row)
        if not block.isValid():
            return
        cursor=QTextCursor(block)
        cursor.movePosition(QTextCursor.MoveOperation.StartOfBlock)
        cursor.movePosition(
            QTextCursor.MoveOperation.EndOfBlock,
            QTextCursor.MoveMode.KeepAnchor,
        )
        cursor.removeSelectedText()
        previous=None
        characters=[]
        for char in cells:
            if (
                previous is not None
                and char._replace(data="") != previous._replace(data="")
            ):
                cursor.insertText(
                    "".join(characters),
                    self.format_character(previous),
                )
                characters.clear()
            characters.append(char.data)
            previous=char
        if previous is not None:
            cursor.insertText(
                "".join(characters),
                self.format_character(previous),
            )
    def paint_cursor(self,rows,position):
        y,x,hidden=position
        if hidden or y < 0 or y >= len(rows):
            self.setExtraSelections([])
            return
        block=self.document().findBlockByNumber(y)
        if not block.isValid():
            self.setExtraSelections([])
            return
        prefix= "".join(char.data for char in rows[y][:x])
        length=len(prefix.encode("utf-16-le", "surrogatepass")) // 2
        cursor=QTextCursor(block)
        cursor.setPosition(
            min(block.position() + length,
                block.position() + block.length() - 1)
        )
        cursor.movePosition(
            QTextCursor.MoveOperation.NextCharacter,
            QTextCursor.MoveMode.KeepAnchor,
        )
        selection=QTextEdit.ExtraSelection()
        selection.cursor=cursor
        scheme=self.color_scheme or {}
        selection.format.setBackground(QColor(scheme.get("foreground", "#e8e8e8")))
        selection.format.setForeground(QColor(scheme.get("background", "#17191c")))
        self.setExtraSelections([selection])
    def render(self):
        if self.screen is None:
            return
        screen=self.screen
        rows=[
            tuple(screen.buffer[y][x] for x in range(screen.columns))
            for y in range(screen.lines)
        ]
        cursor_position=(
            screen.cursor.y,
            min(screen.cursor.x,screen.columns - 1),
            bool(getattr(screen.cursor, "hidden",False)),
        )
        same_size=self.document().blockCount() == screen.lines
        if (
            same_size
            and rows == self.rendered_rows
            and cursor_position == self.rendered_cursor
        ):
            return
        self.setUpdatesEnabled(False)
        try:
            if not same_size:
                self.setPlainText("\n" * (screen.lines - 1))
                self.rendered_rows=[]
            for y,cells in enumerate(rows):
                if (
                    y >= len(self.rendered_rows)
                    or cells != self.rendered_rows[y]
                ):
                    self.render_row(y,cells)
            self.rendered_rows=rows
            self.rendered_cursor=cursor_position
            self.paint_cursor(rows,cursor_position)
            self.verticalScrollBar().setValue(0)
            self.horizontalScrollBar().setValue(0)
        finally:
            self.setUpdatesEnabled(True)
        self.viewport().update()
    def resizeEvent(self,event):
        super().resizeEvent(event)
        if hasattr(self, "resize_timer") and not self.session_closed:
            self.resize_timer.start()
    def resize_terminal(self):
        if self.screen is None:
            return
        rows,columns=self.dimensions()
        if (rows,columns) == (self.screen.lines,self.screen.columns):
            return
        self.screen.resize(lines=rows,columns=columns)
        self.backend.resize(rows,columns)
        self.rendered_rows=[]
        self.render_timer.start()
    def apply_font(self):
        font=fonts_fixed()
        base=font.pointSize()
        size=min(max(base + self.zoom_offset,6),48)
        self.zoom_offset=size - base
        font.setPointSize(size)
        if self.font() != font:
            self.setFont(font)
        self.document().setDefaultFont(font)
        self.rendered_rows=[]
        if hasattr(self, "resize_timer") and not self.session_closed:
            self.resize_timer.start()
        if self.screen is not None:
            self.render_timer.start()
    def step_zoom(self,step):
        self.zoom_offset += step
        self.apply_font()
    def reset_zoom(self):
        self.zoom_offset=0
        self.apply_font()
    def paste_terminal(self):
        self.backend.write(QApplication.clipboard().text())
    def keyPressEvent(self,event):
        key=event.key()
        mods=event.modifiers()
        control=bool(mods & Qt.KeyboardModifier.ControlModifier)
        shift=bool(mods & Qt.KeyboardModifier.ShiftModifier)
        if control and shift and key == Qt.Key.Key_C:
            self.copy()
            return
        if control and shift and key == Qt.Key.Key_V:
            self.paste_terminal()
            return
        if control and shift and key == Qt.Key.Key_A:
            self.selectAll()
            return
        codes={
            Qt.Key.Key_Return: "\r",
            Qt.Key.Key_Enter: "\r",
            Qt.Key.Key_Backspace: "\x7f",
            Qt.Key.Key_Tab: "\t",
            Qt.Key.Key_Escape: "\x1b",
            Qt.Key.Key_Up: "\x1b[A",
            Qt.Key.Key_Down: "\x1b[B",
            Qt.Key.Key_Right: "\x1b[C",
            Qt.Key.Key_Left: "\x1b[D",
            Qt.Key.Key_Home: "\x1b[H",
            Qt.Key.Key_End: "\x1b[F",
            Qt.Key.Key_Delete: "\x1b[3~",
            Qt.Key.Key_PageUp: "\x1b[5~",
            Qt.Key.Key_PageDown: "\x1b[6~",
        }
        if control and Qt.Key.Key_A <= key <= Qt.Key.Key_Z:
            data=chr(key - Qt.Key.Key_A + 1)
        else:
            data=codes.get(key,event.text())
        if data:
            self.backend.write(data)
            event.accept()
    def wheelEvent(self,event):
        if event.modifiers() & Qt.KeyboardModifier.ControlModifier:
            self.step_zoom(1 if event.angleDelta().y() > 0 else -1)
            event.accept()
            return
        if self.screen is not None and event.angleDelta().y():
            if event.angleDelta().y() > 0:
                self.screen.prev_page()
            else:
                self.screen.next_page()
            self.render()
            event.accept()
            return
        super().wheelEvent(event)
