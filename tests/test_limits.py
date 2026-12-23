"""Files that ask for far more memory or work than their size suggests, and temporary files that
another program could redirect. (SECURITY_HARDENING.md: M1, M2, M7.)"""

import bz2
import json
import os
import struct
import sys
import tracemalloc
import zipfile
import zlib

import pytest

from printview3d import archive, safefile
from printview3d.loaders import gcode, limits, load_file, mesh, zipsafe
from printview3d.settings import Settings

from test_file_safety import MESH, _triangle_doc, make_3mf, make_gltf

MB = 1024 ** 2


def _info(size, packed):
    i = zipfile.ZipInfo("x")
    i.file_size, i.compress_size = size, packed
    return i


# ------------------------------------------------------------------ ZIP: the limits themselves
@pytest.mark.parametrize("size, packed, refused", [
    (zipsafe.MAX_FILE_BYTES, zipsafe.MAX_FILE_BYTES // 10, False),            # exactly the largest part
    (zipsafe.MAX_FILE_BYTES + 1, zipsafe.MAX_FILE_BYTES // 10, True),
    (zipsafe.MAX_RATIO * 10_000, 10_000, False),                              # exactly the largest growth
    (zipsafe.MAX_RATIO * 10_000 + 1, 10_000, True),
    (zipsafe.RATIO_CHECK_FROM - 1, 1, False),                                 # just too small to matter
    (zipsafe.RATIO_CHECK_FROM, 1, True),
    (zipsafe.RATIO_CHECK_FROM, 0, True),                                      # packed into nothing at all
    (0, 0, False),
])
def test_zip_part_at_each_limit(size, packed, refused):
    assert zipsafe.too_big(_info(size, packed)) is refused


def test_zip_parts_together_have_a_limit(tmp_path, monkeypatch):
    p = tmp_path / "many.zip"
    with zipfile.ZipFile(p, "w") as z:
        for n in "abc":
            z.writestr(n, b"x" * 100)
    monkeypatch.setattr(zipsafe, "MAX_OPEN_BYTES", 200)
    with zipsafe.SafeZip(p) as z:
        assert zipsafe.read(z, "a") + zipsafe.read(z, "b") == b"x" * 200       # exactly the limit
        with pytest.raises(ValueError, match="protect your computer"):
            zipsafe.read(z, "c")


def test_zip_package_at_its_total_limit(tmp_path, monkeypatch):
    p = tmp_path / "kit.zip"
    with zipfile.ZipFile(p, "w") as z:
        z.writestr("a.stl", b"x" * 100)
        z.writestr("b.stl", b"x" * 100)
    monkeypatch.setattr(archive, "MAX_TOTAL_BYTES", 200)
    assert len(archive.read_contents(str(p)).entries) == 2
    monkeypatch.setattr(archive, "MAX_TOTAL_BYTES", 199)
    with pytest.raises(archive.ArchiveError):
        archive.read_contents(str(p))


# ------------------------------------------------------------------ ZIP: a declared size that is a lie
def _lying_zip(path, name, method, really=200 * MB, says=100):
    with zipfile.ZipFile(path, "w", method) as z:
        z.writestr(name, b"\0" * really)
    d = bytearray(path.read_bytes())
    directory = d.rfind(b"PK\1\2")
    for at in (directory + 16, 14):
        struct.pack_into("<I", d, at, zlib.crc32(b"\0" * says))
    for at in (directory + 24, 22):
        struct.pack_into("<I", d, at, says)
    path.write_bytes(d)
    return str(path)


@pytest.mark.parametrize("method, most", [(zipfile.ZIP_DEFLATED, 8), (zipfile.ZIP_LZMA, 100)])
def test_zip_part_that_unpacks_to_more_than_it_says(tmp_path, monkeypatch, method, most):
    """100 bytes declared, 200 MB inside: z.read() unpacked all of it before cutting it off."""
    f = _lying_zip(tmp_path / "lie.zip", "a.stl", method)
    monkeypatch.setattr(archive, "cache_root", lambda: str(tmp_path / "cache"))
    tracemalloc.start()
    try:
        with zipsafe.SafeZip(f) as z:
            assert zipsafe.read(z, "a.stl") == b"\0" * 100
            assert zipsafe.head(z, z.getinfo("a.stl"), 50) == b"\0" * 50
        entry = archive.open_archive(f).entries[0]
        assert os.path.getsize(entry.path) == 100
        assert tracemalloc.get_traced_memory()[1] < most * MB
    finally:
        tracemalloc.stop()


def test_rare_zip_methods_still_open(tmp_path):
    p = tmp_path / "bz2.zip"
    data = os.urandom(300_000)
    with zipfile.ZipFile(p, "w", zipfile.ZIP_BZIP2) as z:
        z.writestr("a", data)
    assert len(bz2.compress(data)) > 4096                          # more than one step
    with zipsafe.SafeZip(p) as z:
        assert zipsafe.read(z, "a") == data


# ------------------------------------------------------------------ small files, much work
def test_file_larger_than_the_limit_is_not_read(tmp_path, monkeypatch):
    p = tmp_path / "big.stl"
    p.write_bytes(b"x" * 101)
    monkeypatch.setattr(limits, "MAX_MODEL_BYTES", 100)
    with pytest.raises(ValueError, match="too large to open"):
        load_file(str(p))


def test_3mf_that_places_a_mesh_too_often_is_refused(tmp_path, monkeypatch):
    comps = '<component objectid="2"/>' * 5
    f = make_3mf(tmp_path / "m.3mf", f'<object id="2" type="model">{MESH.format(v3=2)}</object>'
                                     f'<object id="1" type="model"><components>{comps}</components></object>')
    monkeypatch.setattr(limits, "MAX_TRIANGLES", 5)
    assert load_file(f).n_triangles == 5                           # exactly the limit
    monkeypatch.setattr(limits, "MAX_TRIANGLES", 4)
    with pytest.raises(ValueError, match="far more triangles"):
        load_file(f)


@pytest.mark.parametrize("name, what", [("MAX_TRIANGLES", "triangles"), ("MAX_PLACED", "objects")])
def test_gltf_that_places_a_mesh_too_often_is_refused(tmp_path, monkeypatch, name, what):
    doc = _triangle_doc()
    doc["nodes"] = [{"mesh": 0}] * 5
    doc["scenes"] = [{"nodes": [0, 1, 2, 3, 4]}]
    f = make_gltf(tmp_path / "m.gltf", doc)
    monkeypatch.setattr(limits, name, 5)
    assert load_file(f).n_triangles == 5
    monkeypatch.setattr(limits, name, 4)
    with pytest.raises(ValueError, match=f"far more {what}"):
        load_file(f)


def test_gltf_that_promises_data_it_does_not_have_is_refused(tmp_path):
    doc = _triangle_doc()
    doc["accessors"][0] = {"componentType": 5126, "count": 10 ** 12, "type": "VEC3"}      # no bufferView
    with pytest.raises(ValueError, match="damaged"):
        load_file(make_gltf(tmp_path / "m.gltf", doc))


def test_gltf_file_named_by_many_buffers_is_read_once(tmp_path):
    raw = struct.pack("<9f", 0, 0, 0, 1, 0, 0, 0, 1, 0)
    (tmp_path / "d.bin").write_bytes(raw)
    doc = _triangle_doc()
    doc["buffers"] = [{"uri": "d.bin", "byteLength": 36}, {"uri": "./d.bin", "byteLength": 36}]
    from printview3d.loaders.formats import _Gltf
    g = _Gltf(make_gltf(tmp_path / "m.gltf", doc))
    assert g.buffer(0) == raw and g.buffer(0) is g.buffer(1)


@pytest.mark.parametrize("count, rows", [
    (10 ** 12, "-1\n"),                 # each face goes back to its own start: it never ended
    (-1, "3 0 1 2\n"),
    (1, "-1 0 1 2\n"),
])
def test_ply_that_promises_what_it_does_not_have_is_refused(tmp_path, count, rows):
    p = tmp_path / "bad.ply"
    p.write_text("ply\nformat ascii 1.0\nelement vertex 3\nproperty float x\nproperty float y\nproperty float z\n"
                 f"element face {count}\nproperty list int int vertex_indices\nend_header\n"
                 "0 0 0\n1 0 0\n0 1 0\n" + rows)
    with pytest.raises(ValueError, match="damaged"):
        load_file(str(p))


def test_binary_ply_with_a_negative_list_is_refused(tmp_path):
    p = tmp_path / "bad.ply"
    p.write_bytes(b"ply\nformat binary_little_endian 1.0\nelement vertex 3\nproperty float x\nproperty float y\n"
                  b"property float z\nelement face 1\nproperty list int int vertex_indices\nend_header\n"
                  + struct.pack("<9f", 0, 0, 0, 1, 0, 0, 0, 1, 0) + struct.pack("<4i", -1, 0, 1, 2))
    with pytest.raises(ValueError, match="damaged"):
        load_file(str(p))


def test_gcode_arcs_stop_taking_many_lines(monkeypatch):
    arcs = "G1 X10 Y0\n" + "G3 X10.001 Y0 I-50 J0 E1\nG3 X10 Y0 I-50 J0 E1\n" * 10
    full = gcode.parse_gcode_text(arcs).n_segments
    monkeypatch.setattr(gcode, "MAX_ARC_SEGMENTS", 200)
    few = gcode.parse_gcode_text(arcs)
    assert full > 20 * 100 and few.n_segments < 400
    assert few.ends[-1].tolist() == [10, 0, 0]                     # every arc still ends where it should


@pytest.mark.parametrize("ranges, kept", [
    ([(0, 1)], [1, 1, 0, 0]), ([(1, 1), (3, 99)], [0, 1, 0, 1]), ([(-5, 0)], [1, 0, 0, 0]),
    ([(0, 2), (1, 3)], [1, 1, 1, 1]), ([(3, 1), (9, 12)], [0, 0, 0, 0]), ([], [0, 0, 0, 0]),
])
def test_triangle_ranges_of_a_slicer_project(ranges, kept):
    assert mesh._in_ranges(ranges, 4).tolist() == [bool(k) for k in kept]


# ------------------------------------------------------------------ temporary files
def test_replacing_writes_all_or_nothing(tmp_path):
    p = tmp_path / "x.stl"
    p.write_bytes(b"old")
    with pytest.raises(RuntimeError):
        with safefile.replacing(str(p)) as f:
            f.write(b"half")
            raise RuntimeError
    assert p.read_bytes() == b"old" and os.listdir(tmp_path) == ["x.stl"]
    with safefile.replacing(str(p)) as f:
        f.write(b"new")
    assert p.read_bytes() == b"new" and os.listdir(tmp_path) == ["x.stl"]


@pytest.mark.skipif(sys.platform == "win32", reason="making a link needs special rights on Windows")
def test_a_link_with_the_old_temporary_name_is_not_followed(tmp_path):
    victim = tmp_path / "victim.txt"
    victim.write_text("precious")
    out, settings = tmp_path / "model.stl", tmp_path / "settings.json"
    os.symlink(victim, f"{out}.part")
    os.symlink(victim, f"{settings}.tmp")
    mesh.write_binary_stl([], str(out))
    Settings(str(settings)).set("theme", "dark")
    assert victim.read_text() == "precious"
    assert out.stat().st_size == 84 and json.loads(settings.read_text())["theme"] == "dark"


@pytest.mark.skipif(sys.platform == "win32", reason="Windows keeps AppData private by itself")
def test_who_may_read_the_files(tmp_path):
    old = os.umask(0o022)
    try:
        with safefile.replacing(str(tmp_path / "export.stl")):
            pass
        with safefile.replacing(str(tmp_path / "own.json"), private=True):
            pass
        (tmp_path / "cache").mkdir(mode=0o755)                     # made by an older version
        safefile.private_folder(str(tmp_path / "cache"))
    finally:
        os.umask(old)
    mode = lambda n: (tmp_path / n).stat().st_mode & 0o777
    assert (mode("export.stl"), mode("own.json"), mode("cache")) == (0o644, 0o600, 0o700)
