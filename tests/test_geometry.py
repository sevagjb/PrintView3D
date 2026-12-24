"""Broken geometry (item L2 of SECURITY_HARDENING.md): points at no real place, numbers that are none,
and file names that Windows takes for a device."""

import json
import os
import struct
import zipfile

import numpy as np
import pytest

from printview3d import archive
from printview3d.loaders import load_file, parse_gcode_text, read_3mf_for_export
from printview3d.loaders.limits import MAX_COORDINATE
from printview3d.loaders.mesh import MeshPart, check_points, safe_file_name
from printview3d.safefile import reserved_on_windows

BAD = ["nan", "inf", "-inf", "1e30", "1e999"]


def _stl_text(bad):
    return f"solid x\nfacet normal 0 0 1\nouter loop\nvertex 0 0 0\nvertex 1 0 {bad}\nvertex 0 1 0\nendloop\nendfacet\nendsolid x\n"


def _stl_binary(bad):
    corners = struct.pack("<9f", 0, 0, 0, 1, 0, float(np.float32(bad)), 0, 1, 0)
    return b"x" * 80 + struct.pack("<I", 1) + b"\0" * 12 + corners + b"\0\0"


def _obj(bad):
    return f"v 0 0 0\nv 1 0 {bad}\nv 0 1 0\nf 1 2 3\n"


def _ply(bad):
    return ("ply\nformat ascii 1.0\nelement vertex 3\nproperty float x\nproperty float y\nproperty float z\n"
            f"element face 1\nproperty list uchar int vertex_indices\nend_header\n0 0 0\n1 0 {bad}\n0 1 0\n3 0 1 2\n")


def _off(bad):
    return f"OFF\n3 1 0\n0 0 0\n1 0 {bad}\n0 1 0\n3 0 1 2\n"


def _3mf(path, bad="0", transform=""):
    ns = 'xmlns="http://schemas.microsoft.com/3dmanufacturing/core/2015/02"'
    place = f' transform="{transform}"' if transform else ""
    with zipfile.ZipFile(path, "w") as z:
        z.writestr("3D/m.model", f'<model unit="millimeter" {ns}><resources><object id="1"><mesh><vertices>'
                   f'<vertex x="0" y="0" z="0"/><vertex x="1" y="0" z="{bad}"/><vertex x="0" y="1" z="0"/></vertices>'
                   f'<triangles><triangle v1="0" v2="1" v3="2"/></triangles></mesh></object></resources>'
                   f'<build><item objectid="1"{place}/></build></model>')
    return str(path)


def _write(path, content):
    path.write_bytes(content if isinstance(content, bytes) else content.encode())
    return str(path)


@pytest.mark.filterwarnings("ignore::RuntimeWarning")
@pytest.mark.parametrize("bad", BAD)
@pytest.mark.parametrize("name,make", [("a.stl", _stl_text), ("b.stl", _stl_binary), ("a.obj", _obj),
                                       ("a.ply", _ply), ("a.off", _off)])
def test_a_point_at_no_real_place_is_refused(tmp_path, name, make, bad):
    assert load_file(_write(tmp_path / name, make("0"))).n_triangles == 1
    with pytest.raises(ValueError, match="no valid position"):
        load_file(_write(tmp_path / name, make(bad)))


@pytest.mark.filterwarnings("ignore::RuntimeWarning")
@pytest.mark.parametrize("read", [load_file, read_3mf_for_export])
@pytest.mark.parametrize("how", [{"bad": b} for b in BAD] + [{"transform": "1 0 0 0 1 0 0 0 1 0 0 nan"},
                                                             {"transform": "1 0 0 0 1 0 0 0 1 0 0 1e300"}])
def test_the_same_in_a_3mf(tmp_path, read, how):
    assert read(_3mf(tmp_path / "ok.3mf"))
    with pytest.raises(ValueError, match="no valid position"):
        read(_3mf(tmp_path / "a.3mf", **how))


@pytest.mark.filterwarnings("ignore::RuntimeWarning")
def test_the_same_in_a_gltf(tmp_path):
    import base64
    data = struct.pack("<9f", 0, 0, 0, 1, 0, float("nan"), 0, 1, 0)
    doc = {"asset": {"version": "2.0"}, "meshes": [{"primitives": [{"attributes": {"POSITION": 0}}]}],
           "buffers": [{"byteLength": 36, "uri": "data:;base64," + base64.b64encode(data).decode()}],
           "bufferViews": [{"buffer": 0, "byteLength": 36}],
           "accessors": [{"bufferView": 0, "componentType": 5126, "count": 3, "type": "VEC3"}]}
    with pytest.raises(ValueError, match="no valid position"):
        load_file(_write(tmp_path / "a.gltf", json.dumps(doc)))


def test_broken_points_that_nothing_uses_are_left_out():
    v = np.array([[np.nan, 0, 0], [0, 0, 0], [np.inf, 0, 0], [1, 0, 0], [0, 1, 0]], np.float32)
    colors = np.arange(15, dtype=np.uint8).reshape(5, 3)
    part, = check_points([MeshPart("a", v, np.array([[1, 3, 4]]), vertex_colors=colors)], "PLY")
    assert part.vertices.tolist() == [[0, 0, 0], [1, 0, 0], [0, 1, 0]] and part.faces.tolist() == [[0, 1, 2]]
    assert part.vertex_colors.tolist() == colors[[1, 3, 4]].tolist()


def test_a_coordinate_at_the_limit():
    at = np.array([[0, 0, 0], [MAX_COORDINATE / 2, 0, 0], [0, 1, 0]], np.float64)
    faces = np.array([[0, 1, 2]])
    assert check_points([MeshPart("a", at, faces)], "STL")
    with pytest.raises(ValueError):
        check_points([MeshPart("a", at * 2.1, faces)], "STL")


@pytest.mark.parametrize("name,text", [
    ("zero.obj", "v 0 0 0\nv 1 0 0\nv 0 1 0\nf 0 1 2\nv 5 5 5\n"),        # they start at 1
    ("huge.obj", "v 0 0 0\nv 1 0 0\nv 0 1 0\nf 1 2 99999999999999999999999\n"),
    ("nan.ply", _ply("0").replace("3 0 1 2", "3 0 1 nan")),
    ("inf.ply", _ply("0").replace("3 0 1 2", "3 0 1 inf")),
    ("short.ply", _ply("0").replace("3 0 1 2", "3 0 1")),
    ("count.ply", _ply("0").replace("3 0 1 2", "inf 0 1 2")),
    ("negative.off", _off("0").replace("3 0 1 2", "-1 0 1 2")),
    ("short.off", _off("0").replace("3 0 1 2", "4 0 1 2")),
    ("less.off", _off("0").replace("3 1 0", "3 -1 0")),
])
def test_wrong_vertex_numbers_are_refused(tmp_path, name, text):
    with pytest.raises(ValueError, match="do not exist|damaged|incomplete"):
        load_file(_write(tmp_path / name, text))


def test_a_colour_that_is_no_number_does_no_harm(tmp_path):
    _write(tmp_path / "a.mtl", "newmtl m\nKd inf nan 0.5\n")
    m = load_file(_write(tmp_path / "a.obj", "mtllib a.mtl\nusemtl m\n" + _obj("0")))
    assert m.parts[0].color.startswith("#ff") and m.parts[0].color.endswith("80")


@pytest.mark.parametrize("bad", ["nan", "inf", "-1e999", "1e30"])
def test_gcode_skips_numbers_that_are_none(bad):
    good = "G1 X10 Y0 E1\nG1 X10 Y10 E2\n"
    want = parse_gcode_text("G1 X5 E0.5\n" + good)
    got = parse_gcode_text(f"G1 X5 Y{bad} E0.5\n" + good + f"G2 X10 Y10 I{bad}\nG92 X{bad}\n")
    assert got.meta == want.meta and got.extrusion_bounds == want.extrusion_bounds


# ---------------------------------------------------------------- names that are a device in Windows
@pytest.mark.parametrize("name", ["CON", "con.stl", "NUL.tar.gz", "Aux .stl", "com1", "LPT0.obj", "COM¹.stl", "lpt³", "CONIN$", "conout$.stl"])
def test_device_names(name):
    assert reserved_on_windows(name)
    assert not reserved_on_windows(archive.safe_file_name("a/" + name, "x"))
    assert not reserved_on_windows(safe_file_name(name) + ".stl")


@pytest.mark.parametrize("name", ["console.stl", "com10.stl", "my con.stl", "nul_.stl", "compact", "lpt"])
def test_ordinary_names_stay(name):
    assert not reserved_on_windows(name)
    assert archive.safe_file_name(name, "x") == name and os.path.splitext(safe_file_name(name))[0] == name.removesuffix(".stl")
