"""Binary G-code (.bgcode). The files are made here, packed the way PrusaSlicer packs them."""

import io
import os
import struct
import sys
import zipfile
import zlib

import numpy as np
import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "src"))

from printview3d.loaders import bgcode, load_file, read_thumbnail  # noqa: E402

GCODE = os.path.join(HERE, "data", "cylinder.gcode")
PNG = b"\x89PNG\r\n\x1a\n" + b"picture"


# ------------------------------------------------------------------ packing
class Bits:
    def __init__(self):
        self.text = []

    def add(self, value, n):
        self.text.append(format(value, f"0{n}b"))

    def bytes(self):
        t = "".join(self.text)
        t += "0" * (-len(t) % 8)
        return int(t, 2).to_bytes(len(t) // 8, "big") if t else b""


def pack_heatshrink(data, window=12, lookahead=4):
    out, i, last = Bits(), 0, {}
    while i < len(data):
        n, at = 0, last.get(data[i:i + 3], -1)
        if at >= 0 and i - at <= 1 << window:
            while n < 1 << lookahead and i + n < len(data) and data[at + n] == data[i + n]:
                n += 1
        if n >= 3:
            out.add(0, 1)
            out.add(i - at - 1, window)
            out.add(n - 1, lookahead)
        else:
            n = 1
            out.add(1, 1)
            out.add(data[i], 8)
        for k in range(i, i + n):
            last[data[k:k + 3]] = k
        i += n
    return out.bytes()


def pack_meatpack(text, no_spaces=False):
    chars = b"0123456789.E\nGX" if no_spaces else b"0123456789. \nGX"
    if no_spaces:
        text = b"\n".join(ln.replace(b" ", b"") if ln[:1] == b"G" else ln for ln in text.split(b"\n"))
    out = bytearray(b"\xff\xff\xfb" + (b"\xff\xff\xf7" if no_spaces else b""))
    if len(text) % 2:
        text += b"\n"
    for a, b in zip(text[::2], text[1::2]):
        lo, hi = chars.find(a), chars.find(b)
        out.append((lo if lo >= 0 else 15) | (hi if hi >= 0 else 15) << 4)
        out += bytes([a] if lo < 0 else []) + bytes([b] if hi < 0 else [])
    return bytes(out)


def block(kind, data, params=(0,), compression=0, checksum=True, size=None):
    stored = {0: lambda d: d, 1: zlib.compress, 2: lambda d: pack_heatshrink(d, 11),
              3: pack_heatshrink}[compression](data)
    b = struct.pack("<HHI", kind, compression, len(data) if size is None else size)
    if compression:
        b += struct.pack("<I", len(stored))
    b += struct.pack(f"<{len(params)}H", *params) + stored
    return b + struct.pack("<I", zlib.crc32(b)) if checksum else b


def header(checksum=1, version=1):
    return b"GCDE" + struct.pack("<IH", version, checksum)


def qoi(width, height, body):
    return b"qoif" + struct.pack(">IIBB", width, height, 4, 0) + body + b"\0" * 7 + b"\x01"


def make(text, compression=3, encoding=2, checksum=True, pictures=()):
    out = header(int(checksum))
    out += block(0, b"Producer=PrusaSlicer 2.9.0\n", checksum=checksum)
    out += block(3, b"printer_model=MK4S\nfilament_type=PLA\n", checksum=checksum)
    for fmt, w, h, data in pictures:
        out += block(5, data, (fmt, w, h), checksum=checksum)
    out += block(4, b"filament used [g]=3.01\nestimated printing time (normal mode)=32m 6s\n",
                 compression=1, checksum=checksum)
    out += block(2, b"bed_shape=0x0,250x0,250x210,0x210\nlayer_height=0.2\n", compression=1, checksum=checksum)
    for i in range(0, len(text), 50000):
        part = text[i:i + 50000]
        if encoding:
            part = pack_meatpack(part, no_spaces=encoding == 2)
        out += block(1, part, (encoding,), compression, checksum)
    return out


@pytest.fixture(scope="module")
def text():
    with open(GCODE, "rb") as f:
        return f.read().replace(b"\r\n", b"\n")


def write(tmp_path, data, name="part.bgcode"):
    p = tmp_path / name
    p.write_bytes(data)
    return str(p)


# ------------------------------------------------------------------ reading
@pytest.mark.parametrize("compression,encoding,checksum",
                         [(0, 0, True), (1, 0, False), (2, 1, True), (3, 2, True)])
def test_same_toolpaths_as_the_text_file(tmp_path, text, compression, encoding, checksum):
    # An even number of characters in each block, so no line break is added inside a line.
    a = load_file(GCODE)
    b = load_file(write(tmp_path, make(text, compression, encoding, checksum)))
    assert a.n_segments == b.n_segments > 1000
    for what in ("starts", "ends", "types", "layers", "layer_z"):
        assert np.array_equal(getattr(a, what), getattr(b, what)), what


def test_print_information(tmp_path, text):
    g = load_file(write(tmp_path, make(text)))
    assert g.meta["Slicer"] == "PrusaSlicer 2.9.0"
    assert g.meta["Printer"] == "MK4S"
    assert g.meta["Print time"] == "32m 6s"
    assert g.meta["Filament (g)"] == "3.01"
    assert g.bed == (0, 250, 0, 210)


def test_recognised_by_its_content_too(tmp_path, text):
    assert load_file(write(tmp_path, make(text), "part.gcode")).n_layers == load_file(GCODE).n_layers


def test_spaces_come_back_only_in_g_commands():
    lines = b"G1 X10.5 Y-2 E.3 F1800 ; Move to X1\nM117 Hello World\n;TYPE:External perimeter\nG92 E0\n"
    assert bgcode.meatpack(pack_meatpack(lines, no_spaces=True)).rstrip(b"\n") == \
        lines.replace(b" ; Move to X1", b";MovetoX1").rstrip(b"\n")


def test_heatshrink_repeats_run_into_themselves():
    data = b"ab" * 500 + b"x" + b"\0" * 300 + bytes(range(256))
    for window in (11, 12):
        assert bgcode.heatshrink(pack_heatshrink(data, window), len(data), window, 4) == data


# ------------------------------------------------------------------ pictures
def test_largest_picture(tmp_path, text):
    p = write(tmp_path, make(text, pictures=[(0, 16, 16, PNG + b"small"), (0, 220, 124, PNG + b"large")]))
    assert read_thumbnail(p) == load_file(p).thumbnail == PNG + b"large"
    with zipfile.ZipFile(tmp_path / "a.zip", "w") as z:
        z.write(p, "part.bgcode")
    assert read_thumbnail(str(tmp_path / "a.zip")) == PNG + b"large"


def _png_pixels(png):
    w, h = struct.unpack_from(">II", png, 16)
    i = png.index(b"IDAT")
    raw = zlib.decompress(png[i + 4:i + 4 + struct.unpack(">I", png[i - 4:i])[0]])
    return [tuple(raw[y * (w * 4 + 1) + 1 + x * 4:][:4]) for y in range(h) for x in range(w)]


def test_qoi_picture_becomes_png(tmp_path, text):
    # Every kind of QOI code: RGB, tiny step, small step, run, RGBA, a colour seen before.
    first = (10 * 3 + 20 * 5 + 30 * 7 + 255 * 11) % 64
    body = (b"\xfe\x0a\x14\x1e" + bytes([0x40 | 3 << 4 | 2 << 2 | 1]) + bytes([0x80 | 42, 0x9 << 4 | 7])
            + bytes([0xC0 | 1]) + b"\xff\x01\x02\x03\x80" + bytes([first]) + bytes([0xC0]))
    picture = read_thumbnail(write(tmp_path, make(text, pictures=[(2, 4, 2, qoi(4, 2, body))])))
    assert _png_pixels(picture) == [(10, 20, 30, 255), (11, 20, 29, 255), (22, 30, 38, 255), (22, 30, 38, 255),
                                    (22, 30, 38, 255), (1, 2, 3, 128), (10, 20, 30, 255), (10, 20, 30, 255)]


def test_bad_pictures_do_not_stop_the_file(tmp_path, text):
    bad = [(2, 900, 900, qoi(60000, 60000, b"")), (2, 800, 800, b"qoif"), (0, 700, 700, b"no picture"),
           (0, 16, 16, PNG)]
    assert load_file(write(tmp_path, make(text, pictures=bad))).thumbnail == PNG


# ------------------------------------------------------------------ damaged and harmful files
def test_damaged_files(tmp_path, text):
    good = make(text)
    flipped = bytearray(good)
    flipped[len(good) // 2] ^= 1
    for data in (good[:-10], good[:7], bytes(flipped)):
        with pytest.raises(ValueError, match="damaged"):
            load_file(write(tmp_path, data))
    with pytest.raises(ValueError, match="newer version"):
        load_file(write(tmp_path, header(version=2) + good[10:]))
    with pytest.raises(ValueError, match="damaged"):
        bgcode.meatpack(b"\xff\xff\xfb\x0f")


def test_sizes_that_lie(tmp_path, monkeypatch):
    with pytest.raises(ValueError, match="far more data"):
        load_file(write(tmp_path, header() + struct.pack("<HHIIH", 1, 1, 0xFFFFFFFF, 20, 0)))
    # A block that unpacks to more, or less, than it says.
    for size in (100, 10_000_000):
        with pytest.raises(ValueError, match="damaged"):
            load_file(write(tmp_path, header() + block(1, b"G1 X1\n" * 100_000, compression=1, size=size)))
    # Many blocks just below the limit.
    monkeypatch.setattr(bgcode, "MAX_FILE_BYTES", 1_000_000)
    many = block(1, b"G1 X1\n" * 100_000, compression=1)
    with pytest.raises(ValueError, match="far more data"):
        bgcode.read_text(header() + many * 3)


def test_pictures_are_looked_for_in_the_first_part_only(monkeypatch):
    monkeypatch.setattr(bgcode, "MAX_HEAD_BYTES", 1000)
    f = io.BytesIO(header() + block(5, PNG, (0, 16, 16)) + block(2, b"a=b\n" * 100) * 50)
    assert bgcode.thumbnail(f) == PNG
    assert f.tell() < 2000
