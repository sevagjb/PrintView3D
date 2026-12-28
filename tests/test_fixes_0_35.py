"""What the review of 0.34.0 found, one test (or a few) for each bug fixed in 0.35.0."""

import json
import math
import os
import struct
import time
import zipfile

import numpy as np
import pytest

from printview3d import archive as za
from printview3d import freecad as fc
from printview3d import slicer as sl
from printview3d.loaders import FEATURES, GcodeData, file_kind, load_file, read_3mf_for_export, read_thumbnail
from printview3d.loaders.formats import _triangulate
from printview3d.loaders.freecad import FCObject, FreeCADDoc
from printview3d.loaders.gcode import parse_gcode_text
from printview3d.settings import Settings
from printview3d.ui import print_check as pc
from printview3d.ui.export_stl import printable_parts

CORE = "http://schemas.microsoft.com/3dmanufacturing/core/2015/02"
PNG = b"\x89PNG\r\n\x1a\n" + b"\0" * 50
CUBE_V = [(x, y, z) for x in (0, 10) for y in (0, 10) for z in (0, 10)]
CUBE_F = [(0, 1, 3), (0, 3, 2), (4, 6, 7), (4, 7, 5), (0, 4, 5), (0, 5, 1), (2, 3, 7), (2, 7, 6),
          (0, 2, 6), (0, 6, 4), (1, 5, 7), (1, 7, 3)]


def sliced(feature="; FEATURE: ", layer="; CHANGE_LAYER", layers=5):
    """A small print whose wall climbs a little along each layer (a sloped seam)."""
    out = ["; HEADER_BLOCK_START", "; BambuStudio 01.00.07.01", "; total estimated time: 24m 38s",
           "; HEADER_BLOCK_END", "M83"]
    for n in range(layers):
        z = 0.2 * (n + 1)
        out += [layer, f"; Z_HEIGHT: {z:.2f}", f"G1 Z{z:.2f} F1200", "G1 X0 Y0", feature + "Outer wall"]
        out += [f"G1 X{k + 1} Y0 Z{z - 0.1 + 0.01 * (k + 1):.3f} E.1" for k in range(10)]
        out += [feature + "Sparse infill", "G1 X10 Y9 E1"]
    return "\n".join(out)


def cube_3mf(path, items, unit="millimeter", extra=None):
    vs = "".join(f'<vertex x="{x}" y="{y}" z="{z}"/>' for x, y, z in CUBE_V)
    ts = "".join(f'<triangle v1="{a}" v2="{b}" v3="{c}"/>' for a, b, c in CUBE_F)
    with zipfile.ZipFile(path, "w") as z:
        z.writestr("3D/3dmodel.model",
                   f'<model unit="{unit}" xmlns="{CORE}"><resources><object id="1" type="model"><mesh><vertices>{vs}'
                   f'</vertices><triangles>{ts}</triangles></mesh></object>'
                   '<object id="2" type="model"><components><component objectid="1" transform="1 0 0 0 1 0 0 0 1 3 0 0"/>'
                   f'</components></object></resources><build>{items}</build></model>')
        for name, data in (extra or {}).items():
            z.writestr(name, data)
    return str(path)


def sliced_3mf(path, plates=(1,)):
    """As Bambu Studio's "Export plate sliced file" writes it: G-code, pictures, no objects."""
    with zipfile.ZipFile(path, "w") as z:
        z.writestr("3D/3dmodel.model", f'<model unit="millimeter" xmlns="{CORE}"><metadata name="Application">'
                                       'BambuStudio-01.00.07.01</metadata><resources></resources></model>')
        z.writestr("Metadata/project_settings.config",
                   json.dumps({"printable_area": ["0x0", "256x0", "256x256", "0x256"]}))
        info = ""
        for n in plates:
            # The time and weight are in slice_info.config, outside the G-code.
            code = sliced(layers=n + 4).replace("; total estimated time: 24m 38s", "")
            z.writestr(f"Metadata/plate_{n}.gcode", code)
            z.writestr(f"Metadata/plate_{n}.png", PNG + str(n).encode())
            info += (f'<plate><metadata key="index" value="{n}"/><metadata key="prediction" value="{60 * n}"/>'
                     f'<metadata key="weight" value="{10 + n}.72"/></plate>')
        z.writestr("Metadata/slice_info.config", f"<config>{info}</config>")
    return str(path)


def volume(part):
    a, b, c = (part.vertices.astype(float)[part.faces[:, k]] for k in range(3))
    return float((a * np.cross(b, c)).sum() / 6)


# ------------------------------------------------------------------ Bambu Studio G-code
@pytest.mark.parametrize("feature, layer", [("; FEATURE: ", "; CHANGE_LAYER"), (";TYPE:", ";LAYER_CHANGE"),
                                            (";TYPE:", ";LAYER:3")])
def test_layers_and_features_of_every_slicer(feature, layer):
    g = parse_gcode_text(sliced(feature, layer))
    assert g.n_layers == 5
    assert g.feature_counts["outer_wall"] == 50 and g.feature_counts["infill"] == 5
    assert "other" not in g.feature_counts


def test_only_one_kind_of_layer_comment_counts():
    """Many people let PrusaSlicer write ;LAYER: too (for Octolapse)."""
    assert parse_gcode_text(sliced(";TYPE:", ";LAYER_CHANGE\n;LAYER:7")).n_layers == 5


def test_bambu_header():
    new = ("; model printing time: 13m 1s; total estimated time: 19m 3s\n; total filament length [mm] : 1073.5\n"
           "; total filament weight [g] : 3.21\n" + sliced())
    assert parse_gcode_text(new).meta["Print time"] == "13m 1s"
    assert parse_gcode_text(new).meta["Filament (g)"] == "3.21"
    assert parse_gcode_text(new).meta["Filament (mm)"] == "1073.5"
    assert parse_gcode_text(sliced()).meta["Print time"] == "24m 38s"


def test_sliced_3mf_without_objects(tmp_path):
    path = sliced_3mf(tmp_path / "Benchy.gcode.3mf")
    assert file_kind(path) == "gcode"
    g = load_file(path)
    assert isinstance(g, GcodeData) and g.n_layers == 5
    assert g.thumbnail == PNG + b"1" == read_thumbnail(path)
    assert g.bed == (0, 256, 0, 256)
    assert g.meta["Filament (g)"] == "11.72"
    # What is in the file decides, not its name.
    assert isinstance(load_file(sliced_3mf(tmp_path / "renamed.3mf")), GcodeData)
    assert len(load_file(cube_3mf(tmp_path / "x.gcode.3mf", '<item objectid="1"/>')).parts) == 1
    with pytest.raises(ValueError, match="no printable objects"):
        load_file(cube_3mf(tmp_path / "empty.3mf", '<item objectid="7"/>'))


# ------------------------------------------------------------------ other G-code
def moves(text):
    g = parse_gcode_text("M83\n" + text)
    return g, g.starts[g.types != len(FEATURES) - 1], g.ends[g.types != len(FEATURES) - 1]


@pytest.mark.parametrize("line", ["G1X10Y20E1", "G01 X10 Y20 E1", "N12 G1 X10 Y20 E1*71", "g1 x10y20 e1", "G1 X 10 Y 20 E 1"])
def test_ways_to_write_a_move(line):
    _, _, ends = moves(line)
    assert ends.tolist() == [[10, 20, 0]]


def test_other_commands_are_not_moves():
    assert moves("G10 X5 Y5 E1\nG1.5 X5 E1\nM104 S200\nT0\nG92.1 X3")[0].n_segments == 0


def test_inches():
    _, _, ends = moves("G20\nG1 X1 Y2 E1\nG21\nG1 X1 Y2 E1")
    assert np.allclose(ends, [[25.4, 50.8, 0], [1, 2, 0]])


def test_full_circle():
    g, a, b = moves("G1 X10 Y0\nG2 X10 Y0 I-10 J0 E5")
    assert np.allclose(np.hypot(b[:, 0], b[:, 1]), 10, atol=1e-4)
    assert np.linalg.norm(b - a, axis=1).sum() == pytest.approx(2 * math.pi * 10, rel=0.01)


@pytest.mark.parametrize("line, top, length", [
    ("G2 X10 Y0 R10 E5", 10, math.pi * 10),                       # over the top, clockwise
    ("G3 X10 Y0 R10 E5", 0, math.pi * 10),
    ("G2 X0 Y10 R10 E5", 10, math.pi * 5), ("G2 X0 Y10 R-10 E5", 20, math.pi * 15)])
def test_arcs_by_radius(line, top, length):
    _, a, b = moves("G1 X-10 Y0\n" + line)
    assert b[:, 1].max() == pytest.approx(top, abs=0.02)
    assert np.linalg.norm(b - a, axis=1).sum() == pytest.approx(length, rel=0.01)


def test_objects_printed_one_by_one_without_layer_comments():
    one = "".join(f"G1 Z{z}\nG1 X{{0}} E1\nG1 X{{1}} E1\n" for z in (0.2, 0.4, 0.6))
    g, _, _ = moves(one.format(5, 9) + one.format(50, 55))
    assert g.n_layers == 6 and np.allclose(g.layer_z, [0.2, 0.4, 0.6] * 2)


# ------------------------------------------------------------------ 3MF
def test_mirrored_object_keeps_its_outside_out(tmp_path):
    path = cube_3mf(tmp_path / "m.3mf", '<item objectid="1" transform="-1 0 0 0 1 0 0 0 1 50 0 0"/>'
                                        '<item objectid="2" transform="1 0 0 0 1 0 0 0 -1 0 0 10"/>')
    for parts in (load_file(path).parts, read_3mf_for_export(path)):
        assert [round(volume(p)) for p in parts] == [1000, 1000]
        assert not pc.mesh_report(parts[0].vertices, parts[0].faces)["flipped"].any()


def test_moves_are_in_the_unit_of_the_file(tmp_path):
    parts = load_file(cube_3mf(tmp_path / "i.3mf", '<item objectid="1"/><item objectid="2" transform='
                                                   '"1 0 0 0 1 0 0 0 1 20 0 0"/>', unit="inch")).parts
    x = [(p.vertices[:, 0].min(), p.vertices[:, 0].max()) for p in parts]
    assert np.allclose(x, [(0, 254), (23 * 25.4, 33 * 25.4)], atol=1e-3)


def test_objects_that_are_not_printed(tmp_path):
    parts = read_3mf_for_export(cube_3mf(tmp_path / "p.3mf", '<item objectid="1" printable="0"/><item objectid="2"/>'))
    assert [p.printable for p in parts] == [False, True]
    assert printable_parts(parts) == parts[1:]
    assert printable_parts(parts[:1]) == parts[:1]                # nothing else: still something to save


# ------------------------------------------------------------------ STL, OBJ, PLY, OFF
def binary_stl(header=b""):
    tris = b"".join(struct.pack("<12fH", 0, 0, 0, *CUBE_V[a], *CUBE_V[b], *CUBE_V[c], 0) for a, b, c in CUBE_F)
    return header.ljust(80, b"\0") + struct.pack("<I", 12) + tris


def text_stl():
    return "solid Cube\n" + "".join(
        "facet normal 0 0 0\nouter loop\n" + "".join("vertex %g %g %g\n" % CUBE_V[i] for i in f)
        + "endloop\nendfacet\n" for f in CUBE_F) + "endsolid\n"


@pytest.mark.parametrize("data", [
    binary_stl(), binary_stl() + b"\n", binary_stl(b"solid cube") + b"more", text_stl().encode(),
    text_stl().upper().encode()])
def test_stl_files_that_open(tmp_path, data):
    (tmp_path / "a.stl").write_bytes(data)
    assert load_file(str(tmp_path / "a.stl")).n_triangles == 12


def test_stl_that_was_cut_off(tmp_path):
    (tmp_path / "a.stl").write_bytes(binary_stl()[:-60])
    with pytest.raises(ValueError, match="incomplete"):
        load_file(str(tmp_path / "a.stl"))


NOTCH = [(0, 0), (10, 0), (10, 10), (5, 5), (0, 10)]              # 75 mm²


def notch_file(kind):
    pts = [f"{x} {y} 0" for x, y in NOTCH]
    if kind == "obj":
        return "".join(f"v {p}\n" for p in pts) + "f 3 4 5 \\\n 1 2\n"
    if kind == "off":
        return "OFF\n5 1 0\n" + "\n".join(pts) + "\n5 2 3 4 0 1\n"
    return ("ply\nformat ascii 1.0\nelement vertex 5\nproperty float x\nproperty float y\nproperty float z\n"
            "element face 1\nproperty list uchar int vertex_indices\nend_header\n" + "\n".join(pts) + "\n5 2 3 4 0 1\n")


@pytest.mark.parametrize("kind", ["obj", "off", "ply"])
def test_a_notch_is_not_filled_in(tmp_path, kind):
    path = tmp_path / f"a.{kind}"
    path.write_text(notch_file(kind))
    part = load_file(str(path)).parts[0]
    n, area = pc.face_normals(part.vertices, part.faces)
    assert len(part.faces) == 3 and area.sum() == pytest.approx(75) and (n[:, 2] > 0.99).all()


def test_stars_in_any_direction():
    rng = np.random.default_rng(1)
    for t in range(60):
        n = int(rng.integers(5, 30))
        a = np.arange(n) * 2 * math.pi / n * (1 if t % 2 else -1)
        r = rng.uniform(1, 10, n)
        turn = np.linalg.qr(rng.normal(size=(3, 3)))[0]
        p = np.stack([r * np.cos(a), r * np.sin(a), 0 * a], axis=1) @ turn + rng.uniform(-50, 50, 3)
        tris = _triangulate([[0, 1, 2], list(range(n))], p)[1:]
        whole = np.linalg.norm(np.cross(p, np.roll(p, -1, axis=0)).sum(axis=0)) / 2
        assert len(tris) == n - 2 and pc.face_normals(p, tris)[1].sum() == pytest.approx(whole)


# ------------------------------------------------------------------ Check
def test_exactly_on_the_limit_is_fine():
    rng = np.random.default_rng(0)
    for _ in range(100):
        at = rng.uniform(0, 250, 3)
        v = (np.array([(0, 0, 0), (0, 5, 0), (-5, 0, 5)]) + at).astype(np.float32)     # leans 45°
        f = [(0, 2, 1)] if pc.face_normals(v, [(0, 2, 1)])[0][0, 2] < 0 else [(0, 1, 2)]
        assert not pc.overhang_faces(v, f, 45, floor_z=-1).any()
        assert pc.overhang_faces(v, f, 44, floor_z=-1).all()
    v = np.array(CUBE_V, float) * (0.04, 1, 1)
    for shift in rng.uniform(0, 250, 20):
        wall = (v + (shift, 0, 0)).astype(np.float32)
        assert not pc.thin_faces(wall, CUBE_F, 0.4).any()
        assert pc.thin_faces(wall, CUBE_F, 0.45).any()


def test_a_scan_with_many_specks_is_quick():
    """20,000 specks took over 30 seconds."""
    n = 60                                                        # n x n specks, in and around a block
    grid = np.stack(np.meshgrid(np.arange(n), np.arange(n), [0.0]), axis=-1).reshape(-1, 3) * 0.5 + (0.1, 0.1, 5)
    speck = np.array(CUBE_V, float) * 0.02
    v = np.vstack([(speck + grid[:, None]).reshape(-1, 3), np.array(CUBE_V, float) * (1.5, 3, 1)])
    f = np.vstack([np.array(CUBE_F) + 8 * k for k in range(n * n + 1)])
    start = time.perf_counter()
    r = pc.mesh_report(v, f)
    assert time.perf_counter() - start < 5
    inside = (grid[:, 0] < 15).sum()
    assert r["pieces"] == n * n + 1 and r["loose_pieces"] == n * n - inside


# ------------------------------------------------------------------ settings, slicers, ZIP files, cache
def test_two_windows_keep_each_others_settings(tmp_path):
    path = str(tmp_path / "settings.json")
    a, b = Settings(path), Settings(path)
    a.set("slicer_id", "orcaslicer")
    a.add_recent("/x/a.stl")
    b.set("show_bed", False)
    b.add_recent("/x/b.stl")
    c = Settings(path)
    assert c.get("slicer_id") == "orcaslicer" and c.get("show_bed") is False
    assert [os.path.basename(p) for p in c.get("recent_files")] == ["b.stl", "a.stl"]
    a.clear_recent()
    b.set("units", "in")
    assert Settings(path).get("recent_files") == []


@pytest.mark.parametrize("old, new", [
    ("PrusaSlicer-2.7.4+linux-x64-GTK3-202404050928.AppImage",
     "PrusaSlicer-2.8.0+linux-x64-newer-distros-GTK3-202406270929.AppImage"),
    ("OrcaSlicer_Linux_AppImage_Ubuntu2404_V2.2.0.AppImage", "OrcaSlicer_Linux_V2.3.0.AppImage"),
    ("BambuStudio_ubuntu-24.04_v01.09.AppImage", "BambuStudio_ubuntu-22.04_v01.10.AppImage"),
    ("Creality/Creality Print 5.1.7/CrealityPrint.exe", "Creality/Creality Print 6.1/CrealityPrint.exe"),
    ("PrusaSlicer Linux 2.9.1", "PrusaSlicer Linux 2.10.0")])
def test_the_newest_slicer(old, new):
    assert sl._version_key(new) > sl._version_key(old)


def test_companions_in_a_zip(tmp_path, monkeypatch):
    monkeypatch.setattr(za, "cache_root", lambda: str(tmp_path / "cache" / "zip"))
    tri = struct.pack("<9f", 0, 0, 0, 1, 0, 0, 0, 1, 0)
    gltf = {"asset": {"version": "2.0"}, "scenes": [{"nodes": [0]}], "scene": 0, "nodes": [{"mesh": 0}],
            "meshes": [{"primitives": [{"attributes": {"POSITION": 0}}]}],
            "accessors": [{"bufferView": 0, "componentType": 5126, "count": 3, "type": "VEC3"}],
            "bufferViews": [{"buffer": 0, "byteLength": 36}], "buffers": [{"uri": "data/my%20part.bin", "byteLength": 36}]}
    with zipfile.ZipFile(tmp_path / "m.zip", "w") as z:
        z.writestr("m/a.obj", "mtllib ./a.mtl\nmtllib ../secret.mtl\nusemtl red\nv 0 0 0\nv 1 0 0\nv 0 1 0\nf 1 2 3\n")
        z.writestr("m/a.mtl", "newmtl red\nKd 1 0 0\n")
        z.writestr("secret.mtl", "newmtl red\nKd 0 1 0\n")
        z.writestr("m/b.gltf", json.dumps(gltf))
        z.writestr("m/data/my part.bin", tri)
        z.writestr("m/readme.txt", "hello")
    c = za.open_archive(str(tmp_path / "m.zip"))
    by_name = {e.name: e.path for e in c.entries}
    assert load_file(by_name["a.obj"]).parts[0].color == "#ff0000"
    assert load_file(by_name["b.gltf"]).n_triangles == 1
    assert c.skipped == 2                                         # the text file and secret.mtl
    assert not [p for p in (tmp_path / "cache").rglob("secret.mtl")]


def test_old_converted_files_are_removed(tmp_path, monkeypatch):
    monkeypatch.setattr(fc, "cache_dir", lambda: str(tmp_path / "freecad"))
    monkeypatch.setattr(fc, "MAX_CACHE_BYTES", 2500)
    day, now = 24 * 3600, time.time()
    for name, age in (("new", 0), ("a", 3), ("b", 5), ("c", 6), ("old", 40)):
        (tmp_path / "freecad" / name).mkdir(parents=True)
        (tmp_path / "freecad" / name / "0.stl").write_bytes(b"x" * 1000)
        os.utime(tmp_path / "freecad" / name, (now - age * day,) * 2)
    (tmp_path / "to-slicer").mkdir()
    for name, age in (("x.stl", 1), ("y.stl", 9)):
        (tmp_path / "to-slicer" / name).write_bytes(b"x")
        os.utime(tmp_path / "to-slicer" / name, (now - age * day,) * 2)
    fc.clean_cache(str(tmp_path / "freecad" / "c"))
    assert sorted(os.listdir(tmp_path / "freecad")) == ["c", "new"]
    assert os.listdir(tmp_path / "to-slicer") == ["x.stl"]


# ------------------------------------------------------------------ FreeCAD links
def test_freecad_links():
    doc = FreeCADDoc()
    for o in (FCObject("Box", "Box", "Part::Box", visible=False, shape_file="Box.brp"),
              FCObject("Link", "Left foot", "App::Link", link_to="Box"),
              FCObject("Gone", "Gone", "App::Link", link_to="Nothing"),
              FCObject("Hidden", "Hidden", "App::Link", visible=False, link_to="Box"),
              FCObject("Far", "Far", "App::Link", link_outside=True)):
        doc.objects[o.name] = o
    assert [o.label for o in doc.shown()] == ["Left foot"]
    assert [o.name for o in doc.links_outside()] == ["Far"]


# ------------------------------------------------------------------ the window
@pytest.fixture
def window(tmp_path, monkeypatch):
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication
    from printview3d.ui import main_window as mw
    app = QApplication.instance() or QApplication([])
    said = []
    monkeypatch.setattr(mw, "message_box", lambda parent, icon, title, text: said.append(title))
    w = mw.MainWindow(Settings(str(tmp_path / "settings.json")))
    w.resize(1000, 700)
    w.show()
    w.said = said

    def wait(until, seconds=20):
        end = time.time() + seconds
        while not until() and time.time() < end:
            app.processEvents()
            time.sleep(0.005)
        assert until()

    w.wait = wait
    yield w
    w.close()


def test_sliced_plates_in_the_window(window, tmp_path):
    w = window
    w.load_sync(sliced_3mf(tmp_path / "two.gcode.3mf", plates=(1, 2)))
    assert w.current_kind == "gcode" and w.gcode.n_layers == 5 and w.model is None
    assert not w.act_export_stl.isVisible() and w.slicer_btn.isEnabled()
    buttons = [w.embedded_layout.itemAt(i).widget() for i in range(w.embedded_layout.count())]
    assert [b.isEnabled() for b in buttons] == [False, True]      # the plate shown, and the other one
    buttons[1].click()
    w.wait(lambda: w.gcode is not None and w.gcode.n_layers == 6)
    assert w.slicer_btn.isEnabled()
    assert w.gcode.thumbnail == PNG + b"2"
    assert w.gcode.meta["Print time"] == "2m 0s"
    assert w.gcode.meta["Filament (g)"] == "12.72"
    assert w.gcode.bed == (0, 256, 0, 256)
    w.embedded_layout.itemAt(0).widget().click()
    w.wait(lambda: w.gcode is not None and w.gcode.n_layers == 5)
    assert w.gcode.thumbnail == PNG + b"1"
    assert w.gcode.meta["Print time"] == "1m 0s"
    assert w.gcode.meta["Filament (g)"] == "11.72"
    assert w.gcode.bed == (0, 256, 0, 256)
    w.load_sync(sliced_3mf(tmp_path / "one.3mf"))                 # one plate: nothing to choose
    assert w.current_kind == "gcode" and w.embedded_box.isHidden()


@pytest.mark.parametrize("missing,other", [(1, 2), (2, 1)])
def test_missing_details_are_not_copied_from_another_plate(window, tmp_path, missing, other):
    path = sliced_3mf(tmp_path / "two.gcode.3mf", plates=(other,))
    with zipfile.ZipFile(path, "a") as z:
        z.writestr(f"Metadata/plate_{missing}.gcode", sliced(layers=7))
    window.load_sync(path)
    if missing == 2:
        window.embedded_layout.itemAt(1).widget().click()
        window.wait(lambda: window.gcode.n_layers == 7)
    assert window.gcode.thumbnail is None
    assert "Filament (g)" not in window.gcode.meta
    assert window.gcode.meta["Print time"] == "24m 38s"


def test_a_file_that_fails_leaves_the_folder(window, tmp_path):
    w = window
    folder = tmp_path / "f"
    folder.mkdir()
    for name in ("a.stl", "b.stl"):
        (folder / name).write_bytes(binary_stl())
    (tmp_path / "bad.stl").write_bytes(b"nothing")
    (tmp_path / "good.stl").write_bytes(binary_stl())
    w.open_folder(str(folder), sync=True)
    w.load(str(tmp_path / "bad.stl"))
    w.wait(lambda: w.said)
    w._open_folder_entry(1)
    w.wait(lambda: os.path.basename(w.current_path) == "b.stl")
    assert w.folder is not None
    w.load_sync(str(tmp_path / "good.stl"))
    assert w.folder is None and w.folder_box.isHidden()


def test_failed_folder_switch_keeps_the_list_working(window, tmp_path):
    w = window
    old, new = tmp_path / "old", tmp_path / "new"
    old.mkdir()
    new.mkdir()
    (old / "a.stl").write_bytes(binary_stl())
    (old / "b.stl").write_bytes(binary_stl())
    (new / "bad.stl").write_bytes(b"nothing")
    (new / "other.stl").write_bytes(binary_stl())
    w.open_folder(str(old), sync=True)
    w.open_folder(str(new))
    w.wait(lambda: w.said)
    # The list still shows a.stl and b.stl. Clicking b.stl must not open other.stl.
    w.folder_list.itemClicked.emit(w.folder_list.item(1))
    w.wait(lambda: w.current_path != str(old / "a.stl"))
    assert w.current_path == str(old / "b.stl")


def test_failed_folder_entry_can_be_retried(window, tmp_path):
    w = window
    (tmp_path / "a.stl").write_bytes(binary_stl())
    bad = tmp_path / "b.stl"
    bad.write_bytes(b"nothing")
    w.open_folder(str(tmp_path), sync=True)
    w.folder_list.setCurrentRow(1)
    w.folder_list.itemClicked.emit(w.folder_list.item(1))
    w.wait(lambda: w.said)
    assert w.folder_list.currentRow() == 0
    bad.write_bytes(binary_stl())
    w.folder_list.itemClicked.emit(w.folder_list.item(1))
    w.wait(lambda: w.current_path == str(bad))
    assert w.folder_list.currentRow() == 1


def test_quick_arrow_keys_in_a_folder(window, tmp_path):
    w = window
    for name in ("a.stl", "b.stl", "c.stl"):
        (tmp_path / name).write_bytes(binary_stl())
    w.open_folder(str(tmp_path), sync=True)
    w._arrow_key(-1)
    w._arrow_key(-1)                       # Down again before the first load finishes
    w.wait(lambda: w.slicer_btn.isEnabled())
    assert w.current_path == str(tmp_path / "c.stl") and w.folder_list.currentRow() == 2


def test_toolpaths_asked_for_while_a_file_loads(window, tmp_path):
    w = window
    w.load_sync(cube_3mf(tmp_path / "p.3mf", '<item objectid="1"/>', extra={"Metadata/plate_1.gcode": sliced()}))
    (tmp_path / "other.stl").write_bytes(binary_stl())
    w.load(str(tmp_path / "other.stl"))
    assert not w.slicer_btn.isEnabled()
    w._show_embedded("Metadata/plate_1.gcode")
    w.wait(lambda: w.gcode is not None)
    assert w.slicer_btn.isEnabled()


def test_a_newer_file_stops_the_older_one(window):
    w, steps = window, []

    def job(step):
        for i in range(2000):
            steps.append(i)
            step(i / 2000)
            time.sleep(0.005)
        return ("__never__",)

    w._load_token += 1
    w._in_background(w._load_token, job)
    w.wait(lambda: len(steps) > 3)
    w._load_token += 1
    time.sleep(0.1)
    n = len(steps)
    time.sleep(0.1)
    assert len(steps) == n < 2000 and not w.said


def test_screenshot_that_cannot_be_saved(window, tmp_path, monkeypatch):
    from printview3d.ui import main_window as mw
    w = window
    (tmp_path / "a.stl").write_bytes(binary_stl())
    w.load_sync(str(tmp_path / "a.stl"))
    target = [str(tmp_path / "no" / "such" / "shot.png")]
    monkeypatch.setattr(mw.QFileDialog, "getSaveFileName", staticmethod(lambda *a, **k: (target[0], "")))
    monkeypatch.setattr(w.plotter, "screenshot", lambda path: open(path, "wb").close())
    w.save_screenshot()
    assert len(w.said) == 1 and w.view_cube.visible
    target[0] = str(tmp_path / "shot")
    w.save_screenshot()
    assert len(w.said) == 1 and (tmp_path / "shot.png").exists()


def test_recent_files_on_a_slow_drive(window, tmp_path, monkeypatch):
    w = window
    (tmp_path / "here.stl").write_bytes(binary_stl())
    here, far = str(tmp_path / "here.stl"), str(tmp_path / "far.stl")
    w.settings.set("recent_files", [here, far])
    real, answer = os.path.isfile, []

    def isfile(p):
        while p == far and not answer:
            time.sleep(0.01)
        return real(p)

    monkeypatch.setattr(os.path, "isfile", isfile)

    def listed():
        return [a.text().split()[0] for a in w.recent_menu.actions() if ".stl" in a.text()]

    start = time.perf_counter()
    w._refresh_recent_menu()
    assert time.perf_counter() - start < 2 and listed() == ["here.stl", "far.stl"]
    answer.append(True)                                           # the drive answers: it is gone
    w.wait(lambda: listed() == ["here.stl"])


def test_layer_slider_draws_the_same_lines(window):
    """The lines come ready-made now; the same ones must be drawn."""
    w = window
    g = parse_gcode_text(sliced())
    w.scene.show_gcode(g)
    visible = np.ones(len(FEATURES), bool)
    visible[1] = False
    for layer, only in ((0, False), (2, False), (3, True), (4, False)):
        w.scene.update_gcode(layer, only, visible)
        on = visible[g.types] & (g.types != len(FEATURES) - 1) & (g.layers <= layer)
        if only:
            on &= g.layers == layer
        mapper = w.plotter.actors["gcode"].mapper
        mapper.Update()
        poly = mapper.dataset
        assert poly.n_cells == on.sum()
        assert np.allclose(poly.points[0::2], g.starts[on]) and np.allclose(poly.points[1::2], g.ends[on])


def test_check_a_big_model_in_the_background(window, monkeypatch):
    from printview3d.loaders import MeshPart
    w = window
    monkeypatch.setattr(pc, "BACKGROUND_FACES", 4)
    v = np.array(CUBE_V, np.float32) + (0, 0, 5)
    low = np.array([(50, 0, 0), (51, 0, 0), (50, 1, 0)], np.float32)
    w.check.set_model([MeshPart("a", v, np.array(CUBE_F)), MeshPart("b", low, np.array([(0, 2, 1)]))])
    w.check.set_active(True)
    assert w.check.counts()["overhang"] is None
    w.wait(lambda: not w.check.mesh_busy)
    assert w.check.counts()["overhang"] == 2
    w.check.set_angle(89)
    w.check.set_angle(60)
    w.wait(lambda: w.check._overhangs_for == (60.0, 0.0))
    assert w.check.counts()["overhang"] == 2


def test_faces_stay_lit_after_measure_off_and_on(window):
    from types import SimpleNamespace
    m = window.measure
    m._face_meshes = {1: "used", 2: "not used"}
    m.items = [SimpleNamespace(faces=[SimpleNamespace(part=1)], complete=True)]
    monkey = m._update
    m._update = lambda: None
    try:
        m.stop()
    finally:
        m._update = monkey
        m.items = []
    assert m._face_meshes == {1: "used"}
