"""The C++ code behind the previews in Windows Explorer and Mac Finder (packaging/windows/thumbnails),
built with this computer's compiler. The Windows and Mac parts around it are tested by their builds."""

import os
import shutil
import subprocess
import sys

import pytest

import harmful_previews as harmful

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CORE = os.path.join(ROOT, "packaging", "windows", "thumbnails")
CC, CXX = shutil.which("cc") or shutil.which("gcc"), shutil.which("c++") or shutil.which("g++")

pytestmark = pytest.mark.skipif(sys.platform == "win32" or not (CC and CXX), reason="needs a C++ compiler like GCC or Clang")

PNG = b"\x89PNG\r\n\x1a\n" + b"picture"


@pytest.fixture(scope="module")
def thumb(tmp_path_factory):
    d = tmp_path_factory.mktemp("core")
    subprocess.run([CC, "-O2", "-c", os.path.join(CORE, "tinf", "tinflate.c"), "-o", d / "tinflate.o"], check=True)
    subprocess.run([CXX, "-O2", "-std=c++17", "-Wall", "-Wextra", "-Werror", f"-I{CORE}", os.path.join(CORE, "core_test.cpp"),
                    os.path.join(CORE, "thumbcore.cpp"), d / "tinflate.o", "-o", d / "core_test"], check=True)

    def run(path, timeout=20):
        out = d / "out"
        r = subprocess.run([d / "core_test", str(path), out], capture_output=True, timeout=timeout)
        assert r.returncode in (0, 1), r                         # not a crash
        return out.read_bytes() if r.returncode == 0 else None
    return run


@pytest.mark.parametrize("name", ["demo_plate.3mf", "demo_bracket.FCStd", "demo_vase.gcode", "demo_vase.stl"])
def test_ordinary_files_have_a_thumbnail(thumb, name):
    assert thumb(os.path.join(ROOT, "examples", name))


@pytest.mark.parametrize("make", [harmful.false_pictures, harmful.many_false_pictures])
def test_a_zip_full_of_false_pictures_ends_soon(thumb, tmp_path, make):
    assert thumb(make(tmp_path / "x.3mf")) is None


def test_a_real_picture_after_a_broken_one_is_found(thumb, tmp_path):
    f = harmful.shared_zip(tmp_path / "x.3mf", [(["Metadata/plate_1.png", "Metadata/top_1.png"], b"no picture"),
                                                (["Metadata/a.txt"], b"text"), (["Metadata/other.png"], PNG)])
    assert thumb(f) == PNG


def test_a_picture_that_is_too_large_does_not_hide_the_next_one(thumb, tmp_path):
    f = harmful.shared_zip(tmp_path / "x.3mf", [(["Metadata/plate_1.png"], b"\0" * (21 * 1024 ** 2)),
                                                (["Metadata/thumbnail.png"], PNG)])
    assert thumb(f) == PNG


def test_the_largest_gcode_picture_wins_and_absurd_sizes_are_harmless(thumb, tmp_path):
    import base64

    def block(size, data):
        return f"; thumbnail begin {size} 10\n; {base64.b64encode(data).decode()}\n; thumbnail end\n"
    big = PNG + b"big"
    p = tmp_path / "x.gcode"
    p.write_text(block("32x32", PNG) + block("300x300", big) + block("-99999999999999x5", PNG) + "G28\n")
    assert thumb(p) == big
    p.write_text(block("99999999999x99999999999", big) + block("32x32", PNG) + "G28\n")
    assert thumb(p) == big


def test_the_file_maker_makes_valid_zips(tmp_path):
    import zipfile
    f = harmful.shared_zip(tmp_path / "x.zip", [(["a", "b"], b"hello"), (["c"], b"x" * 1000)])
    with zipfile.ZipFile(f) as z:
        assert z.namelist() == ["a", "b", "c"] and z.read("c") == b"x" * 1000


def test_damaged_copies_make_no_mistakes(tmp_path):
    """Thousands of damaged files, with the compiler's checks on: they stop at any use of memory
    that is not the program's own, and at any calculation that has no defined result."""
    check = ["-O1", "-g", "-fsanitize=address,undefined", "-fno-sanitize-recover=all"]
    out = str(tmp_path / "core_check")
    (tmp_path / "empty.cpp").write_text("int main() { return 0; }")
    if subprocess.run([CXX, *check, tmp_path / "empty.cpp", "-o", out], capture_output=True).returncode:
        pytest.skip("this compiler has no such checks")
    c = subprocess.run([CC, *check, "-c", os.path.join(CORE, "tinf", "tinflate.c"), "-o", tmp_path / "t.o"], check=True)
    c = subprocess.run([CXX, *check, "-std=c++17", f"-I{CORE}", os.path.join(CORE, "core_test.cpp"),
                        os.path.join(CORE, "thumbcore.cpp"), tmp_path / "t.o", "-o", out], capture_output=True, text=True)
    assert c.returncode == 0, c.stderr
    data = [os.path.join(ROOT, "tests", "data", n) for n in ("two_parts.3mf", "cube_ascii.stl", "cube_binary.stl")]
    small = tmp_path / "x.gcode"
    small.write_bytes(b"; thumbnail begin 9x9 8\n; iVBORw0KGgo=\n; thumbnail end\nG28\nG1 X1 E1\n")
    r = subprocess.run([out, "--damaged", "2000", *data, small, os.path.join(ROOT, "examples", "demo_bracket.FCStd")],
                       capture_output=True, text=True, timeout=300)
    assert r.returncode == 0, r.stderr[-3000:]


def test_triangles_at_no_real_place_are_left_out(thumb, tmp_path):
    import struct

    def stl(name, *triangles):
        p = tmp_path / name
        p.write_bytes(b"x" * 80 + struct.pack("<I", len(triangles))
                      + b"".join(b"\0" * 12 + struct.pack("<9f", *t) + b"\0\0" for t in triangles))
        return thumb(p)
    good, nan = (0, 0, 0, 10, 0, 0, 0, 10, 5), float("nan")
    alone = stl("a.stl", good)
    assert alone
    assert stl("b.stl", (nan, 0, 0, 1, 0, 0, 0, 1, 0), good, (0, 0, 0, float("inf"), 0, 0, 0, 1, 0), (1e20, 0, 0, 1, 0, 0, 0, 1, 0)) == alone
    assert stl("c.stl", (nan,) * 9) is None
