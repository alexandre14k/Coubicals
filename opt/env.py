import os
import subprocess
import sys
import venv
from pathlib import Path
from paths import paths_tr
def env_dir():
    return Path(__file__).resolve().parent.parent / "out" / "env"
def env_python():
    if os.name == "nt":
        return env_dir() / "Scripts" / "python.exe"
    return env_dir() / "bin" / "python"
def env_succeeds(*args):
    result=subprocess.run(
        [str(env_python()),*args],stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,check=False,
    )
    return result.returncode == 0
def env_create():
    if os.name == "nt" and sys.version_info[:2] != (3,14):
        raise OSError(paths_tr("Use run/run.bat with Python 3.14 on Windows"))
    if not env_python().exists():
        venv.EnvBuilder(with_pip=True).create(env_dir())
    if os.name == "nt" and not env_succeeds("-c", "import sys; assert sys.version_info[:2] == (3,14)"):
        raise OSError(paths_tr("Incompatible out/env. Run run/run.bat to migrate it safely."))
def env_repair_pip():
    if not env_succeeds("-m", "pip", "--version"):
        subprocess.run([str(env_python()), "-m", "ensurepip", "--upgrade"],check=True)
def env_setup():
    env_create()
    env_repair_pip()
    return env_python()
