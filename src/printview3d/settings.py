"""Small JSON settings store.

Windows:  %APPDATA%\\PrintView3D\\settings.json
Linux:    ~/.config/printview3d/settings.json  (or $XDG_CONFIG_HOME)
macOS:    ~/Library/Application Support/PrintView3D/settings.json
"""

from __future__ import annotations

import json
import math
import os
import re
import sys

from .safefile import replacing

DEFAULTS = {
    "language": "en",
    "backdrop": "",             # Windows 11 transparency: "off", "mica" or "acrylic" ("" = from "mica")
    "mica": False,              # 0.15: the old on/off switch for Mica (read by win_mica.choice())
    "theme": "auto",            # "auto" = follow the system; or a key of ui.theme.THEMES           # "auto" = system language; otherwise a code from i18n.LANGUAGES
    "slicer_id": "",            # default slicer; empty = first installed one
    "slicer_paths": {},         # {slicer_id: exe} picked manually in Settings
    "custom_slicer": {},
    "freecad_path": "",         # FreeCAD program picked in Settings; empty = find automatically        # {"name": ..., "path": ...} for any other program
    "cad_ask": True,            # Settings -> FreeCAD: ask before FreeCAD opens a file from the internet
    "slicer_path": "",          # v0.1/v0.2 setting, migrated into slicer_paths
    "update_check": None,       # None = not asked yet; True/False = automatic daily check on/off
    "update_last_check": 0,     # time of the last check (seconds since 1970)
    "update_last_ok": 0,        # time of the last check that reached GitHub
    "update_latest": {},        # newest release seen on GitHub (version, notes, download)
    "update_skip": "",          # version the user chose to skip
    "new_window": False,         # Settings -> Files: True = every file in its own window
    "export_mode": "dialog",    # Settings -> Files: what a click on Export STL does (EXPORT_MODES)
    "screenshot_auto": False,   # Settings -> Files: Screenshot saves straight to screenshot_folder (no question)
    "screenshot_folder": "",    # ... that folder ("" = the Pictures folder)
    "star_prompt_shown": False, # the one-time "star us on GitHub" message (new installs only)
    "start_count": 0,           # how often the main window started (first start: no questions)
    "last_run_version": "",     # version of the last start; "" = new install ("What's new" after updates)
    "recent_files": [],
    "show_travel": False,
    "show_bed": True,
    "show_plate_axes": False,   # Settings -> Viewer: X/Y/Z arrows on the plate, beside the model
    "settings_page": "",        # the Settings page open when it was last closed (opens there next time)
    "plate_mode": "printer",    # Plate menu: "printer" (from the file), "fit", "custom" or "infinite"
    "plate_size": [300, 300],   # Plate menu -> Custom size: width and depth in mm
    "thumbnail_open": True,     # side panel: the file's preview picture shown (False: folded away)
    "show_view_cube": True,     # Settings -> Viewer: the view cube in the 3D view's corner
    "toolbar_hidden": [],       # Settings -> Toolbar: buttons switched off (ui/toolbar_prefs.HIDEABLE)
    "toolbar_labels": "full",   # Settings -> Toolbar: view buttons as "Plate (P)", "Plate", "P" or icon only
    "toolbar_joined": False,    # Settings -> Toolbar: Plate ... Fit as one connected group
    "check_angle": 45,          # Check: overhangs lean further than this from vertical (degrees)
    "check_nozzle": 0.4,        # Check: thin walls are thinner than this (mm)
    "check_show": {},           # Check: which highlights are on (kind -> bool; missing: the default)
    "check_keep_colors": False, # Settings -> Viewer: remember the Check colours (else: defaults at every start)
    "recent_preview": True,     # Settings -> Viewer -> Start page: the preview card of a recent file on hover
    "check_colors": {},         # Check: the colours picked, kept only with check_keep_colors
    "check_loose_max": 5.0,     # Check: loose parts are at most this big (mm, their longest side)
    "units": "mm",              # Settings -> Language and units: "mm" or "in" (inches)
    "nozzle_in_inches": False,  # ... the Check nozzle width in inches too (else always mm)
    "grid_labels_step": 0,      # Settings -> Viewer: spacing of those numbers in mm (0 = automatic)
    "grid_labels_step_in": 0,   # ... the same in inches, while inches are in use
    "grid_minor": 0,            # Settings -> Viewer: grid lines every ... mm (0 = automatic)
    "grid_major": 0,            # ... and a major line every ... mm
    "grid_minor_in": 0,         # ... the same two in inches, while inches are in use
    "grid_major_in": 0,
    "cut_planes_whole": False,  # Settings -> Viewer: with both cuts on, the two cutting planes don't cut each other
    "clip_handles": False,      # Settings -> Viewer: move the cuts by dragging their knobs in the 3D view
    "show_grid_labels": False,  # Settings -> Viewer: millimetre numbers along the plate's major grid lines
    "clip_ghost": True,         # View -> Clip: show the cut-away part as a see-through ghost (#66)
    "clip_plane": True,         # View -> Clip: show the cutting plane as a faint sheet (#66)
    "ghost_strength": 50,       # Settings -> Viewer: the cut-away part, 0 faintest .. 100 strongest
    "plane_strength": 50,       # Settings -> Viewer: the cutting plane, 0 faintest .. 100 strongest
    "measure_mode": "distance", # Measure button: "distance", "angle" or "circle"
    "measure_line_width": 4,    # Settings -> Viewer: thickness of the measuring lines in pixels (1 .. 10)
    "measure_dotted": False,    # Measure: draw the lines dotted
    "measure_deltas": False,    # Measure: a distance's value also lists ΔX, ΔY, ΔZ
    "details_open": True,       # side panel: the Details box unfolded (False: folded away)
    "max_recent": 10,
}

# Export STL: show the list of objects, save all in one STL, or one STL per object.
EXPORT_MODES = ("dialog", "combined", "per_object")


# What the settings file may hold, checked when it is read: a damaged file, or one another program
# changed, must not stop PrintView3D from starting or keep it busy (grid lines every 0.000001 mm).
# A value of the wrong kind becomes the default, a number out of range the nearest one allowed.
_RANGES = {
    "check_angle": (1, 89), "check_nozzle": (0.1, 2.0), "check_loose_max": (0.5, 100.0),
    "ghost_strength": (0, 100), "plane_strength": (0, 100), "measure_line_width": (1, 10),
    "max_recent": (1, 100),
}
_NUMBERS = (0, 1e12)                 # the others: times and counts
_SPACINGS = ("grid_labels_step", "grid_labels_step_in", "grid_minor", "grid_major", "grid_minor_in", "grid_major_in")
_MIN_SPACING, _MAX_SPACING = 0.05, 10_000     # (mm or inches; 0 = automatic)
_CHOICES = {
    "units": ("mm", "in"),
    "export_mode": EXPORT_MODES,
    "plate_mode": ("printer", "fit", "custom", "infinite"),
    "measure_mode": ("distance", "angle", "circle", "faces"),
}
_ITEMS = {                           # what is inside the lists and dictionaries
    "slicer_paths": lambda v: isinstance(v, str),
    "custom_slicer": lambda v: isinstance(v, str),
    "recent_files": lambda v: isinstance(v, str) and "\0" not in v,
    "toolbar_hidden": lambda v: isinstance(v, str),
    "check_show": lambda v: isinstance(v, bool),
    "check_colors": lambda v: isinstance(v, str) and re.fullmatch(r"#[0-9a-fA-F]{6}", v) is not None,
}


def _number(value) -> bool:
    if not isinstance(value, (int, float)) or isinstance(value, bool):
        return False
    try:
        return math.isfinite(value)
    except OverflowError:  # JSON integers can be too large to convert to float.
        return False


def checked(key: str, value):
    """A value from the settings file, or what to use instead of it."""
    default = DEFAULTS[key]
    if key == "update_check":                        # None = not asked yet
        return value if value is None or isinstance(value, bool) else None
    if key == "plate_size":
        return value if isinstance(value, list) and len(value) == 2 and all(map(_number, value)) else default
    if isinstance(default, (int, float)) and not isinstance(default, bool):
        if not _number(value):
            return default
        if key in _SPACINGS:
            return min(value, _MAX_SPACING) if value >= _MIN_SPACING else 0
        low, high = _RANGES.get(key, _NUMBERS)
        return min(high, max(low, value))
    if not isinstance(value, type(default)):
        return default
    if key in _CHOICES and value not in _CHOICES[key]:
        return default
    fits = _ITEMS.get(key)
    if fits and isinstance(value, list):
        return [v for v in value if fits(v)]
    if fits and isinstance(value, dict):
        return {k: v for k, v in value.items() if fits(v)}
    return value


def settings_dir() -> str:
    if sys.platform == "win32":
        base = os.environ.get("APPDATA") or os.path.expanduser("~")
        return os.path.join(base, "PrintView3D")
    if sys.platform == "darwin":
        return os.path.join(os.path.expanduser("~"), "Library", "Application Support", "PrintView3D")
    base = os.environ.get("XDG_CONFIG_HOME") or os.path.join(os.path.expanduser("~"), ".config")
    return os.path.join(base, "printview3d")


class Settings:
    def __init__(self, path: str | None = None):
        self.path = path or os.path.join(settings_dir(), "settings.json")
        self.data = dict(DEFAULTS)
        self._unsaved: set[str] = set()      # changed here, not in the file yet
        self.load()

    def load(self):
        self.data.update(self._stored())

    def _stored(self) -> dict:
        """What is in the settings file, checked ({} when there is none that can be read)."""
        try:
            with open(self.path, "r", encoding="utf-8") as f:
                stored = json.load(f)
            if isinstance(stored, dict):
                # People who used PrintView3D before themes existed keep the
                # dark look they know; new installs follow the system.
                stored.setdefault("theme", "dark")
                # The GitHub star message is for new installs; people updating
                # from an older version never see it.
                stored.setdefault("star_prompt_shown", True)
                # Settings from before 0.21.2 belong to people who have started PrintView3D
                # before: nothing about their start changes.
                stored.setdefault("start_count", 2)
                # Versions before 0.18 didn't record themselves. Treat them as 0.17, so people
                # updating see what's new in 0.18 rather than the whole history.
                stored.setdefault("last_run_version", "0.17.0")
                # Names this version doesn't know stay: a newer version may have written them.
                return {k: checked(k, v) if k in DEFAULTS else v for k, v in stored.items()}
        except (OSError, ValueError):
            pass
        return {}

    def save(self):
        """Write what was changed here. The rest stays as it is in the file: another window may have
        changed it since this one read it."""
        data = {**self.data, **self._stored(), **{k: self.data[k] for k in self._unsaved}}
        try:
            os.makedirs(os.path.dirname(self.path), exist_ok=True)
            with replacing(self.path, private=True) as f:
                f.write(json.dumps(data, indent=2).encode("utf-8"))
            self._unsaved.clear()
        except OSError:
            pass

    def get(self, key, default=None):
        return self.data.get(key, DEFAULTS.get(key, default))

    def set(self, key, value):
        self.data[key] = value
        self._unsaved.add(key)
        self.save()

    def add_recent(self, path: str):
        path = os.path.abspath(path)
        if "recent_files" not in self._unsaved:              # with the files other windows opened
            self.data["recent_files"] = self._stored().get("recent_files", self.get("recent_files", []))
        recent = [p for p in self.get("recent_files", []) if os.path.normcase(p) != os.path.normcase(path)]
        recent.insert(0, path)
        self.set("recent_files", recent[: int(self.get("max_recent", 10))])

    def clear_recent(self):
        self.set("recent_files", [])
