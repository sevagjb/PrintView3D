"""Small files made to keep the preview helpers of Windows Explorer and Mac Finder busy.

Each took minutes or hours before the limits in thumbcore.cpp and ThreeMF.swift. Used by
test_thumbcore.py, and by the Mac build:   python tests/harmful_previews.py <folder>
"""

import os
import struct
import sys
import zlib

RELS = (b'<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship '
        b'Target="/3D/m.model" Id="r" Type="http://schemas.microsoft.com/3dmanufacturing/2013/01/3dmodel"/>'
        b'</Relationships>')
NS = b'xmlns="http://schemas.microsoft.com/3dmanufacturing/core/2015/02" ' \
     b'xmlns:p="http://schemas.microsoft.com/3dmanufacturing/production/2015/06"'


def shared_zip(path, files) -> str:
    """A zip of (names, data): all the names of one entry share the same packed data."""
    out, directory, count, done = bytearray(), bytearray(), 0, {}
    for names, data in files:
        if data not in done:
            c = zlib.compressobj(9, zlib.DEFLATED, -15)
            done[data] = c.compress(data) + c.flush()
        packed = done[data]
        at = len(out)
        sizes = struct.pack("<III", zlib.crc32(data), len(packed), len(data))
        out += b"PK\3\4" + struct.pack("<HHHHH", 20, 0, 8, 0, 0) + sizes + struct.pack("<HH", len(names[0]), 0)
        out += names[0].encode() + packed
        for name in names:
            n = name.encode()
            directory += (b"PK\1\2" + struct.pack("<HHHHHH", 20, 20, 0, 8, 0, 0) + sizes
                          + struct.pack("<HHHHHII", len(n), 0, 0, 0, 0, 0, at) + n)
            count += 1
    end = b"PK\5\6" + struct.pack("<HHHHIIH", 0, 0, count, count, len(directory), len(out), 0)
    with open(path, "wb") as f:
        f.write(out + directory + end)
    return str(path)


def model(resources: bytes, build: bytes) -> bytes:
    return b"<model unit=\"millimeter\" " + NS + b"><resources>" + resources + b"</resources><build>" + build + b"</build></model>"


def false_pictures(path) -> str:
    """40,000 names of "pictures", all the same 20 MB of nothing."""
    return shared_zip(path, [([f"Metadata/{i}.png" for i in range(40000)], b"\0" * (20 * 1024 ** 2))])


def many_false_pictures(path) -> str:
    """The same without sharing: 300 pictures of 20 MB, each with its own data."""
    nothing = b"\0" * (20 * 1024 ** 2)
    return shared_zip(path, [([f"Metadata/{i}.png"], nothing) for i in range(300)])


def missing_parts(path) -> str:
    """Places 150,000 objects from model files that are not there, in a zip with a long list of names."""
    comps = b"".join(b'<component p:path="/3D/%d.model" objectid="1"/>' % i for i in range(150000))
    return shared_zip(path, [(["_rels/.rels"], RELS), ([f"x/{i}" for i in range(45000)], b""),
                             (["3D/m.model"], model(b'<object id="1"><components>' + comps + b"</components></object>",
                                                    b'<item objectid="1"/>'))])


def bad_triangles(path) -> str:
    """200,000 triangles that use corners that don't exist, placed 100,000 times."""
    mesh = (b'<object id="1"><mesh><vertices/><triangles>' + b'<triangle v1="7" v2="8" v3="9"/>' * 200000
            + b"</triangles></mesh></object>")
    return shared_zip(path, [(["_rels/.rels"], RELS), (["3D/m.model"], model(mesh, b'<item objectid="1"/>' * 100000))])


def itself(path) -> str:
    """An object that contains itself 50,000 times, placed 100,000 times."""
    obj = b'<object id="1"><components>' + b'<component objectid="1"/>' * 50000 + b"</components></object>"
    return shared_zip(path, [(["_rels/.rels"], RELS), (["3D/m.model"], model(obj, b'<item objectid="1"/>' * 100000))])


def shared_parts(path) -> str:
    """3,000 model files that are all the same 20 MB of points without triangles."""
    names = [f"3D/{i}.model" for i in range(3000)]
    comps = b"".join(b'<component p:path="/%s" objectid="1"/>' % n.encode() for n in names)
    points = model(b'<object id="1"><mesh><vertices>' + b"<vertex/>" * (20 * 1024 ** 2 // 9) + b"</vertices></mesh></object>", b"")
    return shared_zip(path, [(["_rels/.rels"], RELS), (names, points),
                             (["3D/m.model"], model(b'<object id="1"><components>' + comps + b"</components></object>",
                                                    b'<item objectid="1"/>'))])


def huge_picture(path) -> str:
    """A 3MF whose saved picture is a valid PNG of 60,000 x 60,000 pixels."""
    def chunk(kind, data):
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))
    n = 60000
    c = zlib.compressobj(9)
    row = b"\0" * (1 + n // 8)                                   # one bit per pixel
    data = b"".join(c.compress(row) for _ in range(n)) + c.flush()
    png = (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", n, n, 1, 0, 0, 0, 0))
           + chunk(b"IDAT", data) + chunk(b"IEND", b""))
    return shared_zip(path, [(["Metadata/plate_1.png"], png)])


ALL = (false_pictures, many_false_pictures, missing_parts, bad_triangles, itself, shared_parts, huge_picture)

if __name__ == "__main__":
    os.makedirs(sys.argv[1], exist_ok=True)
    for make in ALL:
        print(make(os.path.join(sys.argv[1], make.__name__ + ".3mf")))
