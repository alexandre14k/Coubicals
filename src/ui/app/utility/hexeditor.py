from dialogprint import CoubicalsPrintDialog
from dialogs import dialogs_exec,dialogs_question,dialogs_text,dialogs_warning
import os
import re
import math
import tempfile
from pathlib import Path
from PyQt6.QtCore import QAbstractTableModel,QModelIndex,QRegularExpression,Qt
from PyQt6.QtGui import QBrush,QColor,QFontMetrics,QRegularExpressionValidator,QTextDocument,QUndoCommand,QUndoStack
from PyQt6.QtPrintSupport import QPrinter
from PyQt6.QtWidgets import (
    QAbstractItemView,QApplication,QHeaderView,QHBoxLayout,QInputDialog,
    QLineEdit,QMessageBox,QSplitter,QStyledItemDelegate,QTableView,QWidget,
)
from ui.dialogpaths import dialogs_qt_pick
from files import files_register
from fonts import fonts_fixed
from i18n import i18n_app
from windows import WindowsFrame,windows_manager
i18n_text=i18n_app('utility/hexeditor')
def hexeditor_text(data):
    return "\n".join(
        " ".join(f"{byte:02X}" for byte in data[pos:pos + 16])
        for pos in range(0,len(data),16)
    )
def hexeditor_bytes(text):
    return bytes.fromhex(text)
def hexeditor_ascii(data):
    return "".join(
        chr(byte) if 32 <= byte <= 126 else "."
        for byte in data
    )
def hexeditor_byte_spans(line,start,end=None):
    try:
        bytes.fromhex(line)
    except ValueError:
        return None
    pairs=list(re.finditer(r"[0-9a-fA-F]{2}",line))
    if not pairs:
        return None
    if end is None or start == end:
        index=0
        for i,pair in enumerate(pairs):
            if pair.start() <= start:
                index=i
            else:
                break
        return index,index + 1
    indices=[i for i,pair in enumerate(pairs)
               if pair.start() < end and pair.end() > start]
    return (indices[0],indices[-1] + 1) if indices else None
def hexeditor_write(path,data):
    path=Path(path)
    fd,temporary=tempfile.mkstemp(
        prefix=".hex-",dir=path.parent,
    )
    try:
        with os.fdopen(fd, "wb") as stream:
            stream.write(data)
        if path.exists():
            os.chmod(temporary,path.stat().st_mode & 0o777)
        os.replace(temporary,path)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)
HEX_COLUMNS=16
HEX_LIMIT=4 * 1024 * 1024
HEX_HEADER_COLOR= "#dce9f7"
HEX_SELECTED_COLOR= "#ff9800"
def hexeditor_runs(offsets):
    ranges=[]
    for offset in sorted(set(offsets)):
        if ranges and ranges[-1][1] == offset:
            ranges[-1]=(ranges[-1][0],offset + 1)
        else:
            ranges.append((offset,offset + 1))
    return ranges
class HexEdit(QUndoCommand):
    def __init__(self,model,offset,length,value):
        super().__init__()
        self.model=model
        self.offset=offset
        self.before=bytes(model.buffer[offset:offset + length])
        self.after=bytes(value)
    def redo(self):
        self.model.splice(self.offset,len(self.before),self.after)
    def undo(self):
        self.model.splice(self.offset,len(self.after),self.before)
class HexModel(QAbstractTableModel):
    def __init__(self,parent=None):
        super().__init__(parent)
        self.buffer=bytearray()
        self.history=QUndoStack(self)
        self.history.setUndoLimit(128)
    def rowCount(self,parent=QModelIndex()):
        return 0 if parent.isValid() else len(self.buffer) // HEX_COLUMNS + 1
    def columnCount(self,parent=QModelIndex()):
        return 0 if parent.isValid() else HEX_COLUMNS + 1
    def offset(self,index):
        return index.row() * HEX_COLUMNS + index.column()
    def headerData(self,section,orientation,role=Qt.ItemDataRole.DisplayRole):
        if role == Qt.ItemDataRole.DisplayRole:
            if orientation == Qt.Orientation.Vertical:
                return f"{section * HEX_COLUMNS:08X}"
            return "ASCII" if section == HEX_COLUMNS else f"{section:02X}"
        if role == Qt.ItemDataRole.BackgroundRole and orientation == Qt.Orientation.Vertical and section == 0:
            return QBrush(QColor(HEX_HEADER_COLOR))
        if role == Qt.ItemDataRole.ForegroundRole and orientation == Qt.Orientation.Vertical and section == 0:
            return QBrush(QColor("#000000"))
        if role == Qt.ItemDataRole.ToolTipRole and orientation == Qt.Orientation.Vertical:
            if section == 0:
                return i18n_text("File header (first 16 bytes)")
            return i18n_text("Byte offset")
        return None
    def data(self,index,role=Qt.ItemDataRole.DisplayRole):
        if not index.isValid():
            return None
        row,col=index.row(),index.column()
        start=row * HEX_COLUMNS
        offset=self.offset(index)
        if role in (Qt.ItemDataRole.DisplayRole,Qt.ItemDataRole.EditRole):
            if col == HEX_COLUMNS:
                return hexeditor_ascii(self.buffer[start:start + HEX_COLUMNS])
            return f"{self.buffer[offset]:02X}" if offset < len(self.buffer) else ""
        if role == Qt.ItemDataRole.TextAlignmentRole:
            return Qt.AlignmentFlag.AlignCenter
        if row == 0 and offset < len(self.buffer) and col < HEX_COLUMNS:
            if role == Qt.ItemDataRole.BackgroundRole:
                return QBrush(QColor(HEX_HEADER_COLOR))
            if role == Qt.ItemDataRole.ForegroundRole:
                return QBrush(QColor("#000000"))
            if role == Qt.ItemDataRole.ToolTipRole:
                return i18n_text("File header (first 16 bytes)")
        return None
    def flags(self,index):
        if not index.isValid():
            return Qt.ItemFlag.NoItemFlags
        if index.column() == HEX_COLUMNS:
            return Qt.ItemFlag.ItemIsEnabled
        if self.offset(index) > len(self.buffer):
            return Qt.ItemFlag.NoItemFlags
        return (Qt.ItemFlag.ItemIsSelectable | Qt.ItemFlag.ItemIsEnabled
                | Qt.ItemFlag.ItemIsEditable)
    def setData(self,index,value,role=Qt.ItemDataRole.EditRole):
        if role != Qt.ItemDataRole.EditRole or not index.isValid() or index.column() >= HEX_COLUMNS:
            return False
        value=str(value).strip()
        offset=self.offset(index)
        if not re.fullmatch(r"[0-9A-Fa-f]{1,2}",value) or offset > len(self.buffer):
            return False
        return self.replace(offset,int(offset < len(self.buffer)),bytes([int(value,16)]))
    def replace(self,offset,length,value):
        if not (0 <= offset <= len(self.buffer) and 0 <= length <= len(self.buffer) - offset):
            return False
        if len(self.buffer) - length + len(value) > HEX_LIMIT:
            return False
        if self.buffer[offset:offset + length] != value:
            self.history.push(HexEdit(self,offset,length,value))
        return True
    def splice(self,offset,length,value):
        structural=length != len(value)
        if structural:
            self.beginResetModel()
        self.buffer[offset:offset + length]=value
        if structural:
            self.endResetModel()
        elif length:
            first,last=offset // HEX_COLUMNS,(offset + length - 1) // HEX_COLUMNS
            self.dataChanged.emit(self.index(first,0),self.index(last,HEX_COLUMNS),[])
    def reset(self,data=b""):
        self.beginResetModel()
        self.buffer=bytearray(data)
        self.endResetModel()
        self.history.clear()
        self.history.setClean()
class HexByteDelegate(QStyledItemDelegate):
    def createEditor(self,parent,option,index):
        editor=QLineEdit(parent)
        editor.setMaxLength(2)
        editor.setAlignment(Qt.AlignmentFlag.AlignCenter)
        editor.setValidator(QRegularExpressionValidator(
            QRegularExpression("[0-9A-Fa-f]{1,2}"),editor))
        return editor
    def setEditorData(self,editor,index):
        editor.setText(index.data(Qt.ItemDataRole.EditRole) or "")
        editor.selectAll()
    def setModelData(self,editor,model,index):
        if editor.hasAcceptableInput():
            model.setData(index,editor.text())
class HexAsciiDelegate(QStyledItemDelegate):
    def __init__(self,owner,parent):
        super().__init__(parent)
        self.owner=owner
    def paint(self,painter,option,index):
        text=index.data() or ""
        rect=option.rect
        font=self.owner.ascii.font()
        metrics=QFontMetrics(font)
        advance=max(1,metrics.horizontalAdvance("M"))
        height=metrics.height()
        per_line=max(1,(rect.width() - 6) // advance)
        selection=self.owner.hex.selectionModel()
        current=self.owner.hex.currentIndex()
        model=self.owner.model
        painter.save()
        try:
            painter.setClipRect(rect)
            painter.fillRect(rect,option.palette.base())
            painter.setFont(font)
            for col,char in enumerate(text):
                x=rect.x() + 3 + (col % per_line) * advance
                y=rect.y() + 3 + (col // per_line) * height
                byte_index=model.index(index.row(),col)
                selected=selection.isSelected(byte_index) or current == byte_index
                if selected:
                    painter.fillRect(x,y,advance,height,QColor(HEX_SELECTED_COLOR))
                    painter.setPen(QColor("#000000"))
                elif index.row() == 0:
                    painter.fillRect(x,y,advance,height,QColor(HEX_HEADER_COLOR))
                    painter.setPen(QColor("#000000"))
                else:
                    painter.setPen(option.palette.text().color())
                painter.drawText(x,y + metrics.ascent(),char)
        finally:
            painter.restore()
class HexeditorView(QTableView):
    def __init__(self,owner,ascii_view=False):
        super().__init__()
        self.zoom_owner=owner
        self.ascii_view=ascii_view
        self.setProperty("coubicalsFixedFont",True)
        self.setVerticalScrollMode(QAbstractItemView.ScrollMode.ScrollPerItem)
        self.verticalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Fixed)
        self.verticalHeader().setMinimumSectionSize(1)
    def resizeEvent(self,event):
        super().resizeEvent(event)
        owner=getattr(self, "zoom_owner",None)
        if owner is not None and self.ascii_view and hasattr(owner, "ascii"):
            owner.update_row_height()
    def wheelEvent(self,event):
        if event.modifiers() & Qt.KeyboardModifier.ControlModifier:
            self.zoom_owner.wheel_zoom(event.angleDelta().y(),event.pixelDelta().y())
            event.accept()
            return
        self.zoom_owner.zoom_wheel_delta=0
        super().wheelEvent(event)
class HexeditorWindow(WindowsFrame):
    icon_name= "computer"
    def __init__(self,path=None):
        super().__init__(i18n_text("Hex editor"))
        self.file_path=None
        self.zoom_offset=self.zoom_wheel_delta=0
        self.model=HexModel(self)
        self.hex=HexeditorView(self)
        self.ascii=HexeditorView(self,True)
        for view in (self.hex,self.ascii):
            view.setModel(self.model)
            view.setFont(fonts_fixed())
            view.setWordWrap(False)
        self.hex.setColumnHidden(HEX_COLUMNS,True)
        self.hex.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        self.hex.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectItems)
        self.hex.setItemDelegate(HexByteDelegate(self.hex))
        self.hex.setEditTriggers(QAbstractItemView.EditTrigger.DoubleClicked
                                 | QAbstractItemView.EditTrigger.EditKeyPressed
                                 | QAbstractItemView.EditTrigger.AnyKeyPressed)
        for column in range(HEX_COLUMNS):
            self.ascii.setColumnHidden(column,True)
        self.ascii.setSelectionMode(QAbstractItemView.SelectionMode.NoSelection)
        self.ascii.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.ascii.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.ascii.verticalHeader().hide()
        self.ascii.horizontalHeader().setSectionResizeMode(HEX_COLUMNS,QHeaderView.ResizeMode.Stretch)
        self.ascii.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.ascii.setItemDelegate(HexAsciiDelegate(self,self.ascii))
        self.hex.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOn)
        self.ascii.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOn)
        self.hex.setMinimumWidth(100)
        self.ascii.setMinimumWidth(45)
        self.splitter=QSplitter(Qt.Orientation.Horizontal)
        self.splitter.setChildrenCollapsible(False)
        self.splitter.setHandleWidth(5)
        self.splitter.addWidget(self.hex)
        self.splitter.addWidget(self.ascii)
        self.splitter.setStretchFactor(0,3)
        self.splitter.setStretchFactor(1,1)
        self.splitter.setSizes([470,160])
        page=QWidget()
        layout=QHBoxLayout(page)
        layout.setContentsMargins(2,2,2,2)
        layout.addWidget(self.splitter)
        self.hex.verticalScrollBar().valueChanged.connect(lambda value:self.sync_scroll(self.ascii,value))
        self.ascii.verticalScrollBar().valueChanged.connect(lambda value:self.sync_scroll(self.hex,value))
        sel=self.hex.selectionModel()
        sel.currentChanged.connect(self.scroll_ascii_to_byte)
        sel.selectionChanged.connect(self.update_position)
        self.model.history.cleanChanged.connect(lambda *_:self.update_title())
        self.model.modelReset.connect(self.update_position)
        self.set_work(page)
        self.build_actions()
        self.zoom(0)
        self.select_offset(0)
        self.update_title()
        if path:
            self.load(path)
    def sync_scroll(self,view,value):
        if getattr(self, "_syncing_scroll",False):
            return
        self._syncing_scroll=True
        try:
            view.verticalScrollBar().setValue(value)
        finally:
            self._syncing_scroll=False
    def update_row_height(self):
        if not hasattr(self, "hex") or not hasattr(self, "ascii"):
            return
        metrics=QFontMetrics(self.ascii.font())
        per_line=max(1,(self.ascii.viewport().width() - 7) //
                       max(1,metrics.horizontalAdvance("M")))
        height=max(24,math.ceil(HEX_COLUMNS / per_line) * metrics.height() + 7)
        for view in (self.hex,self.ascii):
            if view.verticalHeader().defaultSectionSize() != height:
                view.verticalHeader().setDefaultSectionSize(height)
            view.horizontalHeader().setFixedHeight(max(24,metrics.height() + 8))
        self.sync_scroll(self.ascii,self.hex.verticalScrollBar().value())
        self.ascii.viewport().update()
    def build_actions(self):
        for name,run in [
            ("New file",self.new_file),("Open",self.open_file),
            ("Save",self.save),("Save as",self.save_as),
            ("Search",self.search),("Print",self.print_file),
            ("Close",self.close_window),("Exit",self.close_window),
        ]:
            self.add_action("File",name,run)
        for name,run in [
            ("Copy",self.copy),("Cut",self.cut),("Paste",self.paste),
            ("Undo",self.model.history.undo),("Redo",self.model.history.redo),
            ("Select all",self.hex.selectAll),
        ]:
            self.add_action("Edit",name,run)
        self.add_action("View", "Zoom ++",lambda:self.zoom(1))
        self.add_action("View", "Zoom --",lambda:self.zoom(-1))
        self.add_action("View", "Zoom reset",self.reset_zoom)
        self.add_action("View", "Fullscreen",self.toggle_maximize)
    def current_offset(self):
        index=self.hex.currentIndex()
        return min(len(self.model.buffer),self.model.offset(index)) if index.isValid() else 0
    def select_offset(self,offset):
        offset=min(max(0,offset),len(self.model.buffer))
        index=self.model.index(offset // HEX_COLUMNS,offset % HEX_COLUMNS)
        self.hex.clearSelection()
        self.hex.setCurrentIndex(index)
        self.hex.scrollTo(index)
    def selected_runs(self):
        spans=[]
        limit=len(self.model.buffer)
        for area in self.hex.selectionModel().selection():
            left,right=area.left(),min(area.right(),HEX_COLUMNS - 1)
            if left > right:
                continue
            if left == 0 and right == HEX_COLUMNS - 1:
                spans.append((area.top() * HEX_COLUMNS,
                              min(limit,(area.bottom() + 1) * HEX_COLUMNS)))
            else:
                for row in range(area.top(),area.bottom() + 1):
                    spans.append((row * HEX_COLUMNS + left,
                                  min(limit,row * HEX_COLUMNS + right + 1)))
        merged=[]
        for start,end in sorted(spans):
            if start >= end:
                continue
            if merged and start <= merged[-1][1]:
                merged[-1]=(merged[-1][0],max(end,merged[-1][1]))
            else:
                merged.append((start,end))
        if not merged and self.current_offset() < limit:
            offset=self.current_offset()
            merged.append((offset,offset + 1))
        return merged
    def copy(self):
        data= b"".join(self.model.buffer[start:end] for start,end in self.selected_runs())
        if data:
            QApplication.clipboard().setText(data.hex(" ").upper())
    def cut(self):
        ranges=self.selected_runs()
        if not ranges:
            return
        self.copy()
        self.model.history.beginMacro(i18n_text("Cut"))
        try:
            for start,end in reversed(ranges):
                self.model.replace(start,end - start, b"")
        finally:
            self.model.history.endMacro()
        self.select_offset(ranges[0][0])
    def paste(self):
        try:
            data=hexeditor_bytes(QApplication.clipboard().text())
        except ValueError:
            self.error(i18n_text("Invalid hexadecimal data"))
            return
        if not data:
            return
        ranges=self.selected_runs()
        if len(ranges) > 1:
            self.error(i18n_text("Select consecutive bytes to paste"))
            return
        start=ranges[0][0] if ranges else self.current_offset()
        chosen=ranges[0][1] - start if ranges else 0
        length=chosen if chosen > 1 else min(len(data),len(self.model.buffer) - start)
        if not self.model.replace(start,length,data):
            self.error(i18n_text("File exceeds the 4 MiB editor limit"))
        else:
            self.select_offset(start)
    def scroll_ascii_to_byte(self,current,previous=None):
        if current.isValid():
            ascii_index=self.model.index(current.row(),HEX_COLUMNS)
            self._syncing_scroll=True
            try:
                self.ascii.scrollTo(ascii_index,QAbstractItemView.ScrollHint.EnsureVisible)
            finally:
                self._syncing_scroll=False
            self.sync_scroll(self.hex,self.ascii.verticalScrollBar().value())
        self.update_position()
    def update_position(self,*_):
        self.ascii.viewport().update()
        offset=self.current_offset()
        self.status_bar.showMessage(f"{i18n_text('Byte offset')}: 0x{offset:08X}  ({offset})")
    def update_title(self):
        name=self.file_path.name if self.file_path else i18n_text("New file")
        mark= "" if self.model.history.isClean() else "*"
        self.set_title(f"{mark}{name} — {i18n_text('Hex editor')}")
    def error(self,error):
        dialogs_warning(self,i18n_text("Hex editor"),str(error))
    def load(self,path):
        try:
            path=Path(path)
            with path.open("rb") as stream:
                data=stream.read(HEX_LIMIT + 1)
            if len(data) > HEX_LIMIT:
                raise ValueError(i18n_text("File exceeds the 4 MiB editor limit"))
        except (OSError,ValueError) as error:
            self.error(error)
            return False
        self.file_path=path
        self.model.reset(data)
        self.select_offset(0)
        self.update_title()
        return True
    def open_file(self):
        if not self.can_close():
            return
        path,_=dialogs_qt_pick(self,i18n_text("Open"),
                                  folder=self.file_path.parent if self.file_path else None)
        if path:
            self.load(path)
    def new_file(self):
        if not self.can_close():
            return
        self.file_path=None
        self.model.reset()
        self.select_offset(0)
        self.update_title()
    def save_to(self,path):
        try:
            hexeditor_write(path,self.model.buffer)
        except (OSError,ValueError) as error:
            self.error(error)
            return False
        self.file_path=Path(path)
        self.model.history.setClean()
        self.update_title()
        return True
    def save(self):
        return self.save_as() if self.file_path is None else self.save_to(self.file_path)
    def save_as(self):
        path,_=dialogs_qt_pick(self,i18n_text("Save as"), "save",
                                  folder=self.file_path.parent if self.file_path else None,
                                  name=self.file_path.name if self.file_path else "")
        return self.save_to(path) if path else False
    def can_close(self):
        if self.model.history.isClean():
            return True
        buttons=QMessageBox.StandardButton
        result=dialogs_question(self,i18n_text("Hex editor"),i18n_text("Save changes?"),
                                      buttons.Save | buttons.Discard | buttons.Cancel,buttons.Cancel)
        return self.save() if result == buttons.Save else result == buttons.Discard
    def search(self):
        text,accepted=dialogs_text(self,i18n_text("Search"),i18n_text("Find HEX bytes"))
        if not accepted or not text:
            return
        try:
            pattern=hexeditor_bytes(text)
        except ValueError:
            self.error(i18n_text("Invalid hexadecimal data"))
            return
        if not pattern:
            return
        offset=self.model.buffer.find(pattern,self.current_offset() + 1)
        if offset < 0:
            offset=self.model.buffer.find(pattern)
        if offset >= 0:
            self.select_offset(offset)
        else:
            self.status_bar.showMessage(i18n_text("Bytes not found"),3000)
    def print_file(self):
        printer=QPrinter()
        dialog=CoubicalsPrintDialog(printer,self)
        if dialogs_exec(dialog):
            document=QTextDocument()
            document.setDefaultFont(fonts_fixed())
            lines=[]
            for offset in range(0,len(self.model.buffer),HEX_COLUMNS):
                row=self.model.buffer[offset:offset + HEX_COLUMNS]
                lines.append(f"{offset:08X}  {row.hex(' ').upper():47}  {hexeditor_ascii(row)}")
            document.setPlainText("\n".join(lines))
            render=getattr(document, "print",None) or getattr(document, "print_",None)
            if render:
                render(printer)
    def wheel_zoom(self,angle,pixels=0):
        self.zoom_wheel_delta += angle if angle else pixels * 3
        total=self.zoom_wheel_delta
        steps=(abs(total) // 120) * (1 if total >= 0 else -1)
        if steps:
            self.zoom_wheel_delta -= steps * 120
            self.zoom(steps)
    def zoom(self,step):
        font=fonts_fixed()
        base=max(6,font.pointSize())
        size=min(max(base + self.zoom_offset + step,6),48)
        self.zoom_offset=size - base
        font.setPointSize(size)
        for view in (self.hex,self.ascii):
            view.setFont(font)
        metrics=QFontMetrics(font)
        self.hex.horizontalHeader().setDefaultSectionSize(max(30,metrics.horizontalAdvance("FF") + 12))
        self.update_row_height()
    def reset_zoom(self):
        self.zoom_offset=self.zoom_wheel_delta=0
        self.zoom(0)
    def show_about(self):
        from ui.appabout import appabout_show
        appabout_show(self, "utility/hexeditor")
def hexeditor_launch(path=None):
    return windows_manager().open(HexeditorWindow(path))
def hexeditor_open_binary(path):
    path=Path(path)
    if path.name.lower().endswith((
        ".zip", ".tar", ".tar.gz", ".tgz",
        ".tar.bz2", ".tbz2", ".tar.xz", ".txz",
    )):
        from archive import archive_launch
        return archive_launch(path)
    return hexeditor_launch(path)
files_register("binary",hexeditor_open_binary)
