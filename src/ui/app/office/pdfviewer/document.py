import importlib
import math
import os
import tempfile
from pathlib import Path
class PdfDocumentError(ValueError):
    """A message key suitable for translation by the interface."""
class PdfBackendError(RuntimeError):
    def __init__(self,message,detail):
        super().__init__(message)
        self.detail=detail
def pdf_backend():
    try:
        try:
            backend=importlib.import_module("pymupdf")
        except ModuleNotFoundError as error:
            if error.name != "pymupdf":
                raise
            try:
                backend=importlib.import_module("fitz")
            except ModuleNotFoundError as legacy_error:
                if legacy_error.name == "fitz":
                    raise PdfBackendError(
                        "PDF backend missing; run setup", "PyMuPDF"
                    ) from legacy_error
                raise
        if not (hasattr(backend, "VersionBind") and hasattr(backend, "open")
                and hasattr(backend, "Matrix") and hasattr(backend, "csRGB")):
            raise ImportError("The imported module is not PyMuPDF")
        return backend
    except PdfBackendError:
        raise
    except Exception as error:
        raise PdfBackendError("PDF backend could not load; run setup",
                              f"{type(error).__name__}: {error}") from error
def pdf_open(path,backend=None):
    path=Path(path)
    if not path.is_file() or path.suffix.casefold() != ".pdf":
        raise PdfDocumentError("Unsupported PDF file")
    backend=pdf_backend() if backend is None else backend
    document=backend.open(stream=path.read_bytes(),filetype="pdf")
    if document.needs_pass or not document.is_pdf or document.page_count < 1:
        document.close()
        raise PdfDocumentError("Cannot open PDF (encrypted or empty)")
    return document
def pdf_atomic_save(document,path):
    path=Path(path)
    fd,temporary=tempfile.mkstemp(prefix=".pdf-",suffix=".pdf",dir=path.parent)
    os.close(fd)
    try:
        document.save(temporary,garbage=4,deflate=True)
        if path.exists():
            os.chmod(temporary,path.stat().st_mode & 0o777)
        os.replace(temporary,path)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)
def pdf_unique_extract(folder,stem,number,data):
    base = f"{stem}-page-{number:04d}"
    for duplicate in range(100000):
        name = f"{base}.pdf" if duplicate == 0 else f"{base}-{duplicate}.pdf"
        target=folder / name
        try:
            stream=target.open("xb")
        except FileExistsError:
            continue
        try:
            with stream:
                stream.write(data)
        except Exception:
            target.unlink(missing_ok=True)
            raise
        return target
    raise OSError("No available output filename")
class PdfDocument:
    def __init__(self,path):
        self.path=Path(path).resolve()
        self.backend=pdf_backend()
        self.document=pdf_open(self.path,self.backend)
        self.dirty=False
    @property
    def count(self):
        return self.document.page_count
    def close(self):
        if not self.document.is_closed:
            self.document.close()
    def indices(self,indices):
        return sorted({int(index) for index in indices if 0 <= int(index) < self.count})
    def page_size(self,index):
        rect=self.document[index].rect
        return rect.width,rect.height
    def render(self,index,zoom):
        width,height=self.page_size(index)
        if width <= 0 or height <= 0:
            raise PdfDocumentError("Invalid PDF page size")
        scale=min(max(float(zoom),0.1),8192 / max(width,height),
                    math.sqrt(16_000_000 / (width * height)))
        return self.document[index].get_pixmap(
            matrix=self.backend.Matrix(scale,scale),colorspace=self.backend.csRGB,alpha=False
        )
    def rotate(self,index,direction):
        page=self.document[index]
        page.set_rotation((page.rotation + direction * 90) % 360)
        self.dirty=True
    def delete(self,indices):
        selected=self.indices(indices)
        if not selected:
            return
        if len(selected) >= self.count:
            raise PdfDocumentError("Keep at least one PDF page")
        self.document.delete_pages(selected)
        self.dirty=True
    def blank(self,after):
        width,height=self.page_size(after)
        self.document.new_page(pno=after + 1,width=width,height=height)
        self.dirty=True
        return after + 1
    def insert(self,path,after):
        source=pdf_open(path,self.backend)
        try:
            self.document.insert_pdf(source,start_at=after + 1)
        finally:
            source.close()
        self.dirty=True
        return after + 1
    def save_as(self,path):
        path=Path(path)
        if path.suffix.casefold() != ".pdf":
            path=path.with_suffix(".pdf")
        pdf_atomic_save(self.document,path)
        self.path=path.resolve()
        self.dirty=False
        return self.path
    def extract(self,indices,folder):
        folder=Path(folder)
        if not folder.is_dir():
            raise PdfDocumentError("Invalid destination folder")
        outputs=[]
        for index in self.indices(indices):
            extracted=self.backend.open()
            try:
                extracted.insert_pdf(self.document,from_page=index,to_page=index)
                # Retain descriptive metadata (including producer attribution).
                metadata=self.document.metadata or {}
                values={key:value for key,value in metadata.items()
                          if key in {"title", "author", "subject", "keywords", "creator",
                                     "producer", "creationDate", "modDate", "trapped"} and value}
                producer= "PyMuPDF / MuPDF (Artifex Software, Inc.)"
                values["producer"]=(values.get("producer", "") + "; " + producer).strip("; ")
                extracted.set_metadata(values)
                data=extracted.tobytes(garbage=4,deflate=True)
                outputs.append(pdf_unique_extract(folder,self.path.stem,index + 1,data))
            finally:
                extracted.close()
        return outputs
