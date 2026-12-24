"""3MF projects with several plates (Bambu Studio, OrcaSlicer, Creality Print)."""

import os
import zipfile

import numpy as np
import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from printview3d.loaders import load_3mf, parts_on_plate, read_3mf_for_export  # noqa: E402
from printview3d.settings import Settings  # noqa: E402

CORE = "http://schemas.microsoft.com/3dmanufacturing/core/2015/02"
PNG = b"\x89PNG\r\n\x1a\n"
BED = 200.0
STEP = 1.2 * BED                         # from one plate to the next
CUBE_V = [(x, y, z) for z in (0, 10) for x, y in ((-5, -5), (5, -5), (5, 5), (-5, 5))]
CUBE_F = [(0, 2, 1), (0, 3, 2), (4, 5, 6), (4, 6, 7), (0, 1, 5), (0, 5, 4),
          (1, 2, 6), (1, 6, 5), (2, 3, 7), (2, 7, 6), (3, 0, 4), (3, 4, 7)]


def project(path, plates, items, bed=True, gcode=()):
    """plates: [(number, name, [(object id, copy), ...])]; items: [(object id, x, y)], in build order."""
    vs = "".join(f'<vertex x="{x}" y="{y}" z="{z}"/>' for x, y, z in CUBE_V)
    ts = "".join(f'<triangle v1="{a}" v2="{b}" v3="{c}"/>' for a, b, c in CUBE_F)
    objects = "".join(f'<object id="{i}" name="Cube {i}" type="model"><mesh><vertices>{vs}</vertices>'
                      f'<triangles>{ts}</triangles></mesh></object>' for i in sorted({it[0] for it in items}))
    build = "".join(f'<item objectid="{i}" transform="1 0 0 0 1 0 0 0 1 {x} {y} 0"/>' for i, x, y in items)

    def md(key, value):
        return f'<metadata key="{key}" value="{value}"/>'

    config = "".join("<plate>" + md("plater_id", n) + md("plater_name", name)
                     + "".join("<model_instance>" + md("object_id", o) + md("instance_id", c) + "</model_instance>"
                               for o, c in on) + "</plate>" for n, name, on in plates)
    with zipfile.ZipFile(path, "w") as z:
        z.writestr("3D/3dmodel.model", f'<model unit="millimeter" xmlns="{CORE}"><resources>{objects}</resources>'
                                       f'<build>{build}</build></model>')
        z.writestr("Metadata/model_settings.config", f"<config>{config}</config>")
        if bed:
            z.writestr("Metadata/project_settings.config",
                       '{"printable_area": ["0x0", "200x0", "200x200", "0x200"]}')
        for n, _, _ in plates:
            z.writestr(f"Metadata/plate_{n}.png", PNG + str(n).encode())
        for n in gcode:
            z.writestr(f"Metadata/plate_{n}.gcode", "G1 X10 Y10 Z0.2 E1\nG1 X20 Y10 E2\n")
    return str(path)


@pytest.fixture
def three(tmp_path):
    """Two plates in the first row, one in the second. Cube 1 is on plates 1 and 3."""
    return project(tmp_path / "three.3mf",
                   [(1, "", [(1, 0), (2, 0)]), (2, "Lid &amp; hinge", [(3, 0)]), (3, "", [(1, 1)])],
                   [(1, 50, 50), (1, 60, 70 - STEP), (2, 90, 50), (3, 100 + STEP, 100)], gcode=(1, 2, 10))


def _centre(part):
    v = part.vertices
    return tuple(np.round((v.min(axis=0) + v.max(axis=0))[:2] / 2, 3).tolist())


# ------------------------------------------------------------------ reading
def test_objects_know_their_plate(three):
    m = load_3mf(three)
    assert [(p.name, p.plate) for p in m.parts] == [("Cube 1", 1), ("Cube 1", 3), ("Cube 2", 1), ("Cube 3", 2)]
    assert [(p.number, p.name, p.origin) for p in m.plates] == [
        (1, "", (0, 0)), (2, "Lid & hinge", (STEP, 0)), (3, "", (0, -STEP))]
    assert [p.thumbnail for p in m.plates] == [PNG + b"1", PNG + b"2", PNG + b"3"]
    assert m.embedded_gcode == [f"Metadata/plate_{n}.gcode" for n in (1, 2, 10)]


def test_one_plate_alone(three):
    m = load_3mf(three)
    p3 = m.on_plate(3)
    assert [_centre(p) for p in p3.parts] == [(60, 70)]            # on the printer's plate, as in the slicer
    assert p3.thumbnail == PNG + b"3" and p3.bed == m.bed and not p3.embedded_gcode
    p2 = m.on_plate(2)
    assert [_centre(p) for p in p2.parts] == [(100, 100)]
    assert p2.embedded_gcode == ["Metadata/plate_2.gcode"]
    assert _centre(m.parts[1]) == (60, 70 - STEP)                  # the project itself is unchanged


def test_export_knows_the_plates_too(three):
    m = load_3mf(three)
    parts = parts_on_plate(read_3mf_for_export(three), m.plates[2])
    assert [(p.name, _centre(p)) for p in parts] == [("Cube 1", (60, 70))]


@pytest.mark.parametrize("n,columns", [(2, 2), (4, 2), (5, 3), (9, 3), (10, 4)])
def test_rows_as_in_the_slicer(tmp_path, n, columns):
    m = load_3mf(project(tmp_path / "n.3mf", [(i + 1, "", []) for i in range(n)], [(1, 50, 50)]))
    assert [p.origin for p in m.plates] == [(pytest.approx(i % columns * STEP), pytest.approx(-(i // columns) * STEP))
                                            for i in range(n)]


def test_without_a_printer_the_objects_stay_where_they_are(tmp_path):
    m = load_3mf(project(tmp_path / "a.3mf", [(1, "", [(1, 0)]), (2, "", [(2, 0)])],
                         [(1, 50, 50), (2, 300, 50)], bed=False))
    assert [_centre(p) for p in m.on_plate(2).parts] == [(300, 50)]


@pytest.mark.parametrize("plates", [
    [(1, "", [(1, 0), (2, 0)])],                                   # one plate: as before
    [("x", "", [(1, 0)]), (2, "", [(2, 0)])],                      # damaged
    [(i, "", []) for i in range(1, 500)],                          # far too many
])
def test_ordinary_and_odd_projects(tmp_path, plates):
    m = load_3mf(project(tmp_path / "a.3mf", plates, [(1, 50, 50), (2, 90, 50)]))
    assert len(m.parts) == 2 and m.plates == [] and m.used_plates() == []


# ------------------------------------------------------------------ in the window
@pytest.fixture
def window(tmp_path):
    from PySide6.QtCore import QEvent
    from PySide6.QtWidgets import QApplication
    app = QApplication.instance() or QApplication([])
    from printview3d.ui import main_window as mw
    w = mw.MainWindow(Settings(str(tmp_path / "settings.json")))
    yield w
    w.close()
    w.deleteLater()
    app.sendPostedEvents(None, QEvent.DeferredDelete)
    app.processEvents()


def _choice(w):
    return w.plates_layout.itemAt(w.plates_layout.count() - 1).widget()


def _drawn(w):
    b = w.scene.p.actors["bed_plate"].GetBounds()
    return tuple(round(v) for v in b[:4])


def test_choosing_a_plate(window, three):
    w = window
    w.load_sync(three)
    assert not w.plates_box.isHidden() and len(w.model.parts) == 4
    combo = _choice(w)
    assert [combo.itemText(i) for i in range(combo.count())] == ["All plates", "Plate 1", "Plate 2: Lid & hinge", "Plate 3"]
    assert _drawn(w) == (0, STEP + BED, -STEP, BED)                 # all three plates
    assert {"bed_number_1", "bed_number_2", "bed_number_3"} <= set(w.scene.p.actors)

    combo.setCurrentIndex(3)
    combo.activated.emit(3)
    assert [p.name for p in w.model.parts] == ["Cube 1"] and _choice(w).currentData() == 3
    assert _drawn(w) == (0, BED, 0, BED) and "bed_number_1" not in w.scene.p.actors
    w._refresh_panel()                                              # another language
    assert _choice(w).currentData() == 3

    w.show_plate(0)
    assert len(w.model.parts) == 4 and len(w._model_actors) == 4


def test_other_files_have_no_plates_box(window, three, tmp_path):
    w = window
    w.load_sync(three)
    w.show_plate(2)
    w.load_sync(project(tmp_path / "one.3mf", [(1, "", [(1, 0)])], [(1, 50, 50)]))
    assert w.plates_box.isHidden() and w.project is None and _drawn(w) == (0, BED, 0, BED)
    w.load_sync(three)
    assert _choice(w).currentData() == 0                            # starts with all plates again
    w.go_home()
    assert w.project is None


def test_back_from_the_toolpaths_to_the_same_plate(window, three):
    from printview3d.loaders import parse_gcode_text
    w = window
    w.load_sync(three)
    w.show_plate(2)
    w._on_embedded_loaded(w._load_token, ("__embedded__", "Metadata/plate_2.gcode",
                                          parse_gcode_text("G1 X10 Y10 Z0.2 E1\nG1 X20 Y10 E2\n")))
    assert w.plates_box.isHidden()
    w.load_sync(three)                                              # what "Back to 3D model" does
    assert _choice(w).currentData() == 2 and len(w.model.parts) == 1


def test_export_only_the_plate_that_is_shown(window, three, monkeypatch):
    w = window
    saved = []
    monkeypatch.setattr(w, "_save_combined_stl", saved.append)
    w._export_mode = "combined"
    w.load_sync(three)
    w._on_export_read(w.current_path, read_3mf_for_export(three))
    w.show_plate(1)
    w._on_export_read(w.current_path, read_3mf_for_export(three))
    assert [[p.name for p in parts] for parts in saved] == [["Cube 1", "Cube 1", "Cube 2", "Cube 3"],
                                                            ["Cube 1", "Cube 2"]]


def test_plate_menu_with_several_plates(window, three):
    w = window
    w.load_sync(three)
    w.scene.set_plate_mode("fit")
    assert _drawn(w) == (0, STEP + BED, -STEP, BED)                 # everything already fits
    w.scene.set_plate_mode("custom", (220.0, 220.0))
    assert _drawn(w) == (0, STEP + 220, -STEP, 220)
    w.scene.set_plate_mode("custom", (300.0, 300.0))                # they would overlap: only one
    assert _drawn(w) == (0, 300, 0, 300)
    w.scene.set_plate_mode("infinite")
    assert "bed_number_1" not in w.scene.p.actors
