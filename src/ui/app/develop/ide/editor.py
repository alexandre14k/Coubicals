import codecs
import hashlib
import importlib.util
import re
import sys
from pathlib import Path
from PyQt6.QtCore import QIODevice,QRect,Qt,QSaveFile,QSize,QPointF,pyqtSignal
from PyQt6.QtGui import QColor,QFontMetricsF,QPainter,QPalette,QSyntaxHighlighter,QTextCursor,QTextFormat,QKeySequence
from PyQt6.QtWidgets import QApplication,QPlainTextEdit,QTextEdit,QWidget
from fonts import fonts_fixed
SUFFIXES={
    ".c":"C", ".h":"C", ".cpp":"C++", ".hpp":"C++", ".cc":"C++",
    ".cxx":"C++", ".hh":"C++", ".hxx":"C++", ".mk":"Makefile",
    ".lua":"Lua", ".md":"Markdown", ".markdown":"Markdown", ".yaml":"YAML",
    ".yml":"YAML", ".ini":"INI", ".cfg":"INI", ".toml":"TOML",
    ".rst":"reStructuredText", ".rs":"Rust", ".java":"Java", ".js":"JavaScript",
    ".mjs":"JavaScript", ".cjs":"JavaScript", ".css":"CSS", ".html":"HTML",
    ".htm":"HTML", ".php":"PHP", ".py":"Python", ".pyw":"Python",
    ".pl":"Perl", ".pm":"Perl", ".zig":"Zig", ".xml":"XML", ".svg":"SVG",
}
LEGACY={"Python":"python","JavaScript":"js","PHP":"php","HTML":"html",
          "XML":"html","SVG":"html","CSS":"css","Markdown":"md",
          "reStructuredText":"rst","YAML":"yaml","INI":"ini","TOML":"toml"}
WORDS={
    "C":"auto break case char const continue default do double else enum extern float for goto if inline int long register restrict return short signed sizeof static struct switch typedef union unsigned void volatile while",
    "C++":"alignas alignof auto bool break case catch char class concept const constexpr consteval continue decltype default delete do double else enum explicit export extern false float for friend if inline int long mutable namespace new noexcept nullptr operator private protected public requires return short signed sizeof static struct switch template this throw true try typedef typename union unsigned using virtual void volatile while",
    "Rust":"as async await break const continue crate dyn else enum extern false fn for if impl in let loop match mod move mut pub ref return self Self static struct super trait true type unsafe use where while",
    "Java":"abstract assert boolean break byte case catch char class const continue default do double else enum extends final finally float for goto if implements import instanceof int interface long native new null package private protected public record return sealed short static strictfp super switch synchronized this throw throws transient true false try var void volatile while",
    "Lua":"and break do else elseif end false for function goto if in local nil not or repeat return then true until while",
    "Perl":"my our local state sub use no package if elsif else unless while until for foreach continue last next redo return given when default die eval print say shift undef",
    "Zig":"addrspace align allowzero and anyframe anytype asm async await break catch comptime const continue defer else enum errdefer error export extern fn for if inline noalias nosuspend opaque or orelse packed pub resume return linksection struct suspend switch test threadlocal try union unreachable usingnamespace var volatile while",
    "Makefile":"define endef ifdef ifndef ifeq ifneq else endif include override export unexport vpath",
}
def language_for(path):
    if path is None:
        return None
    path=Path(path)
    if path.name.casefold() in {"makefile","gnumakefile"}:
        return "Makefile"
    return SUFFIXES.get(path.suffix.casefold())
def filters():
    return ["*"+suffix for suffix in sorted(SUFFIXES)] + ["Makefile","makefile","GNUmakefile"]
def syntax_model():
    key="coubicals_ide_shared_syntax"
    if key not in sys.modules:
        path=Path(__file__).resolve().parents[2]/"utility"/"texteditor"/"syntax.py"
        spec=importlib.util.spec_from_file_location(key,path)
        module=importlib.util.module_from_spec(spec)
        sys.modules[key]=module
        try:
            spec.loader.exec_module(module)
        except Exception:
            sys.modules.pop(key,None)
            raise
    return sys.modules[key]
def grammar(language):
    base=syntax_model()
    if language in LEGACY:
        name=LEGACY[language]
        return base.texteditor_syntax_spans(name),base.texteditor_syntax_tokens(name)
    if language not in WORDS:
        return [],[]
    comments={"Lua":r"--.*","Perl":r"#.*","Makefile":r"#.*"}
    spans=[]
    tokens=[]
    if language=="Lua":
        spans=[(r"--\[\[","]]","comment"),(r"\[\[","]]","string")]
    elif language not in ("Perl","Makefile"):
        spans=[(r"/\*","*/","comment")]
    if language in ("C","C++"):
        tokens.append(("name",r"^\s*#\s*\w+"))
    if language=="Makefile":
        tokens.extend([("name",r"\$\([^)]+\)|\$\{[^}]+\}|\$[@<^?*]"),
                       ("keyword",r"^[^\s:#=]+(?=\s*:)")])
    if language=="Perl":
        tokens.append(("name",r"[$@%]\w+"))
    tokens+=base.texteditor_syntax_code(WORDS[language],comments.get(language,r"//.*"))
    tokens.append(("name",r"\b[A-Za-z_]\w*(?=\s*\()"))
    return spans,tokens
class SourceHighlighter(QSyntaxHighlighter):
    def __init__(self,document,language):
        super().__init__(document)
        base=syntax_model()
        self.formats={kind:base.texteditor_syntax_format(color)
                      for kind,color in base.texteditor_syntax_colors("dark").items()}
        self.set_language(language)
    def set_colors(self,colors):
        base=syntax_model()
        self.formats={kind:base.texteditor_syntax_format(color)
                      for kind,color in colors.items()}
        self.rehighlight()
    def set_language(self,language):
        self.language=language
        self.spans,self.tokens=grammar(language)
        self.pattern=syntax_model().texteditor_syntax_pattern(self.spans,self.tokens)
        self.rehighlight()
    def highlightBlock(self,text):
        self.setCurrentBlockState(0)
        if self.pattern is None:
            return
        offsets=[0]
        if not text.isascii():
            for char in text:
                offsets.append(offsets[-1]+(2 if ord(char)>0xffff else 1))
        def paint(start,end,kind):
            a,b=(offsets[start],offsets[end]) if len(offsets)>1 else (start,end)
            self.setFormat(a,b-a,self.formats[kind])
        pos,state=0,self.previousBlockState()
        while pos<=len(text):
            if 1<=state<=len(self.spans):
                _,closer,kind=self.spans[state-1]
                end=text.find(closer,pos)
                if end<0:
                    paint(pos,len(text),kind)
                    self.setCurrentBlockState(state)
                    return
                end+=len(closer)
                paint(pos,end,kind)
                pos,state=end,0
                continue
            match=self.pattern.search(text,pos)
            if not match:
                return
            group=match.lastgroup
            index=int(group[1:])
            if group.startswith("s"):
                paint(match.start(),match.end(),self.spans[index][2])
                state=index+1
            else:
                paint(match.start(),match.end(),self.tokens[index][0])
            pos=max(match.start()+1,match.end())
def read_source(path):
    with Path(path).open("rb") as stream:
        raw=stream.read(10*2**20+1)
    if len(raw)>10*2**20:
        raise ValueError("File is too large")
    if raw.startswith((codecs.BOM_UTF32_LE,codecs.BOM_UTF32_BE)):
        raise ValueError("Not a text file")
    bom,encoding=b"","utf-8"
    for marker,codec in ((codecs.BOM_UTF8,"utf-8"),(codecs.BOM_UTF16_LE,"utf-16-le"),(codecs.BOM_UTF16_BE,"utf-16-be")):
        if raw.startswith(marker):
            bom,encoding=marker,codec
            break
    try:
        text=raw[len(bom):].decode(encoding)
    except UnicodeError:
        raise ValueError("Not a text file") from None
    if any((ord(c)<32 or 127<=ord(c)<=159) and c not in "\t\r\n\f" for c in text):
        raise ValueError("Not a text file")
    crlf=text.count("\r\n")
    endings=((text.count("\n")-crlf,"\n"),(crlf,"\r\n"),(text.count("\r")-crlf,"\r"))
    newline=max(endings,key=lambda item:item[0])[1]
    return text.replace("\r\n","\n").replace("\r","\n"),bom,encoding,newline,hashlib.sha256(raw).digest()
def source_digest(path):
    hash_=hashlib.sha256()
    with Path(path).open("rb") as stream:
        for chunk in iter(lambda:stream.read(65536),b""):
            hash_.update(chunk)
    return hash_.digest()
def write_source(path,text,bom,encoding,newline):
    raw=bom+text.replace("\n",newline).encode(encoding)
    target=QSaveFile(str(path))
    target.setDirectWriteFallback(False)
    if not target.open(QIODevice.OpenModeFlag.WriteOnly):
        raise OSError("Cannot save file")
    if target.write(raw)!=len(raw):
        target.cancelWriting()
        raise OSError("Cannot save file")
    if not target.commit():
        raise OSError("Cannot save file")
    return hashlib.sha256(raw).digest()
class Gutter(QWidget):
    def __init__(self,editor):
        super().__init__(editor)
        self.editor=editor
    def sizeHint(self):
        return QSize(self.editor.gutter_width(),0)
    def paintEvent(self,event):
        e=self.editor
        painter=QPainter(self)
        try:
            painter.fillRect(event.rect(),QColor(e.editor_colors["gutter"]))
            block=e.firstVisibleBlock()
            top=e.blockBoundingGeometry(block).translated(e.contentOffset()).top()
            while block.isValid() and top<=event.rect().bottom():
                height=e.blockBoundingRect(block).height()
                if block.isVisible():
                    painter.setPen(QColor(e.editor_colors["foreground" if block==e.textCursor().block() else "muted"]))
                    painter.drawText(QRect(0,round(top),self.width()-6,e.fontMetrics().height()),
                                     Qt.AlignmentFlag.AlignRight,str(block.blockNumber()+1))
                top+=height
                block=block.next()
        finally:
            painter.end()
class SourceEditor(QPlainTextEdit):
    filesDropped=pyqtSignal(object)
    selectionCountChanged=pyqtSignal()
    def __init__(self,path=None):
        super().__init__()
        self.path=path
        self.bom,self.encoding,self.newline,self.digest=b"","utf-8","\n",None
        self.zoom_offset=0
        self.rect_anchor=self.rect_end=None
        self.rect_dragging=False
        self.setProperty("coubicalsFixedFont",True)
        self.setLineWrapMode(QPlainTextEdit.LineWrapMode.NoWrap)
        self.gutter=Gutter(self)
        self.blockCountChanged.connect(self.update_margin)
        self.updateRequest.connect(self.update_gutter)
        self.cursorPositionChanged.connect(self.gutter.update)
        self.highlighter=SourceHighlighter(self.document(),language_for(path))
        self.apply_font()
        self.set_editor_style(dict(background="#272822",foreground="#f8f8f2",
            selection="#ffe66d",selected="#202020",line="#383930",gutter="#30312b",
            muted="#a6a28c",guide="#77796d",syntax=syntax_model().texteditor_syntax_colors("dark")))
        self.cursorPositionChanged.connect(self.refresh_selection)
        self.selectionChanged.connect(self.refresh_selection)
        self.textChanged.connect(self.refresh_selection)
        self.refresh_selection()
    def set_editor_style(self,colors):
        self.editor_colors=colors
        palette=self.palette()
        for role,key in ((QPalette.ColorRole.Base,"background"),(QPalette.ColorRole.Text,"foreground"),
                         (QPalette.ColorRole.Highlight,"selection"),(QPalette.ColorRole.HighlightedText,"selected")):
            palette.setColor(role,QColor(colors[key]))
        self.setPalette(palette)
        self.setStyleSheet("QPlainTextEdit { background:%s; color:%s; selection-background-color:%s; selection-color:%s; }" %
            tuple(colors[k] for k in ("background","foreground","selection","selected")))
        self.highlighter.set_colors(colors["syntax"])
        self.refresh_selection()
        self.gutter.update()
    def refresh_selection(self):
        current=QTextEdit.ExtraSelection()
        current.cursor=QTextCursor(self.textCursor().block())
        current.cursor.movePosition(QTextCursor.MoveOperation.EndOfBlock,QTextCursor.MoveMode.KeepAnchor)
        current.format.setBackground(QColor(self.editor_colors["line"]))
        current.format.setProperty(QTextFormat.Property.FullWidthSelection,True)
        selections=[current]
        for cursor in self.rectangular_ranges():
            extra=QTextEdit.ExtraSelection()
            extra.cursor=cursor
            extra.format.setBackground(QColor(self.editor_colors["selection"]))
            extra.format.setForeground(QColor(self.editor_colors["selected"]))
            selections.append(extra)
        self.setExtraSelections(selections)
        self.viewport().update()
        self.selectionCountChanged.emit()
    def selection_count(self):
        if self.rect_anchor is not None:
            return sum(len(cursor.selectedText()) for cursor in self.rectangular_ranges())
        return len(self.textCursor().selectedText())
    def clear_rectangle(self):
        self.rect_anchor=self.rect_end=None
        self.rect_dragging=False
        self.refresh_selection()
    def text_x(self,point):
        block=self.cursorForPosition(point).block()
        x=point.x()-self.blockBoundingGeometry(block).translated(self.contentOffset()).left()
        return block.blockNumber(),x
    def rectangular_ranges(self):
        if self.rect_anchor is None or self.rect_end is None:
            return []
        lo,hi=sorted((self.rect_anchor[0],self.rect_end[0]))
        left,right=sorted((self.rect_anchor[1],self.rect_end[1]))
        ranges=[]
        for row in range(max(0,lo),min(hi+1,self.blockCount())):
            block=self.document().findBlockByNumber(row)
            self.document().documentLayout().blockBoundingRect(block)
            line=block.layout().lineAt(0)
            if not line.isValid():
                continue
            cursor=QTextCursor(block)
            cursor.setPosition(block.position()+line.xToCursor(left))
            cursor.setPosition(block.position()+line.xToCursor(right),QTextCursor.MoveMode.KeepAnchor)
            ranges.append(cursor)
        return ranges
    def mousePressEvent(self,event):
        self.clear_rectangle()
        modifiers=Qt.KeyboardModifier.ControlModifier|Qt.KeyboardModifier.AltModifier
        if event.button()==Qt.MouseButton.LeftButton and event.modifiers() & modifiers==modifiers:
            point=event.position().toPoint()
            self.setTextCursor(self.cursorForPosition(point))
            self.rect_anchor=self.rect_end=self.text_x(point)
            self.rect_dragging=True
            self.refresh_selection()
            event.accept()
            return
        super().mousePressEvent(event)
    def mouseMoveEvent(self,event):
        if self.rect_dragging:
            self.rect_end=self.text_x(event.position().toPoint())
            self.refresh_selection()
            event.accept()
            return
        super().mouseMoveEvent(event)
    def mouseReleaseEvent(self,event):
        if self.rect_dragging and event.button()==Qt.MouseButton.LeftButton:
            self.rect_end=self.text_x(event.position().toPoint())
            self.rect_dragging=False
            self.refresh_selection()
            event.accept()
            return
        super().mouseReleaseEvent(event)
    def copy(self):
        if self.rect_anchor is None:
            return super().copy()
        QApplication.clipboard().setText("\n".join(c.selectedText() for c in self.rectangular_ranges()))
    def replace_rectangle(self,text):
        ranges=self.rectangular_ranges()
        self.clear_rectangle()
        if not ranges:
            return
        rows=text.split("\n")
        transaction=QTextCursor(self.document())
        transaction.beginEditBlock()
        try:
            for index in reversed(range(len(ranges))):
                ranges[index].insertText(rows[index%len(rows)])
        finally:
            transaction.endEditBlock()
    def cut(self):
        if self.rect_anchor is None:
            return super().cut()
        self.copy()
        self.replace_rectangle("")
    def paste(self):
        if self.rect_anchor is None:
            return super().paste()
        self.replace_rectangle(QApplication.clipboard().text())
    def paintEvent(self,event):
        super().paintEvent(event)
        painter=QPainter(self.viewport())
        try:
            painter.setPen(Qt.PenStyle.NoPen)
            block=self.firstVisibleBlock()
            while block.isValid():
                geom=self.blockBoundingGeometry(block).translated(self.contentOffset())
                if geom.top()>event.rect().bottom():
                    break
                line=block.layout().lineAt(0)
                if line.isValid() and block.isVisible():
                    painter.setBrush(QColor(self.editor_colors["guide"]))
                    for index,char in enumerate(block.text()):
                        if char not in (" ","\t"):
                            break
                        if char!=" ":
                            continue
                        x1,x2=line.cursorToX(index),line.cursorToX(index+1)
                        if isinstance(x1,tuple):x1=x1[0]
                        if isinstance(x2,tuple):x2=x2[0]
                        painter.drawEllipse(QPointF(geom.left()+(x1+x2)/2,geom.top()+line.height()/2),1.2,1.2)
                block=block.next()
        finally:
            painter.end()
    def apply_font(self):
        font=fonts_fixed()
        font.setPointSize(max(6,min(48,font.pointSize()+self.zoom_offset)))
        self.setFont(font)
        self.document().setDefaultFont(font)
        self.gutter.setFont(font)
        self.setTabStopDistance(4*QFontMetricsF(font).horizontalAdvance(" "))
        self.update_margin()
    def gutter_width(self):
        return 14+self.fontMetrics().horizontalAdvance("9")*len(str(max(1,self.blockCount())))
    def update_margin(self,*args):
        self.setViewportMargins(self.gutter_width(),0,0,0)
        rect=self.contentsRect()
        self.gutter.setGeometry(rect.left(),rect.top(),self.gutter_width(),rect.height())
        self.gutter.update()
    def update_gutter(self,rect,dy):
        if dy:
            self.gutter.scroll(0,dy)
        else:
            self.gutter.update(0,rect.y(),self.gutter.width(),rect.height())
    def resizeEvent(self,event):
        super().resizeEvent(event)
        self.update_margin()
    def wheelEvent(self,event):
        if event.modifiers() & Qt.KeyboardModifier.ControlModifier:
            if event.angleDelta().y():
                self.zoom_offset+=1 if event.angleDelta().y()>0 else -1
                self.zoom_offset=max(-42,min(42,self.zoom_offset))
                self.apply_font()
            event.accept()
        else:
            super().wheelEvent(event)
    def keyPressEvent(self,event):
        key=event.key()
        modifiers=Qt.KeyboardModifier.ControlModifier|Qt.KeyboardModifier.AltModifier
        arrows=(Qt.Key.Key_Left,Qt.Key.Key_Right,Qt.Key.Key_Up,Qt.Key.Key_Down)
        if event.modifiers() & modifiers==modifiers and key in arrows:
            if self.rect_anchor is None:
                self.rect_anchor=self.rect_end=self.text_x(self.cursorRect().topLeft())
            row,x=self.rect_end
            if key in arrows[:2]:
                x=max(0,x+self.fontMetrics().horizontalAdvance(" ")*(-1 if key==arrows[0] else 1))
            else:
                row=max(0,min(self.blockCount()-1,row+(-1 if key==arrows[2] else 1)))
            self.rect_end=row,x
            self.refresh_selection()
            event.accept()
            return
        if self.rect_anchor is not None:
            for shortcut,method in ((QKeySequence.StandardKey.Copy,self.copy),
                                    (QKeySequence.StandardKey.Cut,self.cut),
                                    (QKeySequence.StandardKey.Paste,self.paste)):
                if event.matches(shortcut):
                    method()
                    return
            if key in (Qt.Key.Key_Delete,Qt.Key.Key_Backspace):
                self.replace_rectangle("")
                return
            if event.text().isprintable() and not event.modifiers() & (Qt.KeyboardModifier.ControlModifier|Qt.KeyboardModifier.AltModifier):
                self.replace_rectangle(event.text())
                return
            self.clear_rectangle()
            if key==Qt.Key.Key_Escape:
                return
        if event.key() in (Qt.Key.Key_Return,Qt.Key.Key_Enter) and not event.modifiers():
            cursor=self.textCursor()
            before=cursor.block().text()[:cursor.positionInBlock()]
            indent=re.match(r"\s*",before).group()
            cursor.insertText("\n"+indent)
            self.setTextCursor(cursor)
            return
        super().keyPressEvent(event)
    def dragEnterEvent(self,event):
        if event.mimeData().hasUrls() and event.possibleActions() & Qt.DropAction.CopyAction:
            if any(url.isLocalFile() for url in event.mimeData().urls()):
                event.setDropAction(Qt.DropAction.CopyAction)
                event.accept()
                return
        super().dragEnterEvent(event)
    def dragMoveEvent(self,event):
        if event.mimeData().hasUrls() and event.possibleActions() & Qt.DropAction.CopyAction:
            if any(url.isLocalFile() for url in event.mimeData().urls()):
                event.setDropAction(Qt.DropAction.CopyAction)
                event.accept()
                return
        super().dragMoveEvent(event)
    def dropEvent(self,event):
        if event.mimeData().hasUrls() and event.possibleActions() & Qt.DropAction.CopyAction:
            paths=[Path(url.toLocalFile()) for url in event.mimeData().urls() if url.isLocalFile()]
            if paths:
                event.setDropAction(Qt.DropAction.CopyAction)
                event.accept()
                self.filesDropped.emit(paths)
                return
        super().dropEvent(event)
    def load(self,path):
        text,self.bom,self.encoding,self.newline,self.digest=read_source(path)
        self.path=Path(path).resolve()
        self.setPlainText(text)
        self.highlighter.set_language(language_for(self.path))
        self.document().setModified(False)
    def save(self,path):
        self.digest=write_source(path,self.toPlainText(),self.bom,self.encoding,self.newline)
        self.path=Path(path).resolve()
        self.highlighter.set_language(language_for(self.path))
        self.document().setModified(False)
