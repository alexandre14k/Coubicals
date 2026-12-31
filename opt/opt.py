import subprocess
import sys
from env import env_python,env_setup
from ext import ext_setup
from paths import paths_tr,paths_root,paths_run,paths_error
def opt_boot_script():
    return paths_root() / "src" / "start.py"
def opt_metadata():
    root=paths_root()
    if not any((root / name).exists() for name in (".coubicals-export", ".cu" + "bes-export")):
        from info import sync_about
        sync_about(root)
def opt_setup():
    opt_metadata()
    ext_setup(env_setup())
def opt_boot():
    opt_metadata()
    if not env_python().exists():
        raise FileNotFoundError(paths_tr("env missing, run setup"))
    script=opt_boot_script()
    paths_run(
        [str(env_python()), "-B",str(script)],
        cwd=script.parent,
        app_logs=True,
    )
def opt_execute(command):
    actions={"setup":opt_setup, "boot":opt_boot}
    action=actions.get(command)
    if action is None:
        print(paths_tr("usage: opt.py setup|boot"))
        return 2
    try:
        action()
    except (OSError,subprocess.CalledProcessError) as error:
        print(paths_tr("error: {error}",error=paths_error(error)))
        return 1
    return 0
def opt_main():
    command=sys.argv[1] if len(sys.argv) > 1 else ""
    sys.exit(opt_execute(command))
if __name__ == "__main__":
    opt_main()
