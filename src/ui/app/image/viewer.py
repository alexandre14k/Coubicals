from pathlib import Path
from PyQt6.QtCore import QLocale,QRect,QSize,Qt,QTimer
from PyQt6.QtGui import QImage,QKeySequence,QPageLayout,QPageSize,QPainter,QPdfWriter,QTransform
from PyQt6.QtWidgets import QApplication,QPushButton,QVBoxLayout,QWidget
from dialogs import DialogsFile,DialogsMessage,dialogs_print
from document import document_replace
from files import files_image_suffixes,files_register
from i18n import i18n_app,i18n_subscribe,i18n_unsubscribe
from texteditor_tabs import TabbedDocumentWindow,document_tabs_launch
from viewer_tabs import ViewerTab
i18n_text=i18n_app("image/viewer")
VIEWER_PAPER_SIZES={
    "A5":(148.0,210.0),
    "A4":(210.0,297.0),
    "A3":(297.0,420.0),
    "B5":(176.0,250.0),
    "B4":(250.0,353.0),
    "B3":(353.0,500.0),
    "Letter":(215.9,279.4),
}
def viewer_physical_size(image):
    default_dpm=96 / .0254
    dx=image.dotsPerMeterX() or default_dpm
    dy=image.dotsPerMeterY() or default_dpm
    if dx <= 0:
        dx=default_dpm
    if dy <= 0:
        dy=default_dpm
    return image.width() * 1000 / dx,image.height() * 1000 / dy
def viewer_paper_name(width,height):
    short,long=sorted((width,height))
    for name,(paper_short,paper_long) in VIEWER_PAPER_SIZES.items():
        if (abs(short - paper_short) <= max(1.0,paper_short * .005)
                and abs(long - paper_long) <= max(1.0,paper_long * .005)):
            return name
    return "Custom"
def viewer_paper_label(image):
    width,height=viewer_physical_size(image)
    name=viewer_paper_name(width,height)
    if name != "Custom":
        return i18n_text(name)
    locale=QLocale()
    return (f"{i18n_text('Custom')}: "
            f"{locale.toString(width, 'f', 1)} × "
            f"{locale.toString(height, 'f', 1)} mm")
def viewer_filters():
    return sorted(f"*{suffix}" for suffix in files_image_suffixes())
def viewer_print_image(printer,image):
    if image.isNull():
        return
    painter=QPainter(printer)
    try:
        page=painter.viewport()
        size=QSize(image.size())
        size.scale(page.size(),Qt.AspectRatioMode.KeepAspectRatio)
        painter.setViewport(
            page.x(),page.y(),size.width(),size.height()
        )
        painter.setWindow(image.rect())
        painter.drawImage(0,0,image)
    finally:
        painter.end()
def viewer_export_png(image,target):
    def write(path):
        if not image.save(str(path), "PNG"):
            raise OSError(i18n_text("Cannot export image"))
    document_replace(target,write)
def viewer_export_pdf(image,target):
    def write(path):
        writer=QPdfWriter(str(path))
        writer.setPageSize(QPageSize(QPageSize.PageSizeId.A4))
        writer.setPageOrientation(
            QPageLayout.Orientation.Landscape if image.width() > image.height()
            else QPageLayout.Orientation.Portrait
        )
        painter=QPainter()
        if not painter.begin(writer):
            raise OSError(i18n_text("Cannot export image"))
        try:
            painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
            page=painter.viewport()
            size=image.size().scaled(page.size(),Qt.AspectRatioMode.KeepAspectRatio)
            rect=QRect(page.x() + (page.width() - size.width()) // 2,
                         page.y() + (page.height() - size.height()) // 2,
                         size.width(),size.height())
            painter.fillRect(page,Qt.GlobalColor.white)
            painter.drawImage(rect,image)
        finally:
            ended=painter.end()
        del writer
        if not ended:
            raise OSError(i18n_text("Cannot export image"))
        with Path(path).open("rb") as stream:
            if stream.read(4) != b"%PDF":
                raise OSError(i18n_text("Cannot export image"))
    document_replace(target,write)
class ViewerWindow(TabbedDocumentWindow):
    icon_name= "desktop"
    title_key= "Image viewer"
    def __init__(self):
        super().__init__()
        self.filters=viewer_filters()
        self.build_actions()
        self.new_tab()
        i18n_subscribe(self.show_info)
        self.closed.connect(lambda:i18n_unsubscribe(self.show_info))
    def create_tab(self):
        page=ViewerTab(self.build_sidebar())
        page.area.stepped.connect(
            lambda direction:self.step_page(page,direction)
        )
        page.area.canvas.crop_changed.connect(
            lambda:self.update_info(page)
        )
        return page
    def tab_changed(self,page):
        self.show_info()
        if page is not None and page.pending_fit:
            self.schedule_fit(page)
    def schedule_fit(self,page):
        QTimer.singleShot(0,lambda:self.fit_page(page))
    def fit_page(self,page):
        if page not in self.pages():
            return
        if page is not self.current_page():
            return
        if not page.pending_fit:
            return
        page.set_zoom(page.fit_zoom())
        self.show_info()
    def tool_entries(self):
        return [
            ("Rotate left",lambda:self.rotate(-90)),
            ("Rotate right",lambda:self.rotate(90)),
            ("Crop",self.start_crop),
            ("Apply crop",self.apply_crop),
            ("Cancel crop",self.cancel_crop),
            ("Zoom ++",lambda:self.step_zoom(1)),
            ("Zoom --",lambda:self.step_zoom(-1)),
            ("Zoom reset",self.reset_zoom),
        ]
    def build_tool(self,name,callback):
        button=QPushButton(i18n_text(name))
        button.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        button.clicked.connect(
            lambda checked=False:callback()
        )
        return button
    def build_sidebar(self):
        sidebar=QWidget()
        layout=QVBoxLayout(sidebar)
        for name,callback in self.tool_entries():
            layout.addWidget(self.build_tool(name,callback))
        layout.addStretch(1)
        return sidebar
    def build_actions(self):
        self.add_file_actions()
        file_menu=self.menus["File"]
        close=next((action for action in file_menu.actions()
                      if action.text() == i18n_text("Close")),None)
        for label,callback in (
            ("Export as PNG",self.export_as_png),
            ("Export as PDF",self.export_as_pdf),
        ):
            action=self.add_action("File",label,callback)
            if close is not None:
                file_menu.removeAction(action)
                file_menu.insertAction(close,action)
        paste=self.add_action("Edit", "Paste",self.paste_image)
        paste.setShortcut(QKeySequence(QKeySequence.StandardKey.Paste))
        clipboard=QApplication.clipboard()
        self.menus["Edit"].aboutToShow.connect(
            lambda:paste.setEnabled(not clipboard.image().isNull()))
        self.paste_action=paste
        clipboard.dataChanged.connect(self.refresh_paste)
        self.refresh_paste()
        for name,callback in self.tool_entries()[:5]:
            self.add_action("Edit",name,callback)
        self.add_zoom_actions(self.step_zoom,self.reset_zoom)
    def refresh_paste(self):
        self.paste_action.setEnabled(not QApplication.clipboard().image().isNull())
    def paste_image(self):
        image=QApplication.clipboard().image()
        if image.isNull():
            return
        page=self.current_page()
        if page is None or page.path is not None or page.modified or not page.image.isNull():
            page=self.new_tab()
        page.show_image(QImage(image))
        self.mark()
        self.schedule_fit(page)
        self.show_info()
    def update_info(self,page):
        if page is self.current_page():
            self.show_info()
    def show_info(self):
        page=self.current_page()
        if page is None or page.image.isNull():
            self.status_label.setText("")
            return
        text=(
            f"{page.image.width()} x {page.image.height()}   "
            f"{page.zoom * 100:.0f}%   "
            f"{viewer_paper_label(page.image)}"
        )
        canvas=page.area.canvas
        crop=canvas.crop_pixels()
        if canvas.crop_enabled and not crop.isEmpty():
            text += (
                f"   {i18n_text('Crop')} "
                f"{crop.width()} x {crop.height()}"
            )
        self.status_label.setText(text)
    def step_page(self,page,direction):
        if page is self.current_page():
            self.step_zoom(direction)
    def set_zoom(self,zoom):
        page=self.current_page()
        if page is not None:
            page.set_zoom(zoom)
            self.show_info()
    def step_zoom(self,direction):
        page=self.current_page()
        if page is not None:
            self.set_zoom(page.zoom * 1.25 ** direction)
    def reset_zoom(self):
        self.set_zoom(1.0)
    def rotate(self,degrees):
        page=self.current_page()
        if page is None or page.image.isNull():
            return
        turn=QTransform().rotate(degrees)
        old=page.image
        image=old.transformed(turn)
        if abs(degrees) % 180 == 90:
            image.setDotsPerMeterX(old.dotsPerMeterY())
            image.setDotsPerMeterY(old.dotsPerMeterX())
        page.replace_image(image)
        self.mark()
        self.show_info()
    def start_crop(self):
        page=self.current_page()
        if page is not None:
            page.area.canvas.begin_crop()
    def cancel_crop(self):
        page=self.current_page()
        if page is not None:
            page.area.canvas.cancel_crop()
    def apply_crop(self):
        page=self.current_page()
        if page is None or page.image.isNull():
            return
        canvas=page.area.canvas
        if not canvas.crop_enabled:
            return
        rect=canvas.crop_pixels()
        if rect.isEmpty():
            return
        image=page.image.copy(rect)
        if image.isNull():
            return
        image.setDotsPerMeterX(page.image.dotsPerMeterX())
        image.setDotsPerMeterY(page.image.dotsPerMeterY())
        page.replace_image(image)
        self.mark()
        self.show_info()
    def clear(self):
        page=self.current_page()
        if page is not None:
            page.show_image(QImage())
            self.show_info()
    def load(self,path):
        page=self.current_page()
        page.load(path)
        self.show_info()
        self.schedule_fit(page)
    def store(self,path):
        self.current_page().store(path)
    def export_as_png(self):
        self.export_image("png")
    def export_as_pdf(self):
        self.export_image("pdf")
    def export_image(self,kind):
        page=self.current_page()
        if page is None or page.image.isNull():
            return
        image=QImage(page.image)
        folder=Path(page.path).parent if page.path else self.last_folder
        title= "Export as PNG" if kind == "png" else "Export as PDF"
        dialog = DialogsFile(self, i18n_text(title), "save", [f"*.{kind}"], folder)
        if page.path:
            dialog.name.setText(f"{Path(page.path).stem}-export.{kind}")
        dialog.launch(lambda path:self.export_path(image,path,kind,title))
    def export_path(self,image,path,kind,title):
        if path is None:
            return
        path=Path(path)
        target = path if path.suffix.lower() == f".{kind}" else path.with_suffix(f".{kind}")
        if any(page.path and Path(page.path).resolve() == target.resolve()
               for page in self.pages()):
            self.error(i18n_text("Choose a different export file"))
            return
        if target != path and (target.exists() or target.is_symlink()):
            text=i18n_text("Replace existing file?") + "\n" + target.name
            DialogsMessage(self,i18n_text(title),text,True).launch(
                lambda accepted:accepted and self.write_export(image,target,kind))
            return
        self.write_export(image,target,kind)
    def write_export(self,image,target,kind):
        try:
            writer=viewer_export_png if kind == "png" else viewer_export_pdf
            writer(image,target)
        except (OSError,ValueError,RuntimeError) as error:
            self.error(error)
            return
        self.last_folder=target.parent
        self.status_bar.showMessage(f"{i18n_text('Exported')}: {target.name}", 4000)
    def print_file(self):
        page=self.current_page()
        if page is None or page.image.isNull():
            return
        image=QImage(page.image)
        dialogs_print(
            self,
            lambda printer:viewer_print_image(printer,image),
        )
    def render_page(self,printer):
        page=self.current_page()
        if page is not None:
            viewer_print_image(printer,page.image)
def viewer_launch(path=None):
    return document_tabs_launch(ViewerWindow,path)
files_register("image",viewer_launch)
