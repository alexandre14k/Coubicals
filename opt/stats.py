import importlib.metadata
import os
import re
import runpy
import stat
import sys
import sysconfig
import tempfile
from datetime import datetime
from pathlib import Path
from paths import paths_tr,paths_error,paths_root,paths_text
class SetupTranscript:
    """Save completed lines, not each intermediate carriage-return update."""
    def __init__(self,stream):
        self.stream=stream
        self.pending= ""
    def write(self,text):
        for part in re.split(r"(\r\n|\r|\n)",text):
            if part in ("\r\n", "\n"):
                self.stream.write(paths_text(self.pending.rstrip()) + "\n")
                self.pending= ""
            elif part == "\r":
                self.pending= ""
            else:
                self.pending += part
        self.stream.flush()
    def finish(self):
        if self.pending:
            self.stream.write(paths_text(self.pending.rstrip()) + "\n")
            self.pending= ""
        self.stream.flush()
class SetupTee:
    """Preserve the console's TTY capabilities for the pip progress renderer."""
    def __init__(self,console,transcript):
        self.console=console
        self.transcript=transcript
    def write(self,text):
        result=self.console.write(text)
        self.transcript.write(text)
        return result
    def flush(self):
        self.console.flush()
        self.transcript.stream.flush()
    def __getattr__(self,name):
        return getattr(self.console,name)
def stats_capture(script,transcript_path):
    stdout,stderr,argv=sys.stdout,sys.stderr,sys.argv
    with Path(transcript_path).open("w",encoding="utf-8",newline="\n") as log:
        transcript=SetupTranscript(log)
        sys.stdout=SetupTee(stdout,transcript)
        sys.stderr=SetupTee(stderr,transcript)
        sys.argv=[str(script), "setup"]
        try:
            runpy.run_path(str(script),run_name="__main__")
        except SystemExit as error:
            return error.code
        finally:
            sys.stdout,sys.stderr,sys.argv=stdout,stderr,argv
            transcript.finish()
    return 0
def stats_kib(size):
    hundredths=(size * 100 + 512) // 1024
    return f"{hundredths // 100}.{hundredths % 100:02d}"
def stats_is_link(path):
    return path.is_symlink() or getattr(path, "is_junction",lambda:False)()
def stats_regular_size(path):
    info=path.lstat()
    return info.st_size if stat.S_ISREG(info.st_mode) else None
def stats_owned_file(path,env):
    try:
        path=Path(os.path.abspath(path))
        if not path.is_relative_to(env):
            return None
        for parent in (path,*path.parents):
            if parent == env:
                break
            if stats_is_link(parent):
                return None
        if not path.resolve().is_relative_to(env):
            return None
        size=stats_regular_size(path)
        if size is not None:
            return path,size
    except (OSError,RuntimeError,ValueError):
        return None
    return None
def stats_dependency_files(distribution,env):
    try:
        files=distribution.files
    except (OSError,ValueError,UnicodeError):
        return None
    if files is None:
        return None
    counted={}
    for entry in files:
        found=stats_owned_file(distribution.locate_file(entry),env)
        if found is None:
            continue
        path,size=found
        counted[path]=size
        if path.suffix.casefold() == ".py":
            cache=path.parent / "__pycache__"
            if stats_is_link(cache):
                continue
            try:
                for compiled in cache.glob(path.stem + ".*.pyc"):
                    owned=stats_owned_file(compiled,env)
                    if owned is not None:
                        counted[owned[0]]=owned[1]
            except OSError:
                continue
    return sum(counted.values())
def stats_dependencies(env,sites=None):
    env=Path(env).resolve()
    if sites is None:
        sites=[sysconfig.get_path(key) for key in ("purelib", "platlib")]
    local_sites=sorted({
        str(Path(site).resolve()) for site in sites
        if site and Path(site).resolve().is_relative_to(env)
    })
    rows=[]
    for package in importlib.metadata.distributions(path=local_sites):
        name=package.metadata.get("Name") or "unknown"
        version=package.version or "unknown"
        rows.append((name,version,stats_dependency_files(package,env)))
    return sorted(rows,key=lambda row:(row[0].casefold(),row[1]))
def stats_tree(root,exclude=None):
    total=0
    unreadable=0
    stack=[Path(root)]
    while stack:
        folder=stack.pop()
        try:
            with os.scandir(folder) as entries:
                for entry in entries:
                    path=Path(entry.path)
                    if path == exclude:
                        continue
                    try:
                        if stats_is_link(path):
                            continue
                        if entry.is_dir(follow_symlinks=False):
                            stack.append(path)
                        elif entry.is_file(follow_symlinks=False):
                            total += entry.stat(follow_symlinks=False).st_size
                    except OSError:
                        unreadable += 1
        except OSError:
            unreadable += 1
    return total,unreadable
STATS_GROUPS=(
    ("Common to all applications / setup and system utilities",
     ("pip", "setuptools", "wheel", "pyqt6", "pyqt6-qt6", "pyqt6-sip", "psutil")),
    ("Web browser",
     ("pyqt6-webengine", "pyqt6-webengine-qt6")),
    ("PDF viewer / PDF handling",
     ("pymupdf", "pymupdfb")),
    ("Archive manager / compression and encryption",
     ("backports-zstd", "brotli", "brotlicffi", "inflate64", "multivolumefile",
      "py7zr", "pybcj", "pycryptodome", "pycryptodomex", "pyppmd", "pyzipper",
      "texttable", "zstandard", "pyzstd")),
    ("Terminal / IDE",
     ("pyte", "wcwidth", "pywinpty")),
    ("Windows audio controls",
     ("pycaw", "comtypes")),
)
def stats_table(rows):
    names = [f"{name} {version}" for name, version, _ in rows]
    width=max(28,*(len(name) for name in names)) if names else 28
    separator= "-" * max(width + 16,*(len(paths_tr(label)) for label,_ in STATS_GROUPS))
    groups=[[] for _ in range(len(STATS_GROUPS) + 1)]
    categories={key:i for i,(_,keys) in enumerate(STATS_GROUPS) for key in keys}
    for name,version,size in rows:
        key=re.sub(r"[-_.]+", "-",name).casefold()
        groups[categories.get(key,len(STATS_GROUPS))].append((name,version,size))
    lines=["",paths_tr("Installed dependencies"),
             f"{paths_tr('Package / version'):<{width}} {paths_tr('Size (KiB)'):>15}"]
    for label,group in zip([label for label,_ in STATS_GROUPS] +
                            ["Other installed packages"],groups):
        if not group:
            continue
        lines.extend((separator,paths_tr(label),separator))
        for name,version,size in group:
            value=paths_tr("unavailable") if size is None else stats_kib(size)
            lines.append(f"{f'{name} {version}':<{width}} {value:>15}")
    lines.append(separator)
    return lines
def stats_report(out,transcript_path,status="complete",sites=None,now=None):
    out=Path(out).absolute()
    if stats_is_link(out) or not out.is_dir():
        raise OSError(paths_tr("out/ is not a regular directory"))
    log=out / "stats.log"
    env=out / "env"
    if stats_is_link(env) or not env.is_dir():
        raise OSError(paths_tr("out/env/ is not a regular directory"))
    rows=stats_dependencies(env,sites)
    total,unreadable=stats_tree(out,exclude=log)
    transcript=Path(transcript_path).read_text(encoding="utf-8",errors="replace")
    timestamp=(now or datetime.now().astimezone()).isoformat(timespec="seconds")
    lines=[
        paths_tr("Coubicals setup: {timestamp}",timestamp=timestamp),
        paths_tr("Status: {status}",status=paths_tr(status)),
        paths_tr("Sizes: KiB (1 KiB = 1024 bytes), installed regular file lengths."),
        paths_tr("Symlinks and junction targets are excluded."),
        "",
        paths_tr("Setup output"),
        transcript.rstrip(),
        paths_tr("setup done" if status == "complete" else "setup incomplete"),
        *stats_table(rows),
        "",
    ]
    if unreadable:
        lines.append(paths_tr("Warning: {count} inaccessible entries; out/ total is partial.",count=unreadable))
    lines.append(paths_tr("out/ includes the environment, resources, exports, other files and this report."))
    prefix= "\n".join(lines) + "\n"
    counted=total
    while True:
        footer=paths_tr("out/ total: {size} KiB",size=stats_kib(counted))+"\n"
        data=(prefix + footer).encode("utf-8")
        updated=total + len(data)
        if updated == counted:
            break
        counted=updated
    fd,temporary=tempfile.mkstemp(prefix=".stats-",dir=out)
    try:
        with os.fdopen(fd, "wb") as stream:
            stream.write(data)
        os.replace(temporary,log)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)
    for line in stats_table(rows):
        print(line)
    if unreadable:
        print(paths_tr("Warning: {count} inaccessible entries; out/ total is partial.",count=unreadable))
    print()
    print(footer.rstrip())
    print(paths_tr("report: out/stats.log"))
    return rows,counted
def stats_main():
    try:
        if len(sys.argv) == 3 and sys.argv[1] == "capture":
            return stats_capture(paths_root() / "opt" / "opt.py",sys.argv[2])
        if len(sys.argv) == 4 and sys.argv[1] == "report":
            stats_report(paths_root() / "out",sys.argv[2],sys.argv[3])
            return 0
        print(paths_tr("usage: stats.py capture|report <transcript> [status]"))
        return 2
    except OSError as error:
        print(paths_tr("error: {error}",error=paths_error(error)),file=sys.stderr)
        return 1
if __name__ == "__main__":
    sys.exit(stats_main())
