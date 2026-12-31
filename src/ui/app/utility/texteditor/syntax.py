import re
from pathlib import Path
from PyQt6.QtCore import QEvent,QTimer
from PyQt6.QtGui import (
    QColor,QPalette,QSyntaxHighlighter,QTextCharFormat,
)
from PyQt6.QtWidgets import QApplication,QPlainTextEdit,QTextEdit
from session import session_get
def texteditor_syntax_suffixes():
    return {
        ".php": "php", ".js": "js", ".mjs": "js", ".html": "html",
        ".htm": "html", ".css": "css", ".py": "python",
        ".pyw": "python", ".sh": "bash", ".bash": "bash",
        ".md": "md", ".rst": "rst", ".ini": "ini", ".cfg": "ini",
        ".toml": "toml", ".yaml": "yaml", ".yml": "yaml",
    }
def texteditor_syntax_shebang(text):
    first=text.split("\n",1)[0]
    if not first.startswith("#!"):
        return None
    for word,language in (
        ("python", "python"),("sh", "bash"),
        ("node", "js"),("php", "php"),
    ):
        if word in first:
            return language
    return None
def texteditor_syntax_language(path,text):
    suffix=Path(path).suffix.lower() if path else ""
    language=texteditor_syntax_suffixes().get(suffix)
    return language or texteditor_syntax_shebang(text)
def texteditor_syntax_words(words):
    return r"\b(?:" + "|".join(words.split()) + r")\b"
def texteditor_syntax_string():
    return r""""(?:\\.|[^"\\])*"|'(?:\\.|[^'\\])*'"""
def texteditor_syntax_number():
    return r"\b(?:0[xX][0-9a-fA-F]+|\d+(?:\.\d+)?)\b"
def texteditor_syntax_code(words,comment):
    return [
        ("string",texteditor_syntax_string()),
        ("comment",comment),
        ("keyword",texteditor_syntax_words(words)),
        ("number",texteditor_syntax_number()),
    ]
def texteditor_syntax_tokens(language):
    python=(
        "False None True and as assert async await break class "
        "continue def del elif else except finally for from global "
        "if import in is lambda nonlocal not or pass raise return "
        "try while with yield"
    )
    script=(
        "async await break case catch class const continue default "
        "delete do else export extends false finally for from "
        "function if import in instanceof let new null of return "
        "static super switch this throw true try typeof undefined "
        "var void while yield"
    )
    php=(
        "abstract array as break case catch class const continue "
        "default do echo else elseif extends false final finally fn "
        "for foreach function if implements include interface "
        "namespace new null private protected public require return "
        "static switch throw trait true try use var while"
    )
    bash=(
        "case do done elif else esac exit export fi for function if "
        "in local return select shift then until while"
    )
    if language == "python":
        return texteditor_syntax_code(python, r"#.*")
    if language == "js":
        return texteditor_syntax_code(script, r"//.*")
    if language == "php":
        return [("name", r"\$\w+")] + texteditor_syntax_code(
            php, r"//.*|#.*"
        )
    if language == "bash":
        return [("name", r"\$\{[^}]*\}|\$\w+")] + (
            texteditor_syntax_code(bash, r"(?<![^\s;])#.*")
        )
    return texteditor_syntax_markup(language)
def texteditor_syntax_markup(language):
    string=("string",texteditor_syntax_string())
    number=("number",texteditor_syntax_number())
    section=("keyword", r"^\s*\[.*?\]")
    tables={
        "html":[
            ("keyword", r"</?[\w:-]+|/?>|<!\w+"),
            ("name", r"\b[\w:-]+(?==)"),
            string,
        ],
        "css":[
            string,
            ("keyword", r"@[\w-]+"),
            ("name", r"[\w-]+(?=\s*:[^{]*(?:;|$))"),
            ("number", r"#[0-9a-fA-F]{3,8}\b|\b\d+(?:\.\d+)?%?"),
        ],
        "md":[
            ("keyword", r"^#{1,6}\s.*"),
            ("string", r"`[^`]*`"),
            ("name", r"\*\*[^*]+\*\*|\[[^\]]*\]\([^)]*\)"),
            ("number", r"^\s*(?:[-*+]|\d+\.)(?=\s)"),
        ],
        "rst":[
            ("keyword", r"^(?:={3,}|-{3,}|~{3,}|\^{3,}|\*{3,})\s*$"),
            ("name", r"^\s*\.\.\s+[\w-]+::.*|:[\w-]+:"),
            ("comment", r"^\s*\.\.(?:\s.*)?$"),
            ("string", r"``.*?``"),
        ],
        "ini":[
            section,
            ("comment", r"^\s*[;#].*"),
            ("name", r"^\s*[^=:\[;#]+(?=[=:])"),
            string,
            number,
        ],
        "toml":[
            section,
            string,
            ("comment", r"#.*"),
            ("name", r"^\s*[\w.\"-]+(?=\s*=)"),
            ("keyword", r"\b(?:true|false)\b"),
            number,
        ],
        "yaml":[
            ("name", r"^\s*(?:-\s+)?[\w.\"' -]+(?=:(?:\s|$))"),
            string,
            ("comment", r"(?<!\S)#.*"),
            ("keyword", r"\b(?:true|false|null|yes|no)\b|^---"),
            number,
        ],
    }
    return tables.get(language,[])
def texteditor_syntax_spans(language):
    block=(r"/\*", "*/", "comment")
    triple=[
        ('"""', '"""', "string"),
        ("'''", "'''", "string"),
    ]
    tables={
        "python":triple,
        "toml":triple,
        "js":[block,("`", "`", "string")],
        "php":[block],
        "css":[block],
        "html":[("<!--", "-->", "comment")],
        "md":[(r"^\s*```", "```", "string")],
    }
    return tables.get(language,[])
def texteditor_syntax_pattern(spans,tokens):
    parts = [f"(?P<s{i}>{span[0]})" for i, span in enumerate(spans)]
    parts += [
        f"(?P<t{i}>{token[1]})" for i, token in enumerate(tokens)
    ]
    return re.compile("|".join(parts)) if parts else None
def texteditor_syntax_offset(text,index):
    return len(text[:index].encode("utf-16-le", "surrogatepass")) // 2
def texteditor_syntax_format(color):
    style=QTextCharFormat()
    style.setForeground(QColor(color))
    return style
def texteditor_syntax_colors(theme):
    if theme == "dark":
        return {
            "keyword": "#f92672",
            "string": "#e6db74",
            "comment": "#a6a28c",
            "number": "#ae81ff",
            "name": "#a6e22e",
        }
    return {
        "keyword": "#3584e4",
        "string": "#2a9d55",
        "comment": "#8a8a8a",
        "number": "#c56b1c",
        "name": "#a05cc4",
    }
def texteditor_syntax_editor(document):
    owner=document.parent()
    while owner is not None:
        if isinstance(owner,(QPlainTextEdit,QTextEdit)):
            return owner
        owner=owner.parent()
    return None
def texteditor_syntax_palette():
    palette=QPalette(QApplication.palette())
    roles=QPalette.ColorRole
    colors={
        roles.Base: "#272822",
        roles.AlternateBase: "#20211e",
        roles.Text: "#f8f8f2",
        roles.WindowText: "#f8f8f2",
        roles.PlaceholderText: "#a6a28c",
        roles.Highlight: "#49483e",
        roles.HighlightedText: "#f8f8f2",
    }
    for role,color in colors.items():
        palette.setColor(role,QColor(color))
    return palette
class TexteditorSyntax(QSyntaxHighlighter):
    def __init__(self,document):
        super().__init__(document)
        self.language=None
        self.spans=[]
        self.tokens=[]
        self.pattern=None
        self.theme=None
        self.formats={}
        self.editor=texteditor_syntax_editor(document)
        self.theme_timer=QTimer(self)
        self.theme_timer.setSingleShot(True)
        self.theme_timer.setInterval(0)
        self.theme_timer.timeout.connect(self.refresh_theme)
        application=QApplication.instance()
        if application is not None:
            palette_signal=getattr(
                application, "paletteChanged",None
            )
            if palette_signal is not None:
                palette_signal.connect(self.queue_theme)
            application.installEventFilter(self)
        self.refresh_theme()
    def queue_theme(self,*args):
        self.theme_timer.start()
    def eventFilter(self,watched,event):
        if event.type() == QEvent.Type.ApplicationPaletteChange:
            self.queue_theme()
        return super().eventFilter(watched,event)
    def refresh_theme(self):
        self.set_theme(session_get("theme"))
    def set_theme(self,theme=None):
        theme=theme or session_get("theme")
        theme= "dark" if theme == "dark" else "light"
        if theme == self.theme:
            return
        self.theme=theme
        colors=texteditor_syntax_colors(theme)
        self.formats={
            kind:texteditor_syntax_format(color)
            for kind,color in colors.items()
        }
        if self.editor is not None:
            if theme == "dark":
                self.editor.setPalette(
                    texteditor_syntax_palette()
                )
            else:
                self.editor.setPalette(QPalette())
            self.editor.viewport().update()
        self.rehighlight()
    def set_language(self,language):
        if language == self.language:
            return
        self.language=language
        self.spans=texteditor_syntax_spans(language)
        self.tokens=texteditor_syntax_tokens(language)
        self.pattern=texteditor_syntax_pattern(
            self.spans,self.tokens
        )
        self.rehighlight()
    def paint_range(self,text,start,end,kind):
        first=texteditor_syntax_offset(text,start)
        last=texteditor_syntax_offset(text,end)
        self.setFormat(first,last - first,self.formats[kind])
    def paint_span(self,text,start,search,index):
        closer,kind=self.spans[index][1:]
        found=text.find(closer,search)
        if found < 0:
            self.paint_range(text,start,len(text),kind)
            self.setCurrentBlockState(index + 1)
            return len(text) + 1
        end=found + len(closer)
        self.paint_range(text,start,end,kind)
        return end
    def paint_match(self,text,match):
        group=match.lastgroup
        index=int(group[1:])
        if group[0] == "s":
            return self.paint_span(
                text,match.start(),match.end(),index
            )
        kind=self.tokens[index][0]
        self.paint_range(text,match.start(),match.end(),kind)
        return max(match.end(),match.start() + 1)
    def highlightBlock(self,text):
        self.setCurrentBlockState(0)
        if self.pattern is None:
            return
        position=0
        state=self.previousBlockState()
        if state > 0:
            position=self.paint_span(text,0,0,state - 1)
        while position <= len(text):
            match=self.pattern.search(text,position)
            if match is None:
                break
            position=self.paint_match(text,match)
