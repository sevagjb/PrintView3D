"""Finding the user's FreeCAD and using it to show FreeCAD documents and STEP files in 3D.

PrintView3D does not include FreeCAD's geometry engine. When FreeCAD is
installed, its command-line program (FreeCADCmd) is started hidden in the
background with resources/freecad_export.py, which turns the visible objects
(or the parts of a STEP file) into STL meshes. The result is cached, so opening the same file again is
instant. Without FreeCAD, only the preview picture and the object list are
shown (see loaders.freecad).
"""

from __future__ import annotations

import glob
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import time
from dataclasses import dataclass
from typing import Optional

from .loaders.freecad import FreeCADDoc, read_fcstd
from .loaders.mesh import MeshPart, ModelData, load_stl
from .loaders.step import header_meta, read_step_header
from .safefile import private_folder
from .trust import from_internet, in_drop_folder, which

FREECAD_EXTENSIONS = (".fcstd",)
TIMEOUT = 180
# The oldest FreeCAD that may open FreeCAD documents by itself. In older ones a crafted document can
# run Python code (CVE-2026-34789), write files anywhere (CVE-2026-73234) and read local files
# (CVE-2026-73235) as soon as it is opened. All fixed in 1.1.2:
# https://github.com/FreeCAD/FreeCAD/releases/tag/1.1.2
# STEP files don't go through that code. When this changes, also check README.md and docs/cad*.md.
SAFE_VERSION = (1, 1, 2)


@dataclass
class FreeCADInstall:
    cmd: list[str]          # command for the headless FreeCADCmd
    gui: list[str]          # command that opens FreeCAD itself
    where: str = ""         # the path / package shown in Settings


# ------------------------------------------------------------------ finding
def _win_candidates() -> list[str]:
    roots = [os.environ.get(v, "") for v in ("ProgramFiles", "ProgramW6432", "ProgramFiles(x86)")]
    roots.append(os.path.join(os.environ.get("LOCALAPPDATA", ""), "Programs"))
    found = []
    for r in filter(None, roots):
        for d in sorted(glob.glob(os.path.join(r, "FreeCAD*")), reverse=True):   # newest first
            found.append(os.path.join(d, "bin"))
    return found


def _from_bin_dir(bindir: str) -> Optional[FreeCADInstall]:
    exe = ".exe" if sys.platform == "win32" else ""
    cmd = next((os.path.join(bindir, n + exe) for n in ("freecadcmd", "FreeCADCmd")
                if os.path.isfile(os.path.join(bindir, n + exe))), None)
    gui = next((os.path.join(bindir, n + exe) for n in ("freecad", "FreeCAD")
                if os.path.isfile(os.path.join(bindir, n + exe))), None)
    if cmd:
        return FreeCADInstall([cmd], [gui or cmd], bindir)
    return None


def from_path(path: str) -> Optional[FreeCADInstall]:
    """An install from a program file the user picked (FreeCAD, FreeCADCmd or an AppImage)."""
    if not path or not os.path.isfile(path):
        return None
    if path.lower().endswith(".appimage"):
        return FreeCADInstall([path, "freecadcmd"], [path], path)
    found = _from_bin_dir(os.path.dirname(path))
    if found:
        return found
    return FreeCADInstall([path], [path], path)


def find_freecad(user_path: str = "") -> Optional[FreeCADInstall]:
    if user_path:
        found = from_path(user_path)
        if found:
            return found
    if sys.platform == "win32":
        for d in _win_candidates():
            found = _from_bin_dir(d)
            if found:
                return found
    elif sys.platform == "darwin":
        for app in glob.glob("/Applications/FreeCAD*.app") + glob.glob(os.path.expanduser("~/Applications/FreeCAD*.app")):
            found = _from_bin_dir(os.path.join(app, "Contents", "Resources", "bin"))
            if found:
                return found
    for name in ("freecadcmd", "FreeCADCmd", "freecadcmd-daily"):
        p = which(name)
        if p:
            gui = which("freecad") or which("FreeCAD") or p
            return FreeCADInstall([p], [gui], p)
    if sys.platform.startswith("linux"):
        if which("snap") and os.path.exists("/snap/bin/freecad.cmd"):
            return FreeCADInstall(["/snap/bin/freecad.cmd"], ["/snap/bin/freecad"], "snap: freecad")
        flatpak = which("flatpak")
        if flatpak and _flatpak_has(flatpak, "org.freecad.FreeCAD"):
            return FreeCADInstall([flatpak, "run", "--command=FreeCADCmd", "org.freecad.FreeCAD"],
                                  [flatpak, "run", "org.freecad.FreeCAD"], "Flatpak: org.freecad.FreeCAD")
        home = os.path.expanduser("~")
        # Not Downloads, the Desktop or the home folder itself: a web page can put a file there.
        for d in (os.path.join(home, "Applications"), "/opt"):
            for p in sorted(glob.glob(os.path.join(d, "FreeCAD*.AppImage")), reverse=True):
                if in_drop_folder(p):
                    continue
                return FreeCADInstall([p, "freecadcmd"], [p], p)
    return None


def _flatpak_has(flatpak: str, app_id: str) -> bool:
    from .slicer import clean_environment
    try:
        r = subprocess.run([flatpak, "info", app_id], capture_output=True, timeout=10,
                           env=clean_environment())
        return r.returncode == 0
    except (OSError, subprocess.SubprocessError):
        return False


# ------------------------------------------------------------- conversion
def cache_dir() -> str:
    """In the user's home (not /tmp: a Flatpak FreeCAD cannot see our /tmp)."""
    if sys.platform == "win32":
        base = os.environ.get("LOCALAPPDATA") or os.path.expanduser("~")
        return os.path.join(base, "PrintView3D", "cache", "freecad")
    if sys.platform == "darwin":
        return os.path.join(os.path.expanduser("~"), "Library", "Caches", "PrintView3D", "freecad")
    base = os.environ.get("XDG_CACHE_HOME") or os.path.join(os.path.expanduser("~"), ".cache")
    return os.path.join(base, "printview3d", "freecad")


def _job_dir(path: str, names: list[str], kind: str = "fcstd") -> str:
    st = os.stat(path)
    key = f"{os.path.abspath(path)}|{st.st_size}|{st.st_mtime_ns}|{','.join(names)}|{kind}|3"
    return os.path.join(cache_dir(), hashlib.sha1(key.encode("utf-8")).hexdigest()[:16])


MAX_CACHE_BYTES = 2 * 1024 ** 3      # converted files kept, so a file opens fast the next time
_DAY = 24 * 3600


def clean_cache(keep: str = "", now: Optional[float] = None) -> None:
    """Remove converted files not used for 30 days, then the oldest while they take more than
    MAX_CACHE_BYTES together; and the STLs made for a slicer after a week. What was used in the last
    day stays: another window or a slicer may still be reading it."""
    now = time.time() if now is None else now

    def entries(folder: str) -> list[tuple[float, int, str]]:
        """(last used, bytes, path) of what is in a folder, oldest first."""
        out = []
        try:
            found = list(os.scandir(folder))
        except OSError:
            return out
        for e in found:
            try:
                inside = os.scandir(e.path) if e.is_dir(follow_symlinks=False) else [e]
                out.append((e.stat(follow_symlinks=False).st_mtime,
                            sum(f.stat(follow_symlinks=False).st_size for f in inside), e.path))
            except OSError:
                pass
        return sorted(out)

    def remove(path: str) -> None:
        if os.path.isdir(path) and not os.path.islink(path):
            shutil.rmtree(path, ignore_errors=True)
        else:
            try:
                os.remove(path)
            except OSError:
                pass

    jobs = entries(cache_dir())
    total = sum(size for _, size, _ in jobs)
    for used, size, path in jobs:
        if path == keep or now - used < _DAY:
            continue
        if now - used > 30 * _DAY or total > MAX_CACHE_BYTES:
            remove(path)
            total -= size
    for used, _, path in entries(os.path.join(os.path.dirname(cache_dir()), "to-slicer")):
        if path != keep and now - used > 7 * _DAY:
            remove(path)


def _script_path() -> str:
    here = os.path.dirname(os.path.abspath(__file__))
    return os.path.join(here, "resources", "freecad_export.py")


class FreeCADError(RuntimeError):
    pass


class FreeCADTooOld(FreeCADError):
    """The installed FreeCAD has known security holes; it did not open the document."""

    def __init__(self, version: str):
        super().__init__(f"FreeCAD {version} is older than {safe_version()}.")
        self.version = version


def safe_version() -> str:
    return ".".join(map(str, SAFE_VERSION))


# What FreeCAD needs to run. Everything else stays out: sign-in tokens and passwords that some people
# keep in environment variables, and settings such as PYTHONPATH that make it load other code.
_ENV_KEEP = re.compile(
    r"PATH|PATHEXT|HOME|USER|LOGNAME|USERNAME|USERPROFILE|HOMEDRIVE|HOMEPATH|APPDATA|LOCALAPPDATA|PROGRAMDATA|"
    r"ALLUSERSPROFILE|PUBLIC|PROGRAMFILES(\(X86\))?|PROGRAMW6432|COMMONPROGRAM(FILES(\(X86\))?|W6432)|"
    r"SYSTEMROOT|SYSTEMDRIVE|WINDIR|COMSPEC|OS|PROCESSOR_\w+|NUMBER_OF_PROCESSORS|TEMP|TMP|TMPDIR|"
    r"LANG|LANGUAGE|LC_\w+|TZ|XDG_\w+|DISPLAY|WAYLAND_DISPLAY|XAUTHORITY|DBUS_SESSION_BUS_ADDRESS|"
    r"LD_LIBRARY_PATH|FLATPAK_\w+|SNAP_\w+|APPIMAGE_EXTRACT_AND_RUN|QT_QPA_PLATFORM|__CF_USER_TEXT_ENCODING",
    re.I)


def _conversion_environment() -> dict:
    from .slicer import clean_environment
    return {k: v for k, v in clean_environment().items() if _ENV_KEEP.fullmatch(k)}


def is_converted(path: str, names: list[str], kind: str = "fcstd") -> bool:
    """Whether this file was converted before: showing it again does not start FreeCAD."""
    return os.path.isfile(os.path.join(_job_dir(path, names, kind), "result.json"))


def needs_question(path: str, names: list[str], kind: str = "fcstd") -> bool:
    """Whether to ask before FreeCAD opens this file: it came from the internet and is new."""
    zip_cache = os.path.join(os.path.dirname(cache_dir()), "zip")          # = archive.cache_root()
    return from_internet(path, zip_cache) and not is_converted(path, names, kind)


def convert(install: FreeCADInstall, path: str, names: list[str], kind: str = "fcstd",
            info: Optional[dict] = None) -> list[tuple[str, str]]:
    """Run FreeCAD hidden; returns [(object label, stl path)]. Uses the cache when possible.
    kind "fcstd": the named objects of a FreeCAD document; "step": all parts of a STEP file."""
    out = _job_dir(path, names, kind)
    result_file = os.path.join(out, "result.json")
    if not os.path.isfile(result_file):
        private_folder(cache_dir())
        os.makedirs(out, exist_ok=True)
        script = os.path.join(out, "freecad_export.py")
        shutil.copyfile(_script_path(), script)
        job = os.path.join(out, "job.json")
        with open(job, "w", encoding="utf-8") as f:
            json.dump({"file": os.path.abspath(path), "objects": names, "out_dir": out, "type": kind,
                       "min_version": SAFE_VERSION if kind == "fcstd" else None}, f)
        env = _conversion_environment()
        env["PRINTVIEW3D_FREECAD_JOB"] = job
        kwargs = {}
        if sys.platform == "win32":
            kwargs["creationflags"] = 0x08000000           # CREATE_NO_WINDOW: no console flashes up
        try:
            subprocess.run(install.cmd + [script], env=env, cwd=out, timeout=TIMEOUT,
                           stdin=subprocess.DEVNULL, capture_output=True, **kwargs)
        except subprocess.TimeoutExpired:
            raise FreeCADError("FreeCAD took too long to convert this file.") from None
        except OSError as e:
            raise FreeCADError(f"Could not start FreeCAD: {e}") from None
        if not os.path.isfile(result_file):
            raise FreeCADError("FreeCAD did not convert the file.")
    with open(result_file, encoding="utf-8") as f:
        result = json.load(f)
    try:
        os.utime(out)                                 # "last used", for clean_cache
    except OSError:
        pass
    clean_cache(out)
    if result.get("too_old"):
        shutil.rmtree(out, ignore_errors=True)        # try again after FreeCAD is updated
        raise FreeCADTooOld(result.get("version", ""))
    if info is not None:
        info.update(result)
    objs = [(o["label"], o["stl"]) for o in result.get("objects", []) if os.path.isfile(o["stl"])]
    if not objs and result.get("errors"):
        shutil.rmtree(out, ignore_errors=True)        # don't cache a failure
        raise FreeCADError(result["errors"][-1].strip().splitlines()[-1])
    return objs


# ------------------------------------------------------------------ loading
def doc_meta(doc: FreeCADDoc) -> dict:
    meta = {}
    if doc.version:
        meta["Created with"] = f"FreeCAD {doc.version}"
    if doc.label:
        meta["Title"] = doc.label
    return meta


def load_fcstd(path: str, progress=None, install: Optional[FreeCADInstall] = None,
               trusted: bool = False) -> ModelData:
    """A FreeCAD document as a model: real 3D through FreeCAD when installed,
    otherwise no parts (the viewer then shows the preview picture and object list).
    A file from the internet gets the status "ask" and no parts, unless it is trusted."""
    doc = read_fcstd(path)
    shown = doc.shown()
    m = ModelData(parts=[], meta=doc_meta(doc), thumbnail=doc.thumbnail)
    m.freecad = {"doc": doc, "shown": shown, "status": "no_freecad", "error": "", "install": install}
    if progress:
        progress(0.1)
    if install is None or not shown:
        if not shown:
            m.freecad["status"] = "links_outside" if doc.links_outside() else "nothing_visible"
        return m
    names = [o.name for o in shown]
    if not trusted and needs_question(path, names):
        m.freecad["status"] = "ask"
        return m
    try:
        objs = convert(install, path, names)
    except FreeCADTooOld as e:
        m.freecad.update(status="too_old", error=str(e), version=e.version)
        return m
    except FreeCADError as e:
        m.freecad.update(status="failed", error=str(e))
        return m
    for i, (label, stl) in enumerate(objs):
        part = load_stl(stl).parts[0]
        m.parts.append(MeshPart(label, part.vertices, part.faces))
        if progress:
            progress(0.2 + 0.8 * (i + 1) / len(objs))
    m.freecad["status"] = "ok"
    return m


def load_step(path: str, progress=None, install: Optional[FreeCADInstall] = None,
              trusted: bool = False) -> ModelData:
    """A STEP file: the header details always; the 3D model through FreeCAD when installed.
    A file from the internet gets the status "ask" and no parts, unless it is trusted."""
    m = ModelData(parts=[], meta=header_meta(read_step_header(path)))
    m.freecad = {"doc": None, "shown": [], "status": "no_freecad", "error": "", "install": install,
                 "source": "step"}
    if progress:
        progress(0.1)
    if install is None:
        return m
    if not trusted and needs_question(path, [], "step"):
        m.freecad["status"] = "ask"
        return m
    result: dict = {}
    try:
        objs = convert(install, path, [], "step", result)
    except FreeCADError as e:
        m.freecad.update(status="failed", error=str(e))
        return m
    for i, (label, stl) in enumerate(objs):
        part = load_stl(stl).parts[0]
        m.parts.append(MeshPart(label, part.vertices, part.faces))
        if progress:
            progress(0.2 + 0.8 * (i + 1) / len(objs))
    if not m.parts:
        m.freecad.update(status="failed", error="FreeCAD found no solid shapes in this file.")
        return m
    m.freecad["status"] = "ok"
    m.freecad["named_parts"] = not result.get("fallback", False)
    return m


def export_stl(parts: list[MeshPart], path: str) -> str:
    """Write the parts as one binary STL (for sending a model to a slicer that cannot read its format)."""
    from .loaders.mesh import write_binary_stl
    return write_binary_stl(parts, path)


def open_in_freecad(install: FreeCADInstall, path: str) -> None:
    from .slicer import clean_environment
    kwargs = {"start_new_session": True} if sys.platform != "win32" else {}
    subprocess.Popen(install.gui + [path], env=clean_environment(), stdin=subprocess.DEVNULL,
                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, **kwargs)
