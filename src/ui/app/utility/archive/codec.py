import os
import shutil
import stat
import tarfile
import tempfile
import zipfile
from dataclasses import dataclass
from pathlib import Path,PurePosixPath
FORMATS={"zip": ".zip", "7z": ".7z", "tar": ".tar", "tar.gz": ".tar.gz"}
FILTERS=["*.zip", "*.7z", "*.tar", "*.tar.gz", "*.tgz",
           "*.tar.bz2", "*.tbz2", "*.tar.xz", "*.txz"]
SEVEN_MAGIC= b"7z\xbc\xaf\x27\x1c"
RESERVED = {"CON", "PRN", "AUX", "NUL", *(f"COM{i}" for i in range(1,10)),
            *(f"LPT{i}" for i in range(1,10))}
class ArchiveError(ValueError):
    pass
class PasswordRequired(ArchiveError):
    def __init__(self,hidden=False):
        super().__init__("Archive password required")
        self.hidden=hidden
@dataclass(frozen=True)
class Entry:
    name:str
    size:int
    compressed:int | None
    directory:bool=False
    link:bool=False
    special:bool=False
@dataclass
class ArchiveInfo:
    kind:str
    entries:list
    encrypted:bool=False
    hidden:bool=False
def seven_module():
    try:
        import py7zr
        return py7zr
    except ImportError as error:
        raise ArchiveError("7z support unavailable; run setup") from error
def aes_module():
    try:
        import pyzipper
        return pyzipper
    except ImportError as error:
        raise ArchiveError("Encrypted ZIP support unavailable; run setup") from error
def archive_kind(path):
    path=Path(path)
    with path.open("rb") as stream:
        magic=stream.read(6)
    if magic == SEVEN_MAGIC:
        return "7z"
    if zipfile.is_zipfile(path):
        return "zip"
    if tarfile.is_tarfile(path):
        if magic.startswith(b"\x1f\x8b"):
            return "tar.gz"
        if magic.startswith(b"BZh"):
            return "tar.bz2"
        if magic.startswith(b"\xfd7zXZ\x00"):
            return "tar.xz"
        return "tar"
    raise ArchiveError("Unsupported archive")
def archive_target(path,kind):
    path=Path(path)
    suffix=FORMATS[kind]
    name=path.name
    if name.lower().endswith(suffix):
        return path
    for ending in (".tar.gz", ".tar.bz2", ".tar.xz", ".tgz", ".tbz2", ".txz", ".zip", ".7z", ".tar"):
        if name.lower().endswith(ending):
            name=name[:-len(ending)]
            break
    return path.with_name(name + suffix)
def name_parts(name):
    if not isinstance(name,str) or not name or "\x00" in name:
        raise ArchiveError("Unsafe archive entry")
    name=name.replace("\\", "/")
    member=PurePosixPath(name)
    if member.is_absolute() or not member.parts or ".." in member.parts:
        raise ArchiveError("Unsafe archive entry")
    for part in member.parts:
        if (":" in part or part.endswith((" ", "."))
                or part.split(".")[0].upper() in RESERVED
                or any(ord(char) < 32 or ord(char) == 127 for char in part)):
            raise ArchiveError("Unsafe archive entry")
    return member.parts
def archive_safe_path(root,name):
    root=Path(root).resolve()
    path=root
    for part in name_parts(name):
        path=path / part
        if path.is_symlink() or getattr(path, "is_junction",lambda:False)():
            raise ArchiveError("Unsafe archive entry")
    if not path.resolve().is_relative_to(root):
        raise ArchiveError("Unsafe archive entry")
    return path
def archive_directory(path):
    path=Path(path)
    if path.is_symlink() or getattr(path, "is_junction",lambda:False)():
        raise ArchiveError("Unsafe archive entry")
    path.mkdir(parents=True,exist_ok=True)
    if not path.is_dir():
        raise ArchiveError("Destination is not a directory")
def write_member(root,name,stream):
    destination=archive_safe_path(root,name)
    archive_directory(destination.parent)
    destination=archive_safe_path(root,name)
    with destination.open("xb") as target:
        shutil.copyfileobj(stream,target,1024*1024)
def zip_reader(path,password):
    if password is None:
        return zipfile.ZipFile(path, "r")
    module=aes_module()
    result=module.AESZipFile(str(path), "r")
    result.setpassword(password.encode("utf-8"))
    return result
def zip_entries(source):
    result=[]
    for item in source.infolist():
        mode=item.external_attr >> 16
        file_type=stat.S_IFMT(mode)
        result.append(Entry(item.filename,item.file_size,item.compress_size,
                            item.is_dir(),stat.S_ISLNK(mode),
                            file_type not in (0,stat.S_IFREG,stat.S_IFDIR,stat.S_IFLNK)))
    return result
def tar_entries(source):
    return [Entry(item.name,item.size,None,item.isdir(),
                  item.issym() or item.islnk(),not (item.isdir() or item.isfile() or item.issym() or item.islnk()))
            for item in source if not (item.isdir() and item.name in (".", "./"))]
def seven_entries(source):
    return [Entry(item.filename,item.uncompressed or 0,item.compressed,
                  item.is_directory,item.is_symlink,
                  not (item.is_directory or item.is_file or item.is_symlink))
            for item in source.list() if not (item.is_directory and item.filename in (".", "./"))]
def archive_inspect(path,password=None,hidden=False,verify_password=False):
    kind=archive_kind(path)
    if kind == "zip":
        with zipfile.ZipFile(path) as source:
            encrypted=any(info.flag_bits & 1 for info in source.infolist())
            rows=zip_entries(source)
        if encrypted:
            if password is None:
                raise PasswordRequired()
            try:
                with zip_reader(path,password) as source:
                    member=next((i for i in source.infolist() if i.flag_bits & 1 and not i.is_dir()),None)
                    if member is not None:
                        with source.open(member) as stream:
                            stream.read(1)
            except ArchiveError:
                raise
            except Exception as error:
                raise ArchiveError("Wrong password or damaged archive") from error
        return ArchiveInfo(kind,rows,encrypted)
    if kind == "7z":
        module=seven_module()
        try:
            with module.SevenZipFile(path, "r",password=password) as source:
                encrypted=source.needs_password()
                if encrypted and password is None:
                    raise PasswordRequired()
                rows=seven_entries(source)
                if encrypted and verify_password and source.testzip() is not None:
                    raise ArchiveError("Wrong password or damaged archive")
                return ArchiveInfo(kind,rows,encrypted,hidden)
        except PasswordRequired:
            raise
        except module.exceptions.PasswordRequired as error:
            raise PasswordRequired(hidden=True) from error
        except ArchiveError:
            raise
        except Exception as error:
            raise ArchiveError("Wrong password or damaged archive" if password is not None
                               else "Unsupported or damaged archive") from error
    with tarfile.open(path, "r:*") as source:
        return ArchiveInfo(kind,tar_entries(source))
def selected_entries(entries,selected=None):
    if selected is None:
        return list(entries)
    wanted=set(selected)
    directories=[name_parts(e.name) for e in entries if e.directory and e.name in wanted]
    result=[]
    for entry in entries:
        if entry.name in wanted:
            result.append(entry)
            continue
        if directories:
            parts=name_parts(entry.name)
            if any(parts[:len(prefix)] == prefix for prefix in directories):
                result.append(entry)
    return result
def validate_entries(entries,root=None,seven=False):
    seen={}
    for entry in entries:
        parts=name_parts(entry.name)
        if entry.link or entry.special:
            raise ArchiveError("Unsupported archive entry")
        if entry.size < 0:
            raise ArchiveError("Unsupported archive entry")
        key=tuple(p.casefold() for p in parts)
        if key in seen:
            raise ArchiveError("Duplicate archive entry")
        seen[key]=entry.directory
        if seven and ("/".join(parts) != entry.name.rstrip("/")):
            raise ArchiveError("Unsafe archive entry")
        if root is not None:
            archive_safe_path(root,entry.name)
    for key in seen:
        if any(seen.get(key[:i]) is False for i in range(1,len(key))):
            raise ArchiveError("Unsafe archive entry")
def unpack_to(path,root,info,password=None,selected=None):
    rows=selected_entries(info.entries,selected)
    validate_entries(rows,root,info.kind == "7z")
    archive_directory(root)
    names={e.name for e in rows}
    needed=sum(e.size for e in rows if not e.directory)
    if needed > shutil.disk_usage(root).free:
        raise ArchiveError("Not enough disk space")
    if info.kind == "zip":
        try:
            with zip_reader(path,password if info.encrypted else None) as source:
                for item in source.infolist():
                    if item.filename not in names:
                        continue
                    if item.is_dir():
                        archive_directory(archive_safe_path(root,item.filename))
                    else:
                        with source.open(item) as stream:
                            write_member(root,item.filename,stream)
        except (RuntimeError,NotImplementedError) as error:
            raise ArchiveError("Wrong password or damaged archive") from error
    elif info.kind.startswith("tar"):
        with tarfile.open(path, "r:*") as source:
            for item in source:
                if item.name not in names:
                    continue
                if item.isdir():
                    archive_directory(archive_safe_path(root,item.name))
                elif item.isfile():
                    with source.extractfile(item) as stream:
                        write_member(root,item.name,stream)
    elif info.kind == "7z":
        validate_entries(info.entries,root,True)
        module=seven_module()
        try:
            if names:
                with module.SevenZipFile(path, "r",password=password) as source:
                    source.extract(path=root,targets=list(names),recursive=False)
        except Exception as error:
            raise ArchiveError("Wrong password or damaged archive" if info.encrypted
                               else "Unsupported or damaged archive") from error
    for entry in rows:
        local=archive_safe_path(root,entry.name)
        if entry.directory:
            if not local.is_dir():
                archive_directory(local)
        elif not local.is_file() or local.stat().st_size != entry.size:
            raise ArchiveError("Unsupported or damaged archive")
    return rows
def archive_extract(path,root,selected=None,password=None,hidden=False):
    info=archive_inspect(path,password,hidden)
    rows=selected_entries(info.entries,selected)
    validate_entries(rows,root,info.kind == "7z")
    root=Path(root)
    archive_directory(root)
    for entry in rows:
        target=archive_safe_path(root,entry.name)
        if target.exists() and (not entry.directory or not target.is_dir()):
            raise ArchiveError("Destination file already exists")
    with tempfile.TemporaryDirectory(prefix=".coubicals-extract-",dir=root) as temp:
        stage=Path(temp)
        rows=unpack_to(path,stage,info,password,selected)
        for entry in rows:
            if entry.directory:
                archive_directory(archive_safe_path(root,entry.name))
            else:
                with archive_safe_path(stage,entry.name).open("rb") as stream:
                    write_member(root,entry.name,stream)
def archive_save(destination,kind,source,pending,password=None,hide=False,
                 source_password=None,source_hidden=False):
    destination=Path(destination)
    if kind not in FORMATS:
        raise ArchiveError("Unsupported archive")
    if hide and (kind != "7z" or not password):
        raise ArchiveError("Hide filenames requires password-protected 7z")
    if password and kind not in ("zip", "7z"):
        raise ArchiveError("Passwords are not supported for TAR")
    if any(destination.resolve() == Path(p).resolve() for p in pending.values()):
        raise ArchiveError("Archive cannot overwrite a pending source file")
    original=archive_inspect(source,source_password,source_hidden) if source else None
    original_rows=original.entries if original else []
    staged=original_rows + [Entry(name,Path(file).stat().st_size,None) for name,file in pending.items()]
    validate_entries(staged)
    if password and not any(not entry.directory for entry in staged):
        raise ArchiveError("Add files before protecting archive")
    with tempfile.TemporaryDirectory(prefix=".coubicals-archive-",dir=destination.parent) as temp:
        stage=Path(temp) / "contents"
        archive_directory(stage)
        if original:
            unpack_to(source,stage,original,source_password)
        files=[(entry.name,archive_safe_path(stage,entry.name),entry.directory)
                 for entry in original_rows]
        files += [(name,Path(path),False) for name,path in pending.items()]
        for _,path,directory in files:
            if not directory and (path.is_symlink() or not path.is_file()):
                raise ArchiveError("Unsupported archive entry")
        target=Path(temp) / ("result"+FORMATS[kind])
        if kind == "zip":
            if password:
                module=aes_module()
                result=module.AESZipFile(str(target), "w",compression=module.ZIP_DEFLATED,
                                         encryption=module.WZ_AES,allowZip64=True)
                result.setpassword(password.encode("utf-8"))
                result.setencryption(module.WZ_AES,nbits=256)
            else:
                result=zipfile.ZipFile(target, "w",zipfile.ZIP_DEFLATED,allowZip64=True)
            with result:
                for name,path,directory in files:
                    arcname="/".join(name_parts(name))
                    if directory:
                        result.write(str(path),arcname+"/")
                    else:
                        result.write(str(path),arcname)
        elif kind == "7z":
            module=seven_module()
            with module.SevenZipFile(target,"w",password=password,header_encryption=hide) as result:
                for name,path,directory in files:
                    result.write(path,arcname="/".join(name_parts(name)))
        else:
            with tarfile.open(target,"w:gz" if kind=="tar.gz" else "w") as result:
                for name,path,directory in files:
                    result.add(path,arcname="/".join(name_parts(name)),recursive=False)
        check=archive_inspect(target,password,hide)
        if len(check.entries)!=len(files):
            raise ArchiveError("Cannot save archive")
        if destination.exists():
            os.chmod(target,destination.stat().st_mode & 0o777)
        os.replace(target,destination)
        return check
