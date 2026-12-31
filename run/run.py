import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
def run_root():
    return Path(__file__).resolve().parent.parent
sys.path.insert(0,str(run_root() / "opt"))
from paths import paths_tr,paths_error,paths_run
def run_out_dir():
    return run_root() / "out"
def run_env_dir():
    return run_out_dir() / "env"
def run_res_dir():
    return run_out_dir() / "res"
def run_link_path():
    return run_root() / "src" / "ui" / "res"
def run_env_python():
    if os.name == "nt":
        return run_env_dir() / "Scripts" / "python.exe"
    return run_env_dir() / "bin" / "python"
def run_env_vars():
    values=os.environ.copy()
    values.pop("PYTHONHOME",None)
    values["VIRTUAL_ENV"]=str(run_env_dir())
    values["PATH"]=os.pathsep.join(
        [str(run_env_python().parent),values.get("PATH", "")]
    )
    return values
def run_script(script,*args):
    paths_run(
        [str(run_env_python()), "-B",str(script),*args],
        env=run_env_vars(),
        cwd=script.parent,
        app_logs=script.name == "start.py",
    )
def run_create_env():
    run_out_dir().mkdir(exist_ok=True)
    from env import env_create
    env_create()
def run_copy_images():
    run_res_dir().mkdir(parents=True,exist_ok=True)
    source=run_root() / "img"
    if source.is_dir():
        shutil.copytree(source,run_res_dir(),dirs_exist_ok=True)
def run_unlink_res():
    link=run_link_path()
    if link.is_symlink():
        link.unlink()
    elif os.name == "nt" and os.path.lexists(link):
        os.rmdir(link)
def run_confirm(message):
    print(message)
    try:
        while input(paths_tr("Press Enter to continue (Ctrl+C to cancel): ")).strip():
            pass
    except EOFError:
        raise KeyboardInterrupt from None
def run_launcher_directory():
    launcher=os.environ.get("COUBICALS_PY_LAUNCHER") or os.environ.get("CU" + "BES_PY_LAUNCHER") or shutil.which("py.exe")
    if not launcher:
        candidate=Path(os.environ.get("LOCALAPPDATA",""))/"Microsoft"/"WindowsApps"/"py.exe"
        if candidate.is_file():
            launcher=str(candidate)
    if not launcher or Path(launcher).name.casefold()!="py.exe" or not Path(launcher).is_absolute():
        raise OSError(paths_tr("Python launcher not found; run run/run.bat first"))
    return str(Path(launcher).parent)
def run_add_launcher_path():
    import winreg
    directory=run_launcher_directory()
    def normalized(value):
        return os.path.normcase(os.path.normpath(os.path.expandvars(value.strip().strip('"'))))
    def read(key):
        try:
            existing,kind=winreg.QueryValueEx(key,"Path")
        except FileNotFoundError:
            existing,kind="",winreg.REG_EXPAND_SZ
        if not isinstance(existing,str) or kind not in (winreg.REG_SZ,winreg.REG_EXPAND_SZ):
            raise OSError("Invalid user PATH registry value")
        return existing,kind
    def present(existing):
        return normalized(directory) in {normalized(part) for part in existing.split(";") if part.strip()}
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER,"Environment",0,winreg.KEY_QUERY_VALUE) as key:
            existing,_=read(key)
    except FileNotFoundError:
        existing=""
    if present(existing):
        print(paths_tr("Python launcher directory already in user PATH"))
        return
    run_confirm(paths_tr("Add the Python launcher directory to your user PATH: {path}",path=directory))
    with winreg.CreateKeyEx(winreg.HKEY_CURRENT_USER,"Environment",0,winreg.KEY_QUERY_VALUE|winreg.KEY_SET_VALUE) as key:
        existing,kind=read(key)
        if not present(existing):
            value=existing+("" if not existing or existing.endswith(";") else ";")+directory
            winreg.SetValueEx(key,"Path",0,kind,value)
    current=os.environ.get("PATH","")
    if normalized(directory) not in {normalized(part) for part in current.split(";") if part.strip()}:
        os.environ["PATH"]=current+(";" if current and not current.endswith(";") else "")+directory
    try:
        import ctypes
        ctypes.windll.user32.SendMessageTimeoutW(0xffff,0x001A,0,ctypes.c_wchar_p("Environment"),2,1000,None)
    except (AttributeError,OSError,TypeError):
        pass
    print(paths_tr("Python launcher directory added to user PATH"))
def run_setup():
    if os.name=="nt":
        run_add_launcher_path()
        run_confirm(paths_tr("Prepare the Coubicals virtual environment in out/env/"))
    run_create_env()
    helper=run_root() / "opt" / "stats.py"
    if not helper.is_file():
        helper=run_root() / "opt" / "setupstats.py"
    with tempfile.TemporaryDirectory(prefix="coubicals-setup-") as directory:
        transcript=Path(directory) / "setup.log"
        transcript.touch()
        try:
            if os.name=="nt":
                run_confirm(paths_tr("Install and verify application dependencies"))
            run_script(helper, "capture",str(transcript))
            if os.name=="nt":
                run_confirm(paths_tr("Copy resources and write the setup report"))
            run_copy_images()
            run_unlink_res()
        except (OSError,subprocess.CalledProcessError,KeyboardInterrupt) as error:
            try:
                with transcript.open("a",encoding="utf-8") as stream:
                    stream.write((paths_tr("setup cancelled") if isinstance(error,KeyboardInterrupt) else paths_tr("error: {error}",error=paths_error(error))) + "\n")
                run_script(helper, "report",str(transcript), "incomplete")
            except (OSError,subprocess.CalledProcessError):
                pass
            raise
        run_script(helper, "report",str(transcript), "complete")
    print(paths_tr("setup done"))
def run_boot():
    root=run_root()
    if not any((root / name).exists() for name in (".coubicals-export", ".cu" + "bes-export")):
        from info import sync_about
        sync_about(root)
    if not run_env_python().exists():
        print(paths_tr("env missing, run setup"))
        return
    run_unlink_res()
    run_script(run_root() / "src" / "start.py")
def run_clean():
    run_unlink_res()
    output=run_out_dir()
    if output.is_symlink() or getattr(output, "is_junction",lambda:False)():
        raise OSError(paths_tr("out/ is not a regular directory"))
    for name in ("env", "res"):
        path=output / name
        if path.is_symlink():
            path.unlink()
        elif getattr(path, "is_junction",lambda:False)():
            os.rmdir(path)
        elif path.is_dir():
            shutil.rmtree(path)
        elif path.exists():
            path.unlink()
    if output.is_dir() and not any(output.iterdir()):
        output.rmdir()
    print(paths_tr("clean done"))
def run_clear():
    sys.stdout.flush()
    if os.name == "nt":
        subprocess.run("cls",shell=True,check=True)
    else:
        subprocess.run(["clear"],check=True)
def run_show_menu():
    print(paths_tr("s -- setup env"))
    print(paths_tr("b -- boot env"))
    print(paths_tr("c -- clean env"))
    print(paths_tr("k -- clear"))
    print(paths_tr("m -- show menu"))
    print(paths_tr("x -- exit"))
def run_read_command():
    try:
        return input("> ").strip().lower()
    except (EOFError,KeyboardInterrupt):
        print()
        return "x"
def run_execute(command):
    actions={
        "s":run_setup, "b":run_boot, "c":run_clean,
        "k":run_clear, "m":run_show_menu,
    }
    action=actions.get(command)
    if action is None:
        return
    try:
        action()
    except (OSError,subprocess.CalledProcessError) as error:
        print(paths_tr("error: {error}",error=paths_error(error)))
    except KeyboardInterrupt:
        print("\n"+paths_tr("setup cancelled") if command=="s" else "")
def run_main():
    run_show_menu()
    while (command := run_read_command()) != "x":
        run_execute(command)
if __name__ == "__main__":
    run_main()
