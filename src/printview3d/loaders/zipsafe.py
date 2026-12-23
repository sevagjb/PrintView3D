"""Reading parts of ZIP-based files (3MF, FreeCAD) with size limits.

3MF and FreeCAD files are ZIPs. A crafted file can hold a tiny packed part that unpacks to
gigabytes (a "ZIP bomb") and fill the memory. Three things prevent that:
  * the size a part declares, and how much it grows, are checked before reading it;
  * parts are unpacked in small steps, because the declared size can be a lie: Python's
    zipfile gives back no more than that size, but z.read() first unpacks all there is;
  * SafeZip counts what was read from one file, so many parts just below the limit don't add up.
archive.py uses the same limits for ZIP downloads.
"""

from __future__ import annotations

import zipfile
from typing import Iterator

MAX_FILE_BYTES = 1024 ** 3           # one part (a 3MF model this big has some 10 million triangles)
MAX_OPEN_BYTES = 2 * 1024 ** 3       # all parts read while one file is open
MAX_SMALL_BYTES = 64 * 1024 ** 2     # pictures, settings, FreeCAD's document XML
MAX_RATIO = 400                      # unpacked / packed size; plain mesh data rarely passes 20
RATIO_CHECK_FROM = 1024 ** 2         # from this size on; smaller parts can't do harm one by one

_STEP = 1024 ** 2                    # unpacked at a time


class SafeZip(zipfile.ZipFile):
    """A ZIP file opened for reading that remembers how much was unpacked from it."""
    unpacked = 0


def too_big(info: zipfile.ZipInfo, limit: int = MAX_FILE_BYTES) -> bool:
    """True when a part is larger than `limit` or grows suspiciously much when unpacked."""
    return info.file_size > limit or grows_too_much(info)


def grows_too_much(info: zipfile.ZipInfo) -> bool:
    return info.file_size >= RATIO_CHECK_FROM and info.file_size > MAX_RATIO * info.compress_size


def chunks(z: zipfile.ZipFile, info: zipfile.ZipInfo) -> Iterator[bytes]:
    """The unpacked data of a part, a little at a time, never more than it declares.

    With "deflate", which nearly every ZIP uses, Python unpacks only as much as is asked for. With
    the rarer methods it unpacks everything in the packed bytes it took, at least 4 KB of them, so
    there no more than that is taken at once (4 KB can still become some 100 MB, but not 100 GB)."""
    step = _STEP if info.compress_type in (zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED) else 4096
    with z.open(info) as f:
        while chunk := f.read(step):
            yield chunk


def head(z: zipfile.ZipFile, info: zipfile.ZipInfo, limit: int) -> bytes:
    """The first `limit` bytes of a part (or all of it, when it is shorter)."""
    out, size = [], 0
    for chunk in chunks(z, info):
        out.append(chunk)
        size += len(chunk)
        if size >= limit:
            break
    return b"".join(out)[:limit]


def read(z: SafeZip, name: str, limit: int = MAX_FILE_BYTES) -> bytes:
    """z.read(name), refused with ValueError when the part is too large (KeyError if missing)."""
    info = z.getinfo(name)
    if too_big(info, limit) or z.unpacked + info.file_size > MAX_OPEN_BYTES:
        raise ValueError("This file contains a part that unpacks to far more data than a 3D file "
                         "normally does. It was not opened, to protect your computer.")
    z.unpacked += info.file_size
    return b"".join(chunks(z, info))
