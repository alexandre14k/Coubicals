import ctypes
import os
import plistlib
import stat
import subprocess
import sys
from pathlib import Path
from PyQt6.QtCore import QStorageInfo
def linux_usb_node(node,visited=None):
    visited=set() if visited is None else visited
    try:
        node=node.resolve(strict=True)
        if node in visited:
            return False
        visited.add(node)
        for parent in (node,*node.parents):
            subsystem=parent / "subsystem"
            if subsystem.is_symlink() and subsystem.resolve().name == "usb":
                return True
        slaves=node / "slaves"
        if slaves.is_dir():
            backing=list(slaves.iterdir())
            return bool(backing) and all(
                linux_usb_node(child,visited.copy()) for child in backing
            )
    except (OSError,RuntimeError):
        pass
    return False
def linux_usb_volume(device):
    try:
        info=os.stat(device)
        if not stat.S_ISBLK(info.st_mode):
            return False
        node=Path("/sys/dev/block") / (
            f"{os.major(info.st_rdev)}:{os.minor(info.st_rdev)}"
        )
        return linux_usb_node(node)
    except (OSError,ValueError):
        return False
def windows_usb_volume(path):
    from ctypes import wintypes
    kernel=ctypes.WinDLL("kernel32",use_last_error=True)
    get_name=kernel.GetVolumeNameForVolumeMountPointW
    get_name.argtypes=[wintypes.LPCWSTR,wintypes.LPWSTR,wintypes.DWORD]
    get_name.restype=wintypes.BOOL
    create=kernel.CreateFileW
    create.argtypes=[wintypes.LPCWSTR,wintypes.DWORD,wintypes.DWORD,
                       wintypes.LPVOID,wintypes.DWORD,wintypes.DWORD,
                       wintypes.HANDLE]
    create.restype=wintypes.HANDLE
    control=kernel.DeviceIoControl
    control.argtypes=[wintypes.HANDLE,wintypes.DWORD,wintypes.LPVOID,
                        wintypes.DWORD,wintypes.LPVOID,wintypes.DWORD,
                        ctypes.POINTER(wintypes.DWORD),wintypes.LPVOID]
    control.restype=wintypes.BOOL
    close=kernel.CloseHandle
    close.argtypes=[wintypes.HANDLE]
    close.restype=wintypes.BOOL
    mount=str(path).replace("/", "\\").rstrip("\\") + "\\"
    name=ctypes.create_unicode_buffer(1024)
    if not get_name(mount,name,len(name)):
        return False
    handle=create(name.value.rstrip("\\"),0,7,None,3,0,None)
    if handle in (None,ctypes.c_void_p(-1).value):
        return False
    try:
        query=ctypes.create_string_buffer(12)
        response=ctypes.create_string_buffer(4096)
        count=wintypes.DWORD()
        worked=control(handle,0x002D1400,query,len(query),
                         response,len(response),ctypes.byref(count),None)
        if not worked or count.value < 32:
            return False
        return int.from_bytes(response.raw[28:32], "little") == 7
    finally:
        close(handle)
def mac_usb_volume(path):
    try:
        result=subprocess.run(
            ["/usr/sbin/diskutil", "info", "-plist",str(path)],
            capture_output=True,timeout=1.5,check=True,
        )
        info=plistlib.loads(result.stdout)
        return any(str(info.get(key, "")).casefold() == "usb"
                   for key in ("BusProtocol", "Protocol"))
    except (OSError,ValueError,subprocess.SubprocessError,
            plistlib.InvalidFileException):
        return False
def usb_volume(volume,path):
    try:
        if sys.platform.startswith("linux"):
            return linux_usb_volume(os.fsdecode(bytes(volume.device())))
        if sys.platform == "win32":
            return windows_usb_volume(path)
        if sys.platform == "darwin":
            return mac_usb_volume(path)
    except (OSError,ValueError,AttributeError):
        pass
    return False
def mounted_devices():
    seen=set()
    devices=[]
    for volume in QStorageInfo.mountedVolumes():
        if not volume.isValid() or not volume.isReady() or volume.isRoot():
            continue
        path=Path(volume.rootPath())
        if str(path) in seen or not usb_volume(volume,path):
            continue
        seen.add(str(path))
        name=volume.displayName() or volume.name() or str(path)
        label = f"{name} ({path})" if name != str(path) else str(path)
        devices.append((label,path))
    return sorted(devices,key=lambda entry:str(entry[1]).casefold())
