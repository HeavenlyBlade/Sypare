import sys
from pathlib import Path


def app_root() -> Path:
    if getattr(sys, "frozen", False):
        return Path(sys.executable).parent
    return Path(__file__).resolve().parent.parent


def resource_path(relative: str) -> Path:
    base = Path(getattr(sys, "_MEIPASS", app_root()))
    return base / relative
