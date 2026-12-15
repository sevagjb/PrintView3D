"""A faster start: slicers are looked for once, and the start can be timed (--startup-timing)."""

import os
import sys

import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "src"))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from printview3d import slicer as sl  # noqa: E402
from printview3d import startup_timing  # noqa: E402
from printview3d.settings import Settings  # noqa: E402

UNINSTALL = r"SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall"


class FakeWinreg:
    """Just enough of winreg for the Installed apps list: `apps` are (DisplayName, DisplayIcon)
    under HKEY_LOCAL_MACHINE, padded with other programs. Counts how often the list is read."""
    HKEY_LOCAL_MACHINE, HKEY_CURRENT_USER = "HKLM", "HKCU"

    class Key:
        def __init__(self, path, values=None, subkeys=None):
            self.path, self.values, self.subkeys = path, values or {}, subkeys or []

        def __enter__(self):
            return self

        def __exit__(self, *_):
            return False

    def __init__(self, apps, others=300):
        entries = [(f"Some other program {i}", rf"C:\Other\{i}\other.exe") for i in range(others)] + list(apps)
        self.subkeys = [self.Key(f"app{i}", {"DisplayName": n, "DisplayIcon": icon})
                        for i, (n, icon) in enumerate(entries)]
        self.list_reads = 0

    def OpenKey(self, parent, path):
        if isinstance(parent, self.Key):
            return next(k for k in parent.subkeys if k.path == path)
        if parent == self.HKEY_LOCAL_MACHINE and path == UNINSTALL:
            self.list_reads += 1
            return self.Key(path, subkeys=self.subkeys)
        raise OSError("no such key")

    def EnumKey(self, key, i):
        if i >= len(key.subkeys):
            raise OSError("no more")
        return key.subkeys[i].path

    def QueryValueEx(self, key, name):
        if name not in key.values:
            raise OSError("no value")
        return key.values[name], 1


@pytest.fixture
def windows(monkeypatch, tmp_path):
    """Slicer detection as on Windows, with a fake registry and nothing else installed."""
    prusa = tmp_path / "PrusaSlicer" / "prusa-slicer.exe"
    prusa.parent.mkdir()
    prusa.write_text("")
    reg = FakeWinreg([("PrusaSlicer 2.9.0", str(prusa))])
    monkeypatch.setitem(sys.modules, "winreg", reg)
    monkeypatch.setattr(sl.sys, "platform", "win32")
    for name in ("_folder_candidates", "_linux_candidates", "_desktop_candidates", "_mac_candidates",
                 "_path_candidates"):
        monkeypatch.setattr(sl, name, lambda s, *a: [])
    return reg, str(prusa)


def test_installed_apps_list_is_read_once_for_all_slicers(windows):
    reg, prusa = windows
    found = sl.detect_installed()
    assert found == {"prusaslicer": prusa}
    assert reg.list_reads == 1                     # was: once for every known slicer


def test_a_search_for_one_slicer_reads_it_once_too(windows):
    reg, prusa = windows
    assert sl.find_slicer("prusaslicer") == prusa
    assert reg.list_reads == 1


def test_every_search_reads_it_again(windows):
    """Not kept between searches: a slicer installed while PrusaSlicer is open is found."""
    reg, _ = windows
    sl.detect_installed()
    sl.detect_installed()
    assert reg.list_reads == 2


def test_resolve_without_a_default_reads_it_once(windows, tmp_path):
    reg, prusa = windows
    s = Settings(str(tmp_path / "settings.json"))
    assert sl.resolve(s) == ("prusaslicer", "PrusaSlicer", prusa)
    assert reg.list_reads == 1


# ------------------------------------------------------------ the window
@pytest.fixture
def app():
    from PySide6.QtWidgets import QApplication
    return QApplication.instance() or QApplication([])


def test_the_window_looks_for_the_slicer_once(app, tmp_path, monkeypatch):
    from printview3d.ui import main_window as mw
    calls = []
    monkeypatch.setattr(sl, "resolve", lambda *a, **k: calls.append(1) or ("prusaslicer", "PrusaSlicer", None))
    monkeypatch.setattr(sl, "detect_installed", lambda *a, **k: {})
    w = mw.MainWindow(Settings(str(tmp_path / "settings.json")))
    try:
        assert len(calls) == 1                     # was: three times while the window was built
        w.load_sync(os.path.join(HERE, "data", "cube_binary.stl"))
        w.apply_theme("dark")
        w.go_home()
        assert len(calls) == 1                     # files and themes don't look again
        assert "PrusaSlicer" in w.slicer_btn.text()
        w._settings_applied()                      # Settings saved: looked for again
        assert len(calls) == 2
        w._fill_slicer_menu()                      # the slicer menu opens: looked for again
        assert len(calls) == 3
    finally:
        w.close()


def test_the_button_follows_a_new_default_from_the_slicer_menu(app, tmp_path, monkeypatch):
    from printview3d.ui import main_window as mw
    choice = [("prusaslicer", "PrusaSlicer", None)]
    monkeypatch.setattr(sl, "resolve", lambda *a, **k: choice[0])
    monkeypatch.setattr(sl, "detect_installed", lambda *a, **k: {})
    w = mw.MainWindow(Settings(str(tmp_path / "settings.json")))
    try:
        assert "PrusaSlicer" in w.slicer_btn.text()
        choice[0] = ("orcaslicer", "OrcaSlicer", None)     # installed since the start
        w._fill_slicer_menu()
        assert "OrcaSlicer" in w.slicer_btn.text()
    finally:
        w.close()


# ------------------------------------------------------------ --startup-timing
def test_timing_report_lists_every_step(monkeypatch, tmp_path):
    monkeypatch.setattr(startup_timing, "enabled", True)
    monkeypatch.setattr(startup_timing, "_marks", [])
    for name in ("Qt loaded", "window built", "window drawn"):
        startup_timing.mark(name)
    path = startup_timing.write(str(tmp_path))
    text = open(path, encoding="utf-8").read()
    assert path.endswith("startup-timing.txt")
    for name in ("Qt loaded", "window built", "window drawn"):
        assert name in text


def test_timing_is_off_by_default(monkeypatch, tmp_path):
    monkeypatch.setattr(startup_timing, "enabled", False)
    monkeypatch.setattr(startup_timing, "_marks", [])
    startup_timing.mark("Qt loaded")
    assert startup_timing._marks == []
    assert startup_timing.write(str(tmp_path)) is None
    assert not os.path.exists(tmp_path / "startup-timing.txt")


def test_process_age_is_a_small_positive_number():
    age = startup_timing.process_age()
    if age is None:
        pytest.skip("not measurable on this system")
    assert 0 <= age < 24 * 3600
