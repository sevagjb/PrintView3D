"""How long each part of the start takes: PrintView3D.exe --startup-timing

The packaged program starts in several steps before anything is shown: Windows loads the program
and Python, Python loads Qt and the 3D engine (VTK, pyvista), then the window is built and drawn.
Which step is slow differs per computer (antivirus scanning the program's files, a slow disk, the
graphics driver), so this measures them on the computer where the start is slow, instead of
guessing.

With --startup-timing (or PRINTVIEW3D_STARTUP_TIMING=1) the times are written to
startup-timing.txt next to settings.json (Windows: %APPDATA%\\PrintView3D) and printed. Without it,
mark() costs next to nothing and nothing is written.
"""

from __future__ import annotations

import os
import sys
import time

_T0 = time.perf_counter()
_marks: list[tuple[str, float]] = []
enabled = "--startup-timing" in sys.argv or os.environ.get("PRINTVIEW3D_STARTUP_TIMING") == "1"


def process_age() -> float | None:
    """Seconds since this process was started, measured by the system, so it includes what happens
    before Python runs any of PrintView3D's code (loading the program and Python itself). None
    where it can't be told."""
    try:
        if sys.platform == "win32":
            import ctypes
            from ctypes import wintypes
            k32 = ctypes.windll.kernel32  # type: ignore[attr-defined]
            created, ended, kernel, user = (wintypes.FILETIME() for _ in range(4))
            if not k32.GetProcessTimes(k32.GetCurrentProcess(), ctypes.byref(created), ctypes.byref(ended),
                                       ctypes.byref(kernel), ctypes.byref(user)):
                return None
            now = wintypes.FILETIME()
            k32.GetSystemTimeAsFileTime(ctypes.byref(now))

            def ticks(ft) -> int:                    # 100 ns steps
                return (ft.dwHighDateTime << 32) | ft.dwLowDateTime

            return (ticks(now) - ticks(created)) / 1e7
        if sys.platform.startswith("linux"):
            with open("/proc/self/stat", encoding="ascii") as f:
                fields = f.read().rsplit(")", 1)[1].split()
            start_ticks = int(fields[19])            # field 22 of the line: start time after boot
            with open("/proc/uptime", encoding="ascii") as f:
                uptime = float(f.read().split()[0])
            return uptime - start_ticks / os.sysconf("SC_CLK_TCK")
    except Exception:   # noqa: BLE001 - only for the report
        return None
    return None


# How long the process had already been running when this module was imported (the first thing
# app.py does): the time Windows / the system took to load the program and Python.
_age_at_import = process_age() if enabled else None


def mark(name: str) -> None:
    """The step `name` has just finished."""
    if enabled:
        _marks.append((name, time.perf_counter()))


def report() -> str:
    """The times of all steps as text: each step's own time and the total so far."""
    before = _age_at_import or 0.0
    lines = ["PrintView3D start, in seconds (step, its own time, total since the program was started)"]
    if _age_at_import is not None:
        lines.append(f"{'program and Python loaded':34s} {before:7.3f}   {before:7.3f}")
    prev = _T0
    for name, t in _marks:
        lines.append(f"{name:34s} {t - prev:7.3f}   {before + t - _T0:7.3f}")
        prev = t
    return "\n".join(lines) + "\n"


def write(folder: str) -> str | None:
    """Write the report to folder/startup-timing.txt and print it. The file's path, or None."""
    if not enabled:
        return None
    text = report()
    try:
        print(text)
    except Exception:   # noqa: BLE001 - no console (the packaged program)
        pass
    try:
        os.makedirs(folder, exist_ok=True)
        path = os.path.join(folder, "startup-timing.txt")
        with open(path, "w", encoding="utf-8") as f:
            f.write(text)
        return path
    except OSError:
        return None
