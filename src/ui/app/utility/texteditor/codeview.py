from PyQt6.QtCore import QPointF,QRect,QRectF,QSize,Qt
from PyQt6.QtGui import QColor,QFontMetricsF,QPainter
from PyQt6.QtGui import QTextCursor,QTextFormat
from PyQt6.QtWidgets import QPlainTextEdit,QTextEdit,QWidget
from fonts import fonts_fixed
from themes import themes_accent
def texteditor_codeview_clamp(size):
    return min(max(size,6),48)
class TexteditorGutter(QWidget):
    def __init__(self,view):
        super().__init__(view)
        self.view=view
    def sizeHint(self):
        return QSize(self.view.gutter_width(),0)
    def paintEvent(self,event):
        self.view.paint_gutter(event.rect())
class TexteditorCodeview(QPlainTextEdit):
    def __init__(self,parent=None):
        super().__init__(parent)
        self.zoom=0
        self.setProperty("coubicalsFixedFont",True)
        self.gutter=TexteditorGutter(self)
        self.setLineWrapMode(QPlainTextEdit.LineWrapMode.WidgetWidth)
        self.blockCountChanged.connect(self.update_margin)
        self.updateRequest.connect(self.update_gutter)
        self.cursorPositionChanged.connect(self.highlight_line)
        self.apply_font()
        self.highlight_line()
    def apply_font(self):
        font=fonts_fixed()
        size=font.pointSize() + self.zoom
        font.setPointSize(texteditor_codeview_clamp(size))
        self.setFont(font)
        self.document().setDefaultFont(font)
        self.gutter.setFont(font)
        width=QFontMetricsF(font).horizontalAdvance(" ")
        self.setTabStopDistance(width * 4)
        self.update_margin()
    def step_zoom(self,direction):
        base=fonts_fixed().pointSize()
        size=texteditor_codeview_clamp(base + self.zoom + direction)
        self.zoom=size - base
        self.apply_font()
    def reset_zoom(self):
        self.zoom=0
        self.apply_font()
    def line_number(self):
        return self.textCursor().blockNumber() + 1
    def column_number(self):
        return self.textCursor().positionInBlock() + 1
    def raw_text(self):
        return self.document().toRawText().replace("\u2029", "\n")
    def visible_blocks(self):
        block=self.firstVisibleBlock()
        offset=self.contentOffset()
        top=self.blockBoundingGeometry(block).translated(offset).top()
        width=self.viewport().width()
        while block.isValid() and top <= self.viewport().height():
            height=self.blockBoundingRect(block).height()
            if block.isVisible():
                yield block,QRectF(0,top,width,height)
            top += height
            block=block.next()
    def gutter_width(self):
        digits=len(str(max(self.blockCount(),1)))
        metrics=self.gutter.fontMetrics()
        return 12 + metrics.horizontalAdvance("9") * digits
    def update_margin(self,*ignored):
        self.setViewportMargins(self.gutter_width(),0,0,0)
        self.place_gutter()
    def place_gutter(self):
        area=self.contentsRect()
        self.gutter.setGeometry(
            QRect(area.left(),area.top(),
                  self.gutter_width(),area.height())
        )
    def update_gutter(self,rect,scrolled):
        if scrolled:
            self.gutter.scroll(0,scrolled)
        else:
            self.gutter.update(
                0,rect.y(),self.gutter.width(),rect.height()
            )
    def paint_gutter(self,rect):
        painter=QPainter(self.gutter)
        try:
            painter.fillRect(rect,self.palette().alternateBase())
            painter.setPen(self.palette().placeholderText().color())
            height=self.gutter.fontMetrics().height()
            width=self.gutter.width() - 6
            for block,area in self.visible_blocks():
                painter.drawText(
                    QRect(0,round(area.top()),width,height),
                    Qt.AlignmentFlag.AlignRight,
                    str(block.blockNumber() + 1),
                )
        finally:
            painter.end()
    def highlight_line(self):
        color=QColor(themes_accent())
        color.setAlpha(40)
        selection=QTextEdit.ExtraSelection()
        selection.format.setBackground(color)
        selection.format.setProperty(
            QTextFormat.Property.FullWidthSelection,True
        )
        selection.cursor=self.textCursor()
        selection.cursor.clearSelection()
        self.setExtraSelections([selection])
    def column_x(self,column):
        metrics=QFontMetricsF(self.font())
        margin=self.document().documentMargin()
        start=self.contentOffset().x() + margin
        return start + metrics.horizontalAdvance(" ") * column
    def paint_limit(self,painter):
        x=round(self.column_x(100))
        painter.setPen(QColor("#e0302a"))
        painter.drawLine(x,0,x,self.viewport().height())
    def paint_dot(self,painter,position):
        cursor=QTextCursor(self.document())
        cursor.setPosition(position)
        rect=self.cursorRect(cursor)
        width=self.fontMetrics().horizontalAdvance(" ")
        center=QPointF(rect.x() + width / 2,rect.center().y())
        painter.drawEllipse(center,1.2,1.2)
    def paint_spaces(self,painter):
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor("#6e6e6e"))
        for block,area in self.visible_blocks():
            text=block.text()
            indent=len(text) - len(text.lstrip(" \t"))
            for index in range(indent):
                if text[index] == " ":
                    self.paint_dot(painter,block.position() + index)
    def paintEvent(self,event):
        super().paintEvent(event)
        painter=QPainter(self.viewport())
        try:
            self.paint_limit(painter)
            self.paint_spaces(painter)
        finally:
            painter.end()
    def resizeEvent(self,event):
        super().resizeEvent(event)
        self.place_gutter()
    def wheelEvent(self,event):
        control=Qt.KeyboardModifier.ControlModifier
        if not event.modifiers() & control:
            super().wheelEvent(event)
            return
        delta=event.angleDelta().y()
        if delta:
            self.step_zoom(1 if delta > 0 else -1)
        event.accept()
