"""Settings from a damaged or changed file, addresses of releases, and whose file types are removed (L1)."""

import json
import os
import re
import sys

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from printview3d import file_assoc  # noqa: E402
from printview3d import updates as u  # noqa: E402
from printview3d.settings import DEFAULTS, Settings  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
PAGE = f"https://github.com/{u.REPO}/releases/tag/v9.9.0"
SETUP = f"https://github.com/{u.REPO}/releases/download/v9.9.0/{u.SETUP_ASSET}"


def load(tmp_path, text):
    p = tmp_path / "settings.json"
    p.write_text(text if isinstance(text, str) else json.dumps(text), encoding="utf-8")
    return Settings(str(p))


# ------------------------------------------------------------------ settings
def test_what_is_saved_is_read_back(tmp_path):
    values = {"language": "nl", "update_check": True, "check_angle": 50, "check_nozzle": 0.6, "grid_minor_in": 0.125,
              "plate_mode": "infinite", "plate_size": [220.5, 300], "measure_mode": "faces", "units": "in",
              "slicer_paths": {"cura": "/opt/cura"}, "custom_slicer": {"name": "x", "path": "/x"},
              "check_show": {"thin": False}, "check_colors": {"thin": "#aabbcc"}, "toolbar_hidden": ["fit"],
              "recent_files": ["/a.stl"], "shortcuts": {"open": "Ctrl+O"}, "from_a_newer_version": [1]}
    s = load(tmp_path, values)
    assert {k: s.get(k) for k in values} == values
    # Every default is a value that is allowed.
    s = load(tmp_path, DEFAULTS)
    assert {k: s.get(k) for k in DEFAULTS} == DEFAULTS


def test_oversized_integers_do_not_prevent_loading_other_settings(tmp_path):
    huge = 10 ** 400
    s = load(tmp_path, {"check_angle": huge, "plate_size": [220, -huge], "units": "in"})
    assert s.get("check_angle") == DEFAULTS["check_angle"]
    assert s.get("plate_size") == DEFAULTS["plate_size"]
    assert s.get("units") == "in"


@pytest.mark.parametrize("junk", ["text", 5, -1, 1e300, True, None, [], [None, {}], {}, {"a": []}, {"path": 5}])
def test_the_program_starts_with_any_junk(tmp_path, junk):
    from PySide6.QtCore import QEvent
    from PySide6.QtWidgets import QApplication
    from printview3d.ui import theme
    from printview3d.ui.main_window import MainWindow
    from printview3d.ui.settings_dialog import SettingsDialog
    app = QApplication.instance() or QApplication([])
    s = load(tmp_path, {k: junk for k in [*DEFAULTS, "shortcuts"]})
    s.data["update_check"] = False                          # no question on the first start
    before = theme.current()
    theme.resolve(s.get("theme"))
    w = MainWindow(s)
    w.load_sync(os.path.join(HERE, "data", "two_parts.3mf"))
    dlg = SettingsDialog(s, w)
    dlg.deleteLater()
    w.close()
    w.deleteLater()
    app.sendPostedEvents(None, QEvent.DeferredDelete)
    assert theme.current() == before


def test_numbers_stay_in_range(tmp_path):
    s = load(tmp_path, '{"grid_minor": 1e-9, "grid_major": 1e99, "check_nozzle": -3, "ghost_strength": 1000,'
                       ' "check_angle": NaN, "update_last_check": Infinity, "max_recent": 0, "plate_size": [1, "x"]}')
    assert s.get("grid_minor") == 0 and s.get("grid_major") == 10_000        # 0: automatic
    assert s.get("check_nozzle") == 0.1 and s.get("ghost_strength") == 100
    assert s.get("check_angle") == 45 and s.get("update_last_check") == 0
    assert s.get("max_recent") == 1 and s.get("plate_size") == [300, 300]


def test_only_the_wrong_items_are_left_out(tmp_path):
    s = load(tmp_path, {"recent_files": ["/a.stl", 5, "/b\0.stl", None], "slicer_paths": {"cura": 5, "orcaslicer": "/o"},
                        "check_colors": {"thin": "red", "loose": "#112233"}})
    assert s.get("recent_files") == ["/a.stl"]
    assert s.get("slicer_paths") == {"orcaslicer": "/o"}
    assert s.get("check_colors") == {"loose": "#112233"}


# ------------------------------------------------------------------ addresses of releases
@pytest.mark.parametrize("url", [
    "", None, "http://github.com/{r}/releases/tag/v1", "https://github.com.evil.com/{r}/releases/",
    "https://github.com@evil.com/{r}/releases/", "https://evil@github.com/{r}/releases/", "https://[/",
    "https://github.com/someone/PrintView3D/releases/", "https://github.com/{r}/releases/../../../evil/x",
    "https://github.com/{r}/releases/%2e%2e/%2e%2e/%2e%2e/evil/x", "https://github.com/{r}/releases\\..\\x",
    "https://github.com/{r}/releases-evil", "file:///etc/passwd", "javascript:alert(1)"])
def test_other_addresses_are_refused(url):
    url = url and url.replace("{r}", u.REPO)
    assert not u.trusted_page(url) and not u.trusted_download(url)


def test_own_addresses():
    assert u.trusted_page(PAGE) and u.trusted_page(u.RELEASES_PAGE) and u.trusted_page(PAGE.rsplit("/", 2)[0])
    assert u.trusted_download(SETUP) and not u.trusted_download(PAGE)


def test_a_remembered_release_is_checked(tmp_path):
    good = u.Release("9.9.0", "notes", PAGE, SETUP, "ab" * 32, 5, "2026-11-01")
    assert u.Release.from_dict(good.to_dict()) == good
    bad = u.Release.from_dict({"version": "9.9.0", "page_url": "file:///x", "setup_url": "https://evil/x.exe",
                               "notes": 5, "setup_size": "big", "setup_sha256": None})
    assert bad == u.Release("9.9.0")                         # the normal release page, nothing to install
    for version in ("..\\..\\x", "9.9/x", "9" * 5000, "", None, ["9"]):
        assert u.Release.from_dict({"version": version}) is None


# ------------------------------------------------------------------ whose file types
@pytest.fixture
def linux(tmp_path, monkeypatch):
    if not sys.platform.startswith("linux"):
        pytest.skip("Linux only")
    from printview3d import assoc_linux as al
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path / "data"))
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "config"))
    monkeypatch.setattr(al.shutil, "which", lambda name: None)
    return al


def test_uninstalling_leaves_another_copy_alone(linux, tmp_path, monkeypatch):
    from printview3d import app
    one, two = tmp_path / 'One $5 "x" 100%.AppImage', tmp_path / "Two.AppImage"
    one.write_text("")
    two.write_text("")
    monkeypatch.setenv("APPIMAGE", str(one))
    linux.register()
    assert linux.registered_program() == str(one) and not file_assoc.belongs_to_another_copy()

    monkeypatch.setenv("APPIMAGE", str(two))
    monkeypatch.setattr(sys, "argv", ["PrintView3D", "--unregister"])
    app.main()
    assert linux.is_registered()                            # still the other copy's
    one.unlink()
    app.main()
    assert not linux.is_registered()                        # that copy is gone


def test_other_programs_lines_stay_exactly_as_they_are(linux, tmp_path):
    path = tmp_path / "config" / "mimeapps.list"
    path.parent.mkdir()
    others = "# a note = printview3d.desktop\n[Default Applications]\nimage/png=eog.desktop\nmodel/stl=\n"
    path.write_text(others + "model/3mf=printview3d.desktop;cura.desktop\ntext/x.gcode=printview3d.desktop\n")
    linux.unregister()
    assert path.read_text() == others + "model/3mf=cura.desktop;\n"


def test_windows_uninstaller_checks_every_thumbnail_key():
    with open(os.path.join(HERE, "..", "packaging", "windows", "PrintView3D.iss"), encoding="utf-8") as f:
        iss = f.read()
    keys = [ln for ln in iss.splitlines() if ln.startswith("Root:") and "ShellEx" in ln]
    assert len(keys) == 10 and not any("uninsdeletekey" in ln for ln in keys)
    for start in ("Software\\Classes\\", "Software\\Classes\\SystemFileAssociations\\"):
        assert f"RemoveIfOurs('{start}' + Exts[I]);" in iss


# ------------------------------------------------------------------ winget workflow (L3)
def test_no_values_inside_the_workflow_scripts():
    import yaml
    folder = os.path.join(HERE, "..", ".github", "workflows")
    with open(os.path.join(folder, "winget.yml"), encoding="utf-8") as f:
        steps = yaml.safe_load(f)["jobs"]["winget"]["steps"]
    assert not any("${{" in step.get("run", "") for step in steps)      # only through env
    with open(os.path.join(folder, "build.yml"), encoding="utf-8") as f:
        assert list(yaml.safe_load(f)["jobs"]["winget"]["secrets"]) == ["WINGET_TOKEN"]


@pytest.mark.parametrize("version", ["1.2", "1.2.3; whoami", "../1.2.3", "v1.2.3", "1.2.3\n"])
def test_winget_refuses_odd_versions(tmp_path, version):
    sys.path.insert(0, os.path.join(HERE, "..", "tools"))
    import winget
    with pytest.raises(SystemExit, match="must look like"):
        winget.main([version, str(tmp_path), "--url", "x", "--sha256", "x", "--date", "x"])
    assert not re.search("manifests", " ".join(os.listdir(tmp_path)))
