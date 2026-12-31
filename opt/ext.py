import json
import os
import runpy
import re
import subprocess
import sys
import tempfile
from pathlib import Path
from paths import paths_tr,paths_text
def ext_requirements():
    return [
        "PyQt6>=6.8,<7",
        "PyQt6-WebEngine>=6.8,<7",
        "PyMuPDF>=1.26,<2",
        'pycaw; sys_platform == "win32"',
        "pyte>=0.8,<1",
        "py7zr>=1.1.4,<2",
        "pyzipper>=0.4,<1",
        'pywinpty; sys_platform == "win32"',
    ]
def ext_res_dir():
    return Path(__file__).resolve().parent.parent / "out" / "res"
def ext_requirements_file():
    return ext_res_dir() / "requirements.txt"
def ext_extract():
    ext_res_dir().mkdir(parents=True,exist_ok=True)
    text= "\n".join(ext_requirements()) + "\n"
    ext_requirements_file().write_text(text,encoding="utf-8")
def ext_progress_mode(python):
    result=subprocess.run(
        [str(python), "-m", "pip", "install", "--help"],
        stdout=subprocess.PIPE,stderr=subprocess.STDOUT,
        text=True,encoding="utf-8",errors="replace",
        check=False,
    )
    lines=result.stdout.splitlines()
    for i,line in enumerate(lines):
        if "--progress-bar" in line:
            if re.search(r"\braw\b", " ".join(lines[i:i + 6])):
                return "raw"
            break
    return "off"
def ext_package_name(filename):
    name=filename.split("/")[-1]
    if name.lower().endswith(".metadata"):
        return None
    match=re.match(r"^(.+?)-[0-9]",name)
    if match:
        name=match.group(1)
    else:
        name=re.sub(r"\.(whl|zip|tar\.gz|tar\.bz2)$", "",name)
    return name.replace("_", "-")
class ExtProgress:
    def __init__(self,stream=None):
        self.stream=sys.stdout if stream is None else stream
        self.tty=self.stream.isatty()
        self.name=None
        self.percent=None
        self.previous_length=0
    def render(self,percent=None,final=False,status=None):
        if not self.name:
            return
        if percent is None:
            bar= "[--------------------]"
            value=status or "..."
        else:
            percent=max(0,min(100,percent))
            filled=percent * 20 // 100
            bar= "[" + "#" * filled + "-" * (20 - filled) + "]"
            value = f"{percent:3d}%"
        line = f"{self.name:<22} {bar} {value}"
        if self.tty:
            self.stream.write("\r" + line + " " * max(0,self.previous_length - len(line)))
            self.previous_length=len(line)
            if final:
                self.stream.write("\n")
                self.previous_length=0
            self.stream.flush()
        elif final:
            self.stream.write(line + "\n")
            self.stream.flush()
    def finish(self,success=True):
        if self.name:
            self.render(100 if success else None,final=True,
                        status=None if success else paths_tr("failed"))
        self.name=None
        self.percent=None
    def feed(self,line):
        text=line.strip()
        download=re.match(r"^(Downloading|Using cached)\s+(\S+)",text)
        if download:
            self.finish()
            name=ext_package_name(download.group(2))
            if not name:
                return
            self.name=name
            if download.group(1) == "Using cached":
                self.finish()
            else:
                self.render()
            return
        progress=re.fullmatch(r"Progress\s+(\d+)\s+of\s+(\d+)",text)
        if progress and self.name:
            current,total=map(int,progress.groups())
            if total > 0:
                percent=min(100,current * 100 // total)
                if percent != self.percent:
                    self.percent=percent
                    self.render(percent)
            return
        if text.startswith(("Installing collected packages:", "Successfully installed ")):
            self.finish()
def ext_install(python):
    command=[
        str(python), "-m", "pip", "install",
        "--disable-pip-version-check", "--no-color", "--no-input",
        "--progress-bar",ext_progress_mode(python),
        "-r",str(ext_requirements_file()),
    ]
    progress=ExtProgress()
    env=os.environ.copy()
    env["PYTHONUNBUFFERED"]= "1"
    with tempfile.TemporaryFile(mode="w+t",encoding="utf-8") as log:
        with subprocess.Popen(
            command,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,
            text=True,encoding="utf-8",errors="replace",
            bufsize=1,env=env,
        ) as process:
            try:
                for line in process.stdout:
                    log.write(line)
                    progress.feed(line)
                code=process.wait()
            except KeyboardInterrupt:
                if process.poll() is None:
                    process.terminate()
                    try:
                        process.wait(timeout=3)
                    except subprocess.TimeoutExpired:
                        process.kill()
                        process.wait()
                progress.finish(False)
                raise
        progress.finish(code == 0)
        if code != 0:
            log.seek(0)
            for line in log:
                if not re.fullmatch(r"Progress\s+\d+\s+of\s+\d+",line.strip()):
                    sys.stderr.write(paths_text(line))
            sys.stderr.flush()
            raise subprocess.CalledProcessError(code,command)
def ext_verify_pdf(python):
    probe=(
        "import pymupdf; "
        "doc = pymupdf.open(); "
        "page = doc.new_page(width=72, height=72); "
        "pix = page.get_pixmap(); "
        "assert pix.width == 72 and pix.height == 72; "
        "doc.close()"
    )
    result=subprocess.run(
        [str(python), "-I", "-c",probe],
        stdout=subprocess.PIPE,stderr=subprocess.STDOUT,
        text=True,encoding="utf-8",errors="replace",check=False,
    )
    if result.returncode:
        if result.stdout:
            sys.stderr.write(paths_text(result.stdout))
        raise OSError(paths_tr("PyMuPDF verification failed in out/env; repair the installation and run setup"))
    print(paths_tr("PyMuPDF: OK"))
def ext_verify_webengine(python):
    result=subprocess.run(
        [str(python), "-I", "-c",
         "from PyQt6.QtWebEngineWidgets import QWebEngineView"],
        stdout=subprocess.PIPE,stderr=subprocess.STDOUT,
        text=True,encoding="utf-8",errors="replace",check=False,
    )
    if result.returncode:
        if result.stdout:
            sys.stderr.write(paths_text(result.stdout))
        raise OSError(paths_tr("Qt WebEngine verification failed in out/env; repair the installation and run setup"))
    print(paths_tr("Qt WebEngine: OK"))
def ext_verify_archives(python):
    result=subprocess.run(
        [str(python), "-I", "-c", "import py7zr, pyzipper; assert py7zr.SevenZipFile and pyzipper.AESZipFile"],
        stdout=subprocess.PIPE,stderr=subprocess.STDOUT,
        text=True,encoding="utf-8",errors="replace",check=False,
    )
    if result.returncode:
        if result.stdout:
            sys.stderr.write(paths_text(result.stdout))
        raise OSError(paths_tr("Archive verification failed in out/env; repair the installation and run setup"))
    print(paths_tr("7z / ZIP AES: OK"))
def ext_license_metadata():
    root=ext_res_dir().parents[1]
    about=runpy.run_path(str(root / "src" / "about.py"))
    about["about_sync_documents"](root)
def ext_license_inventory(python):
    # Read package metadata from the actual application interpreter,
    # never import a dependency merely to determine its declared license.
    probe = r"""
import importlib.metadata as meta
import json
import sys
import sysconfig
from pathlib import Path
env = Path(sys.prefix).resolve()
sites = sorted({str(Path(sysconfig.get_path(k)).resolve()) for k in ("purelib","platlib")
                if Path(sysconfig.get_path(k)).resolve().is_relative_to(env)})
rows = []
for dist in meta.distributions(path=sites):
    data = dist.metadata
    license = data.get("License-Expression") or data.get("License") or ""
    if not license or len(license) > 160 or "\n" in license:
        license = "; ".join(c.removeprefix("License :: ") for c in data.get_all("Classifier", [])
                            if c.startswith("License :: ")) or "See package license files"
    rows.append([data.get("Name") or "Unknown", dist.version or "Unknown", license,
                 data.get_all("License-File", [])])
print(json.dumps(rows,ensure_ascii=True))
"""
    result=subprocess.run([str(python), "-I", "-c",probe],
                            stdout=subprocess.PIPE,stderr=subprocess.PIPE,
                            text=True,encoding="utf-8",errors="replace",check=False)
    if result.returncode:
        sys.stderr.write(paths_text(result.stderr))
        raise OSError(paths_tr("Cannot read dependency license metadata"))
    try:
        rows=json.loads(result.stdout)
    except ValueError as error:
        raise OSError(paths_tr("Cannot parse dependency license metadata")) from error
    def normalized(name):
        return re.sub(r"[-_.]+", "-",name).lower()
    direct={normalized(re.split(r"[<>=;~! ]",req,maxsplit=1)[0]) for req in ext_requirements()}
    def cell(value):
        import html
        return html.escape(" ".join(str(value).split())).replace("|","&#124;").replace("`","&#96;")
    lines=["# Installed dependency license metadata", "",
             "Package declarations from the current Coubicals environment; not a legal audit.",
             "Consult version-specific upstream license files and native library notices.", "",
             "| Package | Version | Requirement | Declared license | License files (metadata) |",
             "| --- | --- | --- | --- | --- |"]
    for name,version,license,files in sorted(rows,key=lambda row:row[0].casefold()):
        kind= "Direct" if normalized(name) in direct else "Other installed package"
        lines.append("| " + " | ".join(cell(v) for v in
                     (name,version,kind,license,", ".join(files) or "Not declared")) + " |")
    destination=ext_res_dir() / "THIRD-PARTY-INSTALLED.md"
    fd,temporary=tempfile.mkstemp(prefix=".license-",dir=destination.parent)
    try:
        with os.fdopen(fd,"w",encoding="utf-8",newline="\n") as stream:
            stream.write("\n".join(lines)+"\n")
        os.replace(temporary,destination)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)
    print(paths_tr("Dependency license inventory: out/res/THIRD-PARTY-INSTALLED.md"))
EXT_OBSOLETE_MAIL=(
    "keyring", "secretstorage", "jeepney", "jaraco.classes",
    "jaraco.context", "jaraco.functools", "cryptography", "cffi",
    "pycparser", "more-itertools", "backports.tarfile",
    "importlib-metadata", "zipp",
)
def ext_prune_mail(python):
    probe = r"""
import importlib.metadata as meta
import json
import re
import sys
import sysconfig
from pathlib import Path
from pip._vendor.packaging.requirements import Requirement

def normalized(name):
    return re.sub(r"[-_.]+", "-", name).lower()

env = Path(sys.argv[1]).resolve()
if sys.prefix == sys.base_prefix or Path(sys.prefix).resolve() != env:
    raise RuntimeError("Not the Coubicals environment")
sites = {str(Path(sysconfig.get_path(key)).resolve()) for key in ("purelib","platlib")}
if not all(Path(p).is_relative_to(env) for p in sites):
    raise RuntimeError("Non-local package directory")
obsolete = {normalized(x) for x in json.loads(sys.argv[2])}
direct = {normalized(Requirement(x).name) for x in json.loads(sys.argv[3])}
graph = {}
for dist in meta.distributions(path=sorted(sites)):
    name = normalized(dist.metadata["Name"])
    # Consider even optional and platform-specific declarations. This
    # conservative graph may preserve leftovers but cannot discard a
    # package based on an inactive extra's marker.
    needs = {normalized(Requirement(req).name) for req in (dist.requires or ())}
    graph.setdefault(name,set()).update(needs)
retained = set(graph)-obsolete | direct
pending = list(retained)
while pending:
    for dependency in graph.get(pending.pop(),()):
        if dependency not in retained:
            retained.add(dependency)
            pending.append(dependency)
print(json.dumps(sorted(obsolete.intersection(graph)-retained)))
"""
    env=ext_res_dir().parent / "env"
    result=subprocess.run(
        [str(python), "-I", "-c",probe,str(env),
         json.dumps(EXT_OBSOLETE_MAIL),json.dumps(ext_requirements())],
        stdout=subprocess.PIPE,stderr=subprocess.PIPE,
        text=True,encoding="utf-8",errors="replace",check=False,
    )
    if result.returncode:
        print(paths_tr("Obsolete Mail dependency check: skipped (cannot verify isolated dependency graph)"))
        return
    try:
        names=json.loads(result.stdout)
        allowed={re.sub(r"[-_.]+", "-",n).lower() for n in EXT_OBSOLETE_MAIL}
        if not isinstance(names,list) or any(not isinstance(n,str) or n not in allowed for n in names):
            raise ValueError("Invalid obsolete dependency list")
    except (ValueError,TypeError):
        print(paths_tr("Obsolete Mail dependency check: skipped (invalid metadata)"))
        return
    if not names:
        return
    print(paths_tr("Removing unused Mail dependencies: {names}",names=", ".join(names)))
    result=subprocess.run(
        [str(python), "-I", "-m", "pip", "uninstall", "--yes",*names],
        stdout=subprocess.PIPE,stderr=subprocess.STDOUT,
        text=True,encoding="utf-8",errors="replace",check=False,
    )
    if result.returncode:
        sys.stderr.write(paths_text(result.stdout))
        raise OSError(paths_tr("Unable to clean obsolete Mail dependencies in out/env"))
    print(paths_tr("Obsolete Mail dependencies: removed"))
def ext_setup(python):
    ext_extract()
    ext_license_metadata()
    ext_install(python)
    ext_prune_mail(python)
    ext_verify_pdf(python)
    ext_verify_webengine(python)
    ext_verify_archives(python)
    ext_license_inventory(python)
