"""Find and launch slicers.

PrintView3D can hand the current file to any slicer. Known slicers are listed
in SLICERS and found automatically; any other program can be chosen as a
"Custom" slicer in Settings.

Detection for a known slicer, in order:
  1. A path the user picked manually (Settings)
  Windows:
  2. "App Paths" registry entries
  3. Uninstall entries whose display name matches the slicer
  4. Common install folders (Program Files, LocalAppData)
  Linux:
  2. AppImages in the usual places (~/Applications, ~/bin, /opt, ...)
  3. Flatpak and Snap launchers
  4. Programs installed in /opt/<name>/
  Everywhere:
  5. The PATH (distribution packages, portable installs)
The newest version wins when several copies are installed.

Programs in Downloads or on the Desktop are never picked by themselves: a web page can put a file
there. Choosing one in Settings works, because then the user decided.

All slicers listed here accept a file path on the command line, which is
how Windows "Open with" and Linux file managers start them too.
"""

from __future__ import annotations

import glob
import os
import re
import subprocess
import sys
from dataclasses import dataclass, field
from typing import Optional

from .trust import in_drop_folder, which

CUSTOM = "custom"


@dataclass(frozen=True)
class Slicer:
    id: str
    name: str
    exe_names: tuple[str, ...]                 # exact file names, most likely first
    keywords: tuple[str, ...]                  # fallback: exe name contains one of these
    display_name: str                          # regex for the Windows uninstall entry
    folders: tuple[str, ...] = field(default_factory=tuple)  # globs under Program Files etc.
    # Linux: command names on the PATH, and the text that identifies the slicer in
    # AppImage / Flatpak / Snap file names (compared without spaces, - and _).
    linux_bins: tuple[str, ...] = field(default_factory=tuple)
    linux_match: tuple[str, ...] = field(default_factory=tuple)


SLICERS: list[Slicer] = [
    Slicer("creality_print", "Creality Print",
           ("CrealityPrint.exe", "Creality Print.exe", "CrealityPrint6.exe"),
           ("crealityprint", "creality print"),
           r"creality\s*print",
           (r"Creality\Creality Print*", "Creality Print*", "CrealityPrint*",
            r"Programs\Creality*", r"Programs\Creality\Creality Print*"),
           ("CrealityPrint", "crealityprint", "creality-print"), ("crealityprint",)),
    Slicer("orcaslicer", "OrcaSlicer",
           ("orca-slicer.exe", "OrcaSlicer.exe"),
           ("orca-slicer", "orcaslicer"),
           r"^orca\s*slicer",
           ("OrcaSlicer*", r"Programs\OrcaSlicer*"),
           ("orca-slicer", "OrcaSlicer", "orcaslicer"), ("orcaslicer",)),
    Slicer("bambu_studio", "Bambu Studio",
           ("bambu-studio.exe", "BambuStudio.exe"),
           ("bambu-studio", "bambustudio"),
           r"bambu\s*studio",
           (r"Bambu Studio*", r"BambuStudio*", r"Bambu Lab\Bambu Studio*"),
           ("bambu-studio", "BambuStudio", "bambustudio"), ("bambustudio",)),
    Slicer("prusaslicer", "PrusaSlicer",
           ("prusa-slicer.exe", "PrusaSlicer.exe"),
           ("prusa-slicer", "prusaslicer"),
           r"prusa\s*slicer",
           (r"Prusa3D\PrusaSlicer*", r"PrusaSlicer*"),
           ("prusa-slicer", "PrusaSlicer", "prusaslicer"), ("prusaslicer",)),
    Slicer("cura", "UltiMaker Cura",
           ("UltiMaker-Cura.exe", "Ultimaker-Cura.exe", "Cura.exe"),
           ("ultimaker-cura", "cura"),
           r"\bcura\b",
           ("UltiMaker Cura*", "Ultimaker Cura*"),
           ("cura", "ultimaker-cura", "UltiMaker-Cura"), ("ultimakercura", "comultimakercura")),
    Slicer("elegoo_slicer", "Elegoo Slicer",
           ("elegoo-slicer.exe", "ElegooSlicer.exe"),
           ("elegoo",),
           r"elegoo\s*slicer",
           ("ElegooSlicer*", r"ELEGOO\ElegooSlicer*", "Elegoo Slicer*"),
           ("elegoo-slicer", "ElegooSlicer", "elegooslicer"), ("elegooslicer",)),
    Slicer("anycubic_slicer_next", "Anycubic Slicer Next",
           ("AnycubicSlicerNext.exe", "anycubic-slicer-next.exe"),
           ("anycubic",),
           r"anycubic\s*slicer\s*next",
           ("AnycubicSlicerNext*", r"Anycubic\AnycubicSlicerNext*", "Anycubic Slicer Next*"),
           ("AnycubicSlicerNext", "anycubic-slicer-next", "anycubicslicernext"), ("anycubicslicer",)),
]
BY_ID = {s.id: s for s in SLICERS}

# Slicers that open STEP files themselves; the others get an STL that FreeCAD made.
STEP_SLICERS = frozenset({"orcaslicer", "prusaslicer", "bambu_studio"})


def reads_step(slicer_id: str) -> bool:
    return slicer_id in STEP_SLICERS

# Helper programs that live next to the real slicer and must never be launched.
_EXCLUDE = ("uninst", "update", "crash", "console", "gcodeviewer", "gcode-viewer", "engine",
            "helper", "setup", "redist", "qtwebengine", "dumper", "elevate", "repair")


def slicer_name(slicer_id: str, custom_name: str = "") -> str:
    if slicer_id == CUSTOM:
        return custom_name or "custom slicer"
    s = BY_ID.get(slicer_id)
    return s.name if s else "slicer"


# --------------------------------------------------------------------------
# Detection
# --------------------------------------------------------------------------
# Numbers in a file name that are not the slicer's version: the system it was built for.
_NOT_VERSION = re.compile(r"(?<![A-Za-z])(?:ubuntu|debian|fedora|macos|windows|win|glibc|gtk|webkit2?gtk|x86|x|amd|arm|aarch)[-_ ]?"
                          r"\d+(?:\.\d+)*", re.I)


def _version_key(path: str):
    # Version numbers appear in folder names (Windows) or file names (AppImages): the last 2.8.0 in
    # the path. Without one, the last short number (longer ones are build dates).
    text = _NOT_VERSION.sub(" ", path)
    versions = re.findall(r"(?<![\d.])\d{1,4}(?:\.\d{1,4}){1,3}(?!\d)", text)
    nums = versions[-1].split(".") if versions else re.findall(r"(?<!\d)\d{1,3}(?!\d)", text)[-1:]
    return ([int(n) for n in nums], os.path.getmtime(path) if os.path.exists(path) else 0)


def _usable(path: str) -> bool:
    base = os.path.basename(path).lower()
    return os.path.isfile(path) and not any(x in base for x in _EXCLUDE)


def _exe_in_folder(s: Slicer, folder: str) -> list[str]:
    if not folder or not os.path.isdir(folder):
        return []
    found = [os.path.join(folder, n) for n in s.exe_names if os.path.isfile(os.path.join(folder, n))]
    if not found:
        for p in glob.glob(os.path.join(folder, "*.exe")):
            base = os.path.basename(p).lower()
            if any(k in base for k in s.keywords) and _usable(p):
                found.append(p)
    return [p for p in found if _usable(p)]


# The "Installed apps" list (the registry's Uninstall keys) holds hundreds of programs, and reading
# all of them is the slowest part of finding a slicer on Windows. It used to be read once for every
# known slicer, and slicers were looked for several times while the window was being built, so
# PrintView3D read that whole list dozens of times before it showed. detect_installed() and
# resolve() now read it once per search (_one_reading) and look for every slicer in that copy.
_uninstall_cache: Optional[list] = None
_uninstall_depth = 0


class _one_reading:
    """Within this block, the Installed apps list is read from the registry at most once."""

    def __enter__(self):
        global _uninstall_depth
        _uninstall_depth += 1

    def __exit__(self, *_):
        global _uninstall_depth, _uninstall_cache
        _uninstall_depth -= 1
        if _uninstall_depth == 0:
            _uninstall_cache = None


def _read_uninstall_entries() -> list[tuple[str, list[str]]]:
    """(DisplayName, [DisplayIcon, InstallLocation]) of every program in Installed apps."""
    import winreg

    out: list[tuple[str, list[str]]] = []
    roots = [
        (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall"),
        (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\WOW6432Node\Microsoft\Windows\CurrentVersion\Uninstall"),
        (winreg.HKEY_CURRENT_USER, r"SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall"),
    ]
    for hive, path in roots:
        try:
            root = winreg.OpenKey(hive, path)
        except OSError:
            continue
        with root:
            i = 0
            while True:
                try:
                    sub = winreg.EnumKey(root, i)
                except OSError:
                    break
                i += 1
                try:
                    with winreg.OpenKey(root, sub) as k:
                        try:
                            name = str(winreg.QueryValueEx(k, "DisplayName")[0])
                        except OSError:
                            continue
                        values = []
                        for value in ("DisplayIcon", "InstallLocation"):
                            try:
                                values.append(str(winreg.QueryValueEx(k, value)[0]))
                            except OSError:
                                pass
                        out.append((name, values))
                except OSError:
                    continue
    return out


def _uninstall_entries() -> list[tuple[str, list[str]]]:
    """The Installed apps list: read now, or the copy read earlier in the same search."""
    global _uninstall_cache
    if _uninstall_depth == 0:
        return _read_uninstall_entries()
    if _uninstall_cache is None:
        _uninstall_cache = _read_uninstall_entries()
    return _uninstall_cache


def _registry_candidates(s: Slicer) -> list[str]:
    if sys.platform != "win32":
        return []
    import winreg

    out: list[str] = []
    hives = (winreg.HKEY_CURRENT_USER, winreg.HKEY_LOCAL_MACHINE)
    for hive in hives:
        for exe in s.exe_names:
            try:
                with winreg.OpenKey(hive, rf"SOFTWARE\Microsoft\Windows\CurrentVersion\App Paths\{exe}") as k:
                    out.append(str(winreg.QueryValueEx(k, "")[0]).strip('"'))
            except OSError:
                pass

    name_re = re.compile(s.display_name, re.I)
    for name, values in _uninstall_entries():
        if not name_re.search(name):
            continue
        for v in values:
            v = v.split(",")[0].strip().strip('"')
            if v.lower().endswith(".exe") and _usable(v):
                out.append(v)
            else:
                out.extend(_exe_in_folder(s, v if os.path.isdir(v) else os.path.dirname(v)))
    return out


def _folder_candidates(s: Slicer) -> list[str]:
    if sys.platform != "win32":
        return []
    out = []
    bases = [os.environ.get(v) for v in ("ProgramFiles", "ProgramFiles(x86)", "ProgramW6432", "LOCALAPPDATA")]
    for b in filter(None, bases):
        for pat in s.folders:
            for folder in glob.glob(os.path.join(b, pat)):
                out.extend(_exe_in_folder(s, folder))
    return out


def _norm(text: str) -> str:
    return re.sub(r"[^a-z0-9]", "", text.lower())


def _linux_search_dirs() -> list[str]:
    home = os.path.expanduser("~")
    dirs = [os.path.join(home, d) for d in
            ("Applications", "applications", "Apps", "AppImages", "AppImage", ".local/bin", "bin")]
    dirs += ["/opt", "/usr/local/bin", "/snap/bin",
             "/var/lib/flatpak/exports/bin",
             os.path.join(home, ".local/share/flatpak/exports/bin")]
    return dirs


def _linux_matches(s: Slicer, filename: str) -> bool:
    n = _norm(filename)
    if any(_norm(x) in n for x in _EXCLUDE):
        return False
    return any(m in n for m in s.linux_match)


def _linux_candidates(s: Slicer, search_dirs: Optional[list[str]] = None) -> list[str]:
    """AppImages, Flatpak/Snap launchers and /opt installs whose name matches the slicer."""
    if sys.platform != "linux" and search_dirs is None:
        return []
    out = []
    for d in (search_dirs if search_dirs is not None else _linux_search_dirs()):
        try:
            entries = os.listdir(d)
        except OSError:
            continue
        for name in entries:
            p = os.path.join(d, name)
            if not _linux_matches(s, name):
                continue
            if os.path.isdir(p):
                # e.g. /opt/OrcaSlicer/orca-slicer or /opt/CrealityPrint/AppRun
                for sub in list(s.linux_bins) + ["AppRun", "bin/" + (s.linux_bins[0] if s.linux_bins else "")]:
                    q = os.path.join(p, sub)
                    if os.path.isfile(q) and os.access(q, os.X_OK):
                        out.append(q)
                        break
            elif os.access(p, os.X_OK) and (name.lower().endswith(".appimage")
                                             or "flatpak" in d or d.startswith("/snap")
                                             or d.endswith("bin")):
                out.append(p)
    return out


def _desktop_dirs() -> list[str]:
    home = os.path.expanduser("~")
    data = os.environ.get("XDG_DATA_DIRS", "/usr/local/share:/usr/share").split(":")
    return [os.path.join(home, ".local/share/applications")] + [os.path.join(d, "applications") for d in data]


def _desktop_candidates(s: Slicer, dirs: Optional[list[str]] = None) -> list[str]:
    """Programs started by .desktop menu entries (distribution packages, AppImage integrations)."""
    if sys.platform != "linux" and dirs is None:
        return []
    out = []
    for d in (dirs if dirs is not None else _desktop_dirs()):
        try:
            names = [n for n in os.listdir(d) if n.endswith(".desktop")]
        except OSError:
            continue
        for n in names:
            try:
                with open(os.path.join(d, n), encoding="utf-8", errors="replace") as f:
                    text = f.read()
            except OSError:
                continue
            title = re.search(r"^Name=(.+)$", text, re.M)
            if not (_linux_matches(s, n) or (title and _linux_matches(s, title.group(1)))):
                continue
            m = re.search(r"^Exec=(.+)$", text, re.M)
            if not m:
                continue
            first = m.group(1).strip()
            exe = first[1:first.index('"', 1)] if first.startswith('"') else first.split()[0]
            if os.path.basename(exe) in ("flatpak", "env", "snap"):
                continue                        # handled by the Flatpak/Snap scan
            exe = exe if os.path.isabs(exe) else (which(exe) or "")
            if exe and os.path.isfile(exe) and os.access(exe, os.X_OK):
                out.append(exe)
    return out


def _path_candidates(s: Slicer) -> list[str]:
    out = []
    names = [n for exe in s.exe_names for n in (exe, os.path.splitext(exe)[0])]
    names += list(s.linux_bins)
    for name in names:
        p = which(name)
        if p:
            out.append(p)
    return out


def is_slicer_program(path: str) -> bool:
    """On macOS the program selected in the file dialog can be an .app folder."""
    return os.path.isfile(path) or (sys.platform == "darwin" and path.endswith(".app") and os.path.isdir(path))


def _mac_candidates(s: "Slicer", dirs: Optional[list] = None) -> list[str]:
    """macOS: apps are folders like /Applications/OrcaSlicer.app; match on the name
    without spaces ("Bambu Studio" finds BambuStudio.app and "Bambu Studio.app")."""
    if sys.platform != "darwin" and dirs is None:
        return []
    dirs = dirs if dirs is not None else ["/Applications", os.path.expanduser("~/Applications")]
    key = s.name.lower().replace(" ", "")
    out = []
    for d in dirs:
        try:
            names = sorted(os.listdir(d))
        except OSError:
            continue
        out += [os.path.join(d, n) for n in names
                if n.lower().endswith(".app") and key in n.lower().replace(" ", "")]
    return out


def find_slicer(slicer_id: str, manual_path: str = "") -> Optional[str]:
    """Full path of a known slicer, or None if it is not installed."""
    if manual_path and is_slicer_program(manual_path):
        return manual_path
    s = BY_ID.get(slicer_id)
    if s is None:
        return None
    seen, cands = set(), []
    for p in (_registry_candidates(s) + _folder_candidates(s) + _linux_candidates(s) + _desktop_candidates(s)
              + _mac_candidates(s) + _path_candidates(s)):
        key = os.path.normcase(os.path.abspath(p))
        if key not in seen and not in_drop_folder(p) and is_slicer_program(p):
            seen.add(key)
            cands.append(p)
    if not cands:
        return None
    cands.sort(key=_version_key, reverse=True)
    return cands[0]


def detect_installed(manual_paths: Optional[dict] = None) -> dict[str, str]:
    """{slicer_id: exe path} for every known slicer that is installed."""
    manual_paths = manual_paths or {}
    found = {}
    with _one_reading():
        for s in SLICERS:
            p = find_slicer(s.id, manual_paths.get(s.id, ""))
            if p:
                found[s.id] = p
    return found


def program_file_filter() -> str:
    """File-dialog filter for choosing a slicer program on this OS."""
    if sys.platform == "win32":
        return "Programs (*.exe);;All files (*)"
    if sys.platform == "linux":
        return "Programs and AppImages (*);;AppImages (*.AppImage *.appimage)"
    return "Applications (*.app);;All files (*)"


# --------------------------------------------------------------------------
# Settings helpers
# --------------------------------------------------------------------------
def migrate_settings(settings) -> None:
    """Move the single 'slicer_path' of v0.1/v0.2 into the per-slicer paths."""
    old = settings.get("slicer_path", "")
    if old:
        paths = dict(settings.get("slicer_paths") or {})
        paths.setdefault("creality_print", old)
        settings.set("slicer_paths", paths)
        settings.set("slicer_path", "")
        if not settings.get("slicer_id"):
            settings.set("slicer_id", "creality_print")


def resolve(settings, slicer_id: Optional[str] = None,
            installed: Optional[dict] = None) -> tuple[str, str, Optional[str]]:
    """Which slicer to use: (id, display name, exe path or None).

    slicer_id None = the default from Settings. If no default was chosen yet,
    the first installed slicer (in SLICERS order) is used.
    """
    paths = settings.get("slicer_paths") or {}
    custom = settings.get("custom_slicer") or {}
    sid = slicer_id or settings.get("slicer_id", "")

    if sid == CUSTOM:
        p = custom.get("path", "")
        return CUSTOM, slicer_name(CUSTOM, custom.get("name", "")), (p if is_slicer_program(p) else None)
    if sid in BY_ID:
        return sid, BY_ID[sid].name, find_slicer(sid, paths.get(sid, ""))

    # Nothing chosen yet: first slicer that is installed.
    installed = installed if installed is not None else detect_installed(paths)
    for s in SLICERS:
        if s.id in installed:
            return s.id, s.name, installed[s.id]
    return "", "slicer", None


# --------------------------------------------------------------------------
# Launch
# --------------------------------------------------------------------------
def clean_environment(env: Optional[dict] = None) -> dict:
    """Environment for starting another program from the packaged PrintView3D.

    PyInstaller and AppImage point library and plugin search paths at our own
    bundled copies of Qt, Python and friends. A slicer started with those
    settings can load the wrong libraries and crash, so restore the user's
    original values and drop the variables that only make sense for us.
    """
    env = dict(os.environ if env is None else env)
    for var in ("LD_LIBRARY_PATH", "PATH"):
        orig = env.pop(var + "_ORIG", None)        # PyInstaller saves the original here
        if orig is not None:
            env[var] = orig
        elif var == "LD_LIBRARY_PATH" and getattr(sys, "frozen", False):
            env.pop(var, None)
    # Variables that point into our own bundle (PyInstaller temp dir / AppImage mount)
    ours = [p for p in (getattr(sys, "_MEIPASS", ""), env.get("APPDIR", "")) if p]
    for var in list(env):
        if var in ("LD_LIBRARY_PATH", "PATH"):
            continue
        if ours and any(p in env[var] for p in ours):
            env.pop(var)
    for var in ("APPIMAGE", "APPDIR", "ARGV0", "OWD", "QT_API"):
        env.pop(var, None)
    if env.pop("PRINTVIEW3D_SET_QPA", None):
        env.pop("QT_QPA_PLATFORM", None)
    return env


def launch_command(slicer_exe: str, file_path=None) -> list[str]:
    """file_path: one file, a list of files (all opened together, e.g. the models of a ZIP;
    slicers put them on one plate) or None."""
    args = [slicer_exe]
    if sys.platform == "darwin" and slicer_exe.endswith(".app"):
        args = ["open", "-a", slicer_exe]          # macOS app bundles
    files = [file_path] if isinstance(file_path, str) else list(file_path or [])
    args.extend(os.path.abspath(f) for f in files if f)
    return args


def open_in_slicer(slicer_exe: str, file_path=None) -> None:
    """Start the slicer (detached), optionally opening one file or several files in it."""
    args = launch_command(slicer_exe, file_path)
    kwargs = {"cwd": os.path.dirname(slicer_exe) or None, "close_fds": True, "env": clean_environment()}
    if sys.platform == "win32":
        DETACHED_PROCESS = 0x00000008
        CREATE_NEW_PROCESS_GROUP = 0x00000200
        kwargs["creationflags"] = DETACHED_PROCESS | CREATE_NEW_PROCESS_GROUP
    else:
        kwargs["start_new_session"] = True
    subprocess.Popen(args, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                     stderr=subprocess.DEVNULL, **kwargs)
