"""Which files and folders deserve extra care: files that came from the internet, and folders where
anything a browser saves ends up."""

from __future__ import annotations

import os
import re
import shutil
import sys
import tempfile
from typing import Optional


def inside(path: str, folder: str) -> bool:
    """Whether path lies in folder (or is it), with links followed."""
    if not path or not folder:
        return False
    try:
        p, f = (os.path.normcase(os.path.realpath(x)) for x in (path, folder))
        return os.path.commonpath([p, f]) == f
    except (OSError, ValueError):                   # e.g. another drive on Windows
        return False


def _xdg_folders() -> list[str]:
    """Linux: Downloads and Desktop under their own names (~/Téléchargements, ...)."""
    base = os.environ.get("XDG_CONFIG_HOME") or os.path.join(os.path.expanduser("~"), ".config")
    try:
        with open(os.path.join(base, "user-dirs.dirs"), encoding="utf-8", errors="replace") as f:
            text = f.read(64 * 1024)
    except OSError:
        return []
    home = os.path.expanduser("~")
    found = [p.replace("$HOME", home, 1) for p in
             re.findall(r'^\s*XDG_(?:DOWNLOAD|DESKTOP)_DIR="([^"]+)"', text, re.M)]
    # A folder that is not set up points to the home folder itself: that says nothing.
    return [p for p in found if os.path.isabs(p) and os.path.normpath(p) != os.path.normpath(home)]


def drop_folders() -> list[str]:
    """Downloads and Desktop: a program there may have been put there by a web page."""
    home = os.path.expanduser("~")
    dirs = [os.path.join(home, "Downloads"), os.path.join(home, "Desktop")]
    return dirs + (_xdg_folders() if sys.platform.startswith("linux") else [])


def in_drop_folder(path: str) -> bool:
    # The place it is started from counts: a link the user made elsewhere to a program in
    # Downloads was made on purpose.
    folder = os.path.dirname(os.path.abspath(path))
    return any(inside(folder, d) for d in drop_folders())


def which(name: str) -> Optional[str]:
    """Like shutil.which, but never from the current folder (Windows looks there first) or from
    Downloads or Desktop, whatever the PATH says."""
    for d in os.environ.get("PATH", os.defpath).split(os.pathsep):
        d = d.strip('"')
        if not os.path.isabs(d):                    # "", "." and other folders relative to this one
            continue
        found = shutil.which(os.path.join(d, name))
        if found and not in_drop_folder(found):
            return found
    return None


def _marked_as_downloaded(path: str) -> bool:
    """The mark browsers and mail programs put on a file they saved."""
    try:
        if sys.platform == "win32":
            with open(path + ":Zone.Identifier", encoding="utf-8", errors="replace") as f:
                m = re.search(r"^\s*ZoneId\s*=\s*(\d+)", f.read(4096), re.M)
            return bool(m) and int(m.group(1)) >= 3     # 3 = internet, 4 = restricted sites
        if sys.platform == "darwin":
            import ctypes
            get = ctypes.CDLL(None).getxattr
            get.restype = ctypes.c_ssize_t
            get.argtypes = [ctypes.c_char_p, ctypes.c_char_p, ctypes.c_void_p, ctypes.c_size_t,
                            ctypes.c_uint32, ctypes.c_int]
            return get(os.fsencode(path), b"com.apple.quarantine", None, 0, 0, 0) >= 0
        return "user.xdg.origin.url" in os.listxattr(path)
    except (OSError, AttributeError, ValueError):
        return False


def from_internet(path: str, zip_cache: str = "") -> bool:
    """Whether a file probably came from someone else: marked as downloaded, in Downloads or on the
    Desktop, unpacked from a ZIP, in the folder for temporary files (mail attachments), or on a
    network share."""
    path = os.path.abspath(path)
    if path.startswith(("\\\\", "//")) or (sys.platform == "win32" and os.path.realpath(path).startswith("\\\\")):
        return True                                 # also a drive letter that stands for a share
    folders = drop_folders() + [tempfile.gettempdir(), zip_cache]
    return any(inside(path, d) for d in folders) or _marked_as_downloaded(path)
