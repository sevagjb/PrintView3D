"""Files from the internet and folders a web page can reach: material files of an OBJ, what FreeCAD
may open by itself, and which programs are found automatically."""

import os
import stat
import sys

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from printview3d import freecad as fc  # noqa: E402
from printview3d import slicer as sl  # noqa: E402
from printview3d import trust  # noqa: E402
from printview3d.loaders import formats, load_file  # noqa: E402
from printview3d.settings import Settings  # noqa: E402
from test_freecad import FAKE, make_fcstd, make_step  # noqa: E402

LINUX = sys.platform.startswith("linux")


@pytest.fixture
def home(tmp_path, monkeypatch):
    """A home folder of its own; the temporary folder is elsewhere, so files in it are ordinary."""
    h = tmp_path / "home"
    (h / "Downloads").mkdir(parents=True)
    (h / "Documents").mkdir()
    for v in ("HOME", "USERPROFILE"):
        monkeypatch.setenv(v, str(h))
    monkeypatch.delenv("XDG_CONFIG_HOME", raising=False)
    monkeypatch.setattr(trust.tempfile, "gettempdir", lambda: str(tmp_path / "temp"))
    return h


def program(path):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("#!/bin/sh\n")
    path.chmod(path.stat().st_mode | stat.S_IEXEC)
    return str(path)


# ------------------------------------------------------------------ OBJ: mtllib
OBJ = "mtllib {lib}\nv 0 0 0\nv 1 0 0\nv 0 1 0\nusemtl red\nf 1 2 3\n"
MTL = "newmtl red\nKd 1 0 0\n"


def _obj(folder, lib):
    folder.mkdir(exist_ok=True)
    p = folder / "m.obj"
    p.write_text(OBJ.format(lib=lib), encoding="utf-8")
    return str(p)


@pytest.mark.parametrize("lib", ["m.mtl", "my colours.mtl", "sub/m.mtl", "sub\\m.mtl", "./m.mtl"])
def test_obj_materials_in_its_own_folder_are_used(tmp_path, lib):
    path = _obj(tmp_path / "model", lib)
    target = tmp_path / "model" / lib.replace("\\", "/")
    target.parent.mkdir(exist_ok=True)
    target.write_text(MTL)
    assert load_file(path).parts[0].color == "#ff0000"


@pytest.mark.parametrize("lib", [
    "{outside}", "../secret.mtl", "..\\secret.mtl", "sub/../../secret.mtl", "C:/secret.mtl", "C:secret.mtl",
    r"\\server\share\x.mtl", "//server/share/x.mtl", "file:///secret.mtl", "a\0b.mtl",
])
def test_obj_never_reads_materials_outside_its_folder(tmp_path, monkeypatch, lib):
    secret = tmp_path / "secret.mtl"
    secret.write_text(MTL)                                  # would colour the model if it were read
    path = _obj(tmp_path / "model", lib.format(outside=secret))
    opened = []
    monkeypatch.setattr(formats, "_parse_mtl", lambda text: opened.append(text) or {})
    m = load_file(path)
    assert m.n_triangles == 1 and not opened                # the model itself still opens


def test_obj_material_link_to_outside_is_not_followed(tmp_path):
    (tmp_path / "secret.mtl").write_text(MTL)
    path = _obj(tmp_path / "model", "m.mtl")
    try:
        os.symlink(tmp_path / "secret.mtl", tmp_path / "model" / "m.mtl")
    except OSError:
        pytest.skip("this account may not make links")
    assert load_file(path).parts[0].color != "#ff0000"


def test_obj_material_files_have_a_size_limit(tmp_path, monkeypatch):
    path = _obj(tmp_path / "model", "m.mtl")
    mtl = tmp_path / "model" / "m.mtl"
    mtl.write_text(MTL)
    monkeypatch.setattr(formats, "MAX_MTL_BYTES", mtl.stat().st_size)
    assert load_file(path).parts[0].color == "#ff0000"      # exactly at the limit
    monkeypatch.setattr(formats, "MAX_MTL_BYTES", mtl.stat().st_size - 1)
    assert load_file(path).parts[0].color != "#ff0000"


# ------------------------------------------------------------------ where a file came from
def test_files_from_the_internet(home, tmp_path):
    cache = tmp_path / "cache" / "zip"
    for p in (home / "Downloads" / "a.step", home / "Downloads" / "sub" / "a.step",
              tmp_path / "temp" / "a.step", cache / "x" / "a.step"):
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text("x")
        assert trust.from_internet(str(p), str(cache)), p
    assert trust.from_internet("//server/share/a.step")
    own = home / "Documents" / "a.step"
    own.write_text("x")
    assert not trust.from_internet(str(own), str(cache))


@pytest.mark.skipif(not LINUX, reason="Linux only")
def test_downloads_folder_with_another_name(home):
    (home / ".config").mkdir()
    (home / ".config" / "user-dirs.dirs").write_text(
        'XDG_DESKTOP_DIR="$HOME/"\nXDG_DOWNLOAD_DIR="$HOME/Téléchargements"\n', encoding="utf-8")
    assert trust.in_drop_folder(str(home / "Téléchargements" / "x"))
    assert not trust.in_drop_folder(str(home / "Documents" / "x"))      # desktop = home: ignored


@pytest.mark.skipif(sys.platform != "win32", reason="Windows only")
@pytest.mark.parametrize("zone,marked", [(3, True), (4, True), (1, False)])
def test_windows_mark_of_the_web(home, zone, marked):
    p = home / "Documents" / "a.step"
    p.write_text("x")
    with open(str(p) + ":Zone.Identifier", "w") as f:
        f.write(f"[ZoneTransfer]\nZoneId={zone}\n")
    assert trust.from_internet(str(p)) is marked


@pytest.mark.skipif(sys.platform != "darwin", reason="macOS only")
def test_mac_quarantine_mark(home):
    import subprocess
    p = home / "Documents" / "a.step"
    p.write_text("x")
    assert not trust.from_internet(str(p))
    subprocess.run(["xattr", "-w", "com.apple.quarantine", "0081;0;Safari;", str(p)], check=True)
    assert trust.from_internet(str(p))


# ------------------------------------------------------------------ FreeCAD
@pytest.fixture
def fake(home, tmp_path, monkeypatch):
    monkeypatch.setattr(fc, "cache_dir", lambda: str(tmp_path / "cache" / "freecad"))
    install = fc.FreeCADInstall([sys.executable, FAKE], [], "fake")
    monkeypatch.setattr(fc, "find_freecad", lambda *_a: install)
    return install


@pytest.mark.parametrize("make,name", [(make_fcstd, "a.FCStd"), (make_step, "a.step")])
def test_downloaded_cad_file_waits_for_a_yes(home, fake, monkeypatch, make, name):
    path = make(str(home / "Downloads" / name))
    run = fc.subprocess.run
    monkeypatch.setattr(fc.subprocess, "run", lambda *a, **k: pytest.fail("FreeCAD was started"))
    m = load_file(path)
    assert m.freecad["status"] == "ask" and not m.parts
    monkeypatch.setattr(fc.subprocess, "run", run)
    assert len(load_file(path, trusted=True).parts) == 2
    assert len(load_file(path).parts) == 2                  # converted before: no question again


def test_own_cad_file_is_shown_at_once(home, fake):
    assert load_file(make_fcstd(str(home / "Documents" / "a.FCStd"))).freecad["status"] == "ok"


@pytest.mark.parametrize("version,ok", [
    ("1.1.2", True), ("1.2.0", True), ("2.0.0", True),
    ("1.1.1", False), ("1.0.2", False), ("0.21.2", False), ("0.19.24291 (Git)", False), ("?", False),
])
def test_old_freecad_does_not_open_documents(home, fake, monkeypatch, version, ok):
    path = make_fcstd(str(home / "Documents" / "a.FCStd"))
    keep = fc._conversion_environment
    monkeypatch.setattr(fc, "_conversion_environment", lambda: dict(keep(), FREECAD_FAKE_VERSION=version))
    m = load_file(path)
    assert m.freecad["status"] == ("ok" if ok else "too_old") and bool(m.parts) is ok
    if not ok:
        monkeypatch.setattr(fc, "_conversion_environment", keep)
        assert load_file(path).freecad["status"] == "ok"    # FreeCAD updated: works, not remembered


def test_old_freecad_still_converts_step_files(home, fake, monkeypatch):
    keep = fc._conversion_environment
    monkeypatch.setattr(fc, "_conversion_environment", lambda: dict(keep(), FREECAD_FAKE_VERSION="1.0.2"))
    assert load_file(make_step(str(home / "Documents" / "a.step"))).freecad["status"] == "ok"


def test_freecad_gets_no_secrets(monkeypatch):
    monkeypatch.setenv("GITHUB_TOKEN", "secret")
    monkeypatch.setenv("PYTHONPATH", "/somewhere")
    env = fc._conversion_environment()
    assert "GITHUB_TOKEN" not in env and "PYTHONPATH" not in env
    assert env["PATH"] == sl.clean_environment()["PATH"]


def test_show_in_3d_button(home, fake, tmp_path):
    from PySide6.QtCore import QEventLoop, QTimer
    from PySide6.QtWidgets import QApplication
    from printview3d.ui import main_window as mw
    app = QApplication.instance() or QApplication([])
    w = mw.MainWindow(Settings(str(tmp_path / "settings.json")))
    try:
        w.load_sync(make_fcstd(str(home / "Downloads" / "a.FCStd")))
        assert w.view_stack.currentIndex() == 1 and not w.preview_convert.isHidden()
        assert w.preview_download.isHidden() and not w.model.parts
        w.preview_convert.click()
        loop, tries = QEventLoop(), []
        timer = QTimer()
        timer.timeout.connect(lambda: (tries.append(1), (w.model.parts or len(tries) > 400) and loop.quit()))
        timer.start(50)
        loop.exec()
        timer.stop()
        assert len(w.model.parts) == 2 and w.view_stack.currentIndex() == 0
    finally:
        w.close()
        app.processEvents()


# ------------------------------------------------------------------ programs found automatically
def _exe(name):
    return name + (".exe" if sys.platform == "win32" else "")


def test_which_skips_the_current_and_download_folders(home, tmp_path, monkeypatch):
    here = tmp_path / "here"
    program(here / _exe("orca-slicer"))
    program(home / "Downloads" / _exe("orca-slicer"))
    monkeypatch.chdir(here)
    monkeypatch.setenv("PATH", os.pathsep.join(["", ".", str(home / "Downloads")]))
    assert trust.which("orca-slicer") is None
    good = program(tmp_path / "bin" / _exe("orca-slicer"))
    monkeypatch.setenv("PATH", os.pathsep.join(["", str(home / "Downloads"), str(tmp_path / "bin")]))
    assert os.path.samefile(trust.which("orca-slicer"), good)


def test_slicer_in_downloads_must_be_chosen(home, monkeypatch):
    bad = program(home / "Downloads" / "OrcaSlicer_9.9.exe")
    for f in ("_folder_candidates", "_linux_candidates", "_desktop_candidates", "_mac_candidates"):
        monkeypatch.setattr(sl, f, lambda s: [])
    monkeypatch.setattr(sl, "_registry_candidates", lambda s: [bad])
    monkeypatch.setenv("PATH", "")
    assert sl.find_slicer("orcaslicer") is None
    assert sl.find_slicer("orcaslicer", bad) == bad         # picked by the user in Settings


@pytest.mark.skipif(not LINUX, reason="Linux only")
def test_appimages_are_found_in_applications_only(home, monkeypatch):
    monkeypatch.setenv("PATH", "")
    monkeypatch.setenv("XDG_DATA_DIRS", str(home / "none"))
    for d in ("Downloads", "Desktop"):
        program(home / d / "OrcaSlicer_9.9.AppImage")
        program(home / d / "FreeCAD_9.9.AppImage")
    program(home / "FreeCAD_9.9.AppImage")
    assert not [p for p in sl._linux_candidates(sl.BY_ID["orcaslicer"]) if str(home) in p]
    found = fc.find_freecad()
    assert found is None or str(home) not in found.where
    orca = program(home / "Applications" / "OrcaSlicer_2.0.AppImage")
    cad = program(home / "Applications" / "FreeCAD_1.1.2.AppImage")
    assert orca in sl._linux_candidates(sl.BY_ID["orcaslicer"])
    if found is None:
        assert fc.find_freecad().where == cad
