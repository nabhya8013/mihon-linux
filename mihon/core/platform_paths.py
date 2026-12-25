"""Platform data paths and Java runtime discovery."""
import os
import shutil
import sys
from pathlib import Path


def user_data_dir(platform=None, environ=None, home=None):
    """Keep the existing Linux location and use LocalAppData on Windows."""
    platform = sys.platform if platform is None else platform
    environ = os.environ if environ is None else environ
    home = Path.home() if home is None else Path(home)
    if environ.get("XDG_DATA_HOME"):
        base = Path(environ["XDG_DATA_HOME"])
    elif platform == "win32":
        base = Path(environ.get("LOCALAPPDATA") or home / "AppData" / "Local")
    elif platform == "darwin":
        base = home / "Library" / "Application Support"
    else:
        base = Path(environ.get("XDG_DATA_HOME") or home / ".local" / "share")
    return base / "mihon-linux"


DATA_DIR = user_data_dir()


def find_java(environ=None, platform=None):
    """Find a bundled or configured Java executable, then search PATH."""
    environ = os.environ if environ is None else environ
    platform = sys.platform if platform is None else platform
    executable = "java.exe" if platform == "win32" else "java"
    for variable in ("MIHON_JAVA_HOME", "JAVA_HOME"):
        home = environ.get(variable)
        if home:
            candidate = Path(home) / "bin" / executable
            if candidate.is_file():
                return str(candidate)
    bundled = Path(sys.executable).resolve().parent / "runtime" / "bin" / executable
    if bundled.is_file():
        return str(bundled)
    return shutil.which(executable, path=environ.get("PATH", os.defpath))
