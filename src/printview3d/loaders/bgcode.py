"""Binary G-code (.bgcode), which PrusaSlicer writes for Prusa's newer printers.

The same G-code as in a text file, packed small: a header, then blocks with the settings, the
preview pictures and the moves. Written from Prusa's description of the format
(https://github.com/prusa3d/libbgcode/blob/main/doc/specifications.md) and those of the two
packing methods in it: heatshrink (repeated text) and MeatPack (two characters in one byte).

read_text() turns a file into the text G-code that gcode.py reads.
"""

from __future__ import annotations

import io
import re
import struct
import zlib
from typing import BinaryIO, Callable, Iterator, NamedTuple, Optional

from .zipsafe import MAX_FILE_BYTES

MAGIC = b"GCDE"
_DAMAGED = "This binary G-code file is damaged or incomplete."
_TOO_BIG = ("This binary G-code file unpacks to far more data than G-code normally does. "
            "It was not opened, to protect your computer.")

MAX_BLOCK_BYTES = 64 * 1024 ** 2         # one block, packed or unpacked; PrusaSlicer writes 64 KB of G-code in one
MAX_HEAD_BYTES = 16 * 1024 ** 2          # read at most while looking for the pictures
MAX_PIXELS = 4 * 1024 ** 2               # QOI pictures: the printers' screens are far smaller

# Block types
_FILE_META, _GCODE, _SLICER_META, _PRINTER_META, _PRINT_META, _THUMBNAIL = range(6)
_META = (_FILE_META, _SLICER_META, _PRINTER_META, _PRINT_META)
_PNG, _JPG, _QOI = range(3)              # picture formats
_HEATSHRINK = {2: (11, 4), 3: (12, 4)}   # compression -> (window bits, lookahead bits)


class _Block(NamedTuple):
    type: int
    compression: int
    size: int                            # unpacked
    params: tuple[int, ...]
    data: bytes                          # as stored


def is_binary(head: bytes) -> bool:
    """Whether a file that starts with these bytes is binary G-code, whatever its name ends in."""
    return head[:4] == MAGIC


# --------------------------------------------------------------------------
# Blocks
# --------------------------------------------------------------------------
def _exactly(f: BinaryIO, n: int) -> bytes:
    data = f.read(n)
    if len(data) != n:
        raise ValueError(_DAMAGED)
    return data


def _blocks(f: BinaryIO) -> Iterator[_Block]:
    """The blocks of a file one by one, each checked against its checksum."""
    head = _exactly(f, 10)
    version, checksum = struct.unpack_from("<IH", head, 4)
    if not is_binary(head):
        raise ValueError(_DAMAGED)
    if version != 1 or checksum > 1:
        raise ValueError("This binary G-code file uses a newer version of the format, "
                         "which PrintView3D cannot read yet.")
    while start := f.read(8):
        if len(start) != 8:
            raise ValueError(_DAMAGED)
        kind, compression, size = struct.unpack("<HHI", start)
        if compression:
            start += _exactly(f, 4)
            stored = struct.unpack_from("<I", start, 8)[0]
        else:
            stored = size
        if max(size, stored) > MAX_BLOCK_BYTES:
            raise ValueError(_TOO_BIG)
        params = _exactly(f, 6 if kind == _THUMBNAIL else 2)
        data = _exactly(f, stored)
        if checksum:
            crc = struct.unpack("<I", _exactly(f, 4))[0]
            if zlib.crc32(data, zlib.crc32(start + params)) != crc:
                raise ValueError(_DAMAGED)
        yield _Block(kind, compression, size, struct.unpack(f"<{len(params) // 2}H", params), data)


def _unpack(b: _Block) -> bytes:
    if b.compression == 0:
        return b.data
    if b.compression == 1:
        try:
            out = zlib.decompressobj().decompress(b.data, b.size + 1)      # never more than it declares
        except zlib.error:
            raise ValueError(_DAMAGED) from None
    elif b.compression in _HEATSHRINK:
        out = heatshrink(b.data, b.size, *_HEATSHRINK[b.compression])
    else:
        raise ValueError("This binary G-code file is packed in a way PrintView3D cannot read yet.")
    if len(out) != b.size:
        raise ValueError(_DAMAGED)
    return out


def heatshrink(data: bytes, size: int, window: int, lookahead: int) -> bytes:
    """Unpack heatshrink data into (at most) `size` bytes.

    A stream of bits: 1 and a byte, or 0, a distance back and a length to copy from there."""
    out = bytearray(1 << window)                     # what may be copied before anything was written: zeros
    end = len(out) + size
    data_bits = len(data) * 8
    data += b"\0\0\0"                                # so that three bytes can always be taken
    copy_bits = 1 + window + lookahead               # at most 17: with the 7 bits before it, three bytes
    copy_shift, copy_mask = 24 - copy_bits, (1 << copy_bits - 1) - 1
    length_mask = (1 << lookahead) - 1
    pos = 0
    while len(out) < end:
        i = pos >> 3
        bits = ((data[i] << 16 | data[i + 1] << 8 | data[i + 2]) << (pos & 7)) & 0xFFFFFF
        if bits & 0x800000:
            pos += 9
            if pos > data_bits:
                break
            out.append(bits >> 15 & 0xFF)
        else:
            pos += copy_bits
            if pos > data_bits:
                break
            bits = bits >> copy_shift & copy_mask
            back, n = (bits >> lookahead) + 1, (bits & length_mask) + 1
            start = len(out) - back
            if n <= back:
                out += out[start:start + n]
            else:                                    # runs into what it writes: the piece repeats
                out += (out[start:] * (n // back + 1))[:n]
    return bytes(out[1 << window:end])


# --------------------------------------------------------------------------
# MeatPack
# --------------------------------------------------------------------------
_CHARS = b"0123456789. \nGX"             # what half a byte stands for; 15 = a whole byte follows
_CHARS_NO_SPACES = b"0123456789.E\nGX"
_ON, _OFF, _RESET, _NO_SPACES, _SPACES = 0xFB, 0xFA, 0xF9, 0xF7, 0xF6


def _pairs(chars: bytes) -> list[Optional[bytes]]:
    """For every byte the two characters it stands for, or None when whole bytes follow."""
    return [bytes((chars[b & 15], chars[b >> 4])) if b & 15 != 15 and b >> 4 != 15 else None for b in range(256)]


_TABLES = ((_CHARS, _pairs(_CHARS)), (_CHARS_NO_SPACES, _pairs(_CHARS_NO_SPACES)))
_WORD = re.compile(rb"(?<=[^ \n])(?=[A-Z])")


def meatpack(data: bytes) -> bytes:
    """Unpack MeatPack data. Without spaces in it, G commands get them back ("G1X5Y2" -> "G1 X5 Y2")."""
    out = bytearray()
    chars, pairs = _TABLES[0]
    packed = no_spaces = False
    i, n = 0, len(data)
    try:
        while i < n:
            b = data[i]
            i += 1
            if b == 0xFF and i < n and data[i] == 0xFF:              # FF FF: a command
                command = data[i + 1]
                i += 2
                if command == _ON:
                    packed = True
                elif command == _OFF:
                    packed = False
                elif command == _RESET:
                    packed = False
                    chars, pairs = _TABLES[0]
                elif command in (_NO_SPACES, _SPACES):
                    chars, pairs = _TABLES[command == _NO_SPACES]
                    no_spaces |= command == _NO_SPACES
                continue
            if not packed:
                out.append(b)
                continue
            pair = pairs[b]
            if pair is not None:
                out += pair
                continue
            for half in (b & 15, b >> 4):
                if half == 15:
                    out.append(data[i])
                    i += 1
                else:
                    out.append(chars[half])
    except IndexError:
        raise ValueError(_DAMAGED) from None
    text = bytes(out)
    if no_spaces:
        text = b"\n".join([_spaced(line) if line[:1] == b"G" else line for line in text.split(b"\n")])
    return text


def _spaced(line: bytes) -> bytes:
    code, comment, rest = line.partition(b";")
    return _WORD.sub(b" ", code) + comment + rest


# --------------------------------------------------------------------------
# Pictures
# --------------------------------------------------------------------------
def _picture(b: _Block) -> Optional[bytes]:
    """A preview picture as PNG or JPEG; None when it is something else."""
    try:
        data = _unpack(b)
        if b.params[0] == _QOI:
            return qoi_to_png(data)
    except ValueError:
        return None                                  # a bad picture doesn't stop the file from opening
    return data if data[:8] == b"\x89PNG\r\n\x1a\n" or data[:3] == b"\xff\xd8\xff" else None


def qoi_to_png(data: bytes) -> bytes:
    """A QOI picture (https://qoiformat.org, what the printers' screens use) as PNG."""
    if len(data) < 14 or data[:4] != b"qoif":
        raise ValueError("not a QOI picture")
    width, height = struct.unpack_from(">II", data, 4)
    n = width * height
    if not 0 < n <= MAX_PIXELS:
        raise ValueError("unusual QOI size")
    seen = [b"\0\0\0\0"] * 64
    r = g = b = 0
    a = 255
    px = bytes((r, g, b, a))
    out = bytearray()
    i = 14
    size = n * 4
    try:
        while len(out) < size:
            c = data[i]
            i += 1
            if c >= 0xFE:                            # the colour written out, with or without its opacity
                r, g, b = data[i], data[i + 1], data[i + 2]
                i += 3
                if c == 0xFF:
                    a = data[i]
                    i += 1
            elif c >= 0xC0:                          # the same colour again, 1 .. 62 times
                out += px * ((c & 63) + 1)
                continue
            elif c >= 0x80:                          # a small step from the last colour
                d = data[i]
                i += 1
                dg = (c & 63) - 32
                r = (r + dg + (d >> 4) - 8) & 255
                g = (g + dg) & 255
                b = (b + dg + (d & 15) - 8) & 255
            elif c >= 0x40:                          # a tiny step
                r = (r + (c >> 4 & 3) - 2) & 255
                g = (g + (c >> 2 & 3) - 2) & 255
                b = (b + (c & 3) - 2) & 255
            else:                                    # a colour seen before
                r, g, b, a = seen[c]
            px = bytes((r, g, b, a))
            seen[(r * 3 + g * 5 + b * 7 + a * 11) % 64] = px
            out += px
    except IndexError:
        raise ValueError("incomplete QOI picture") from None

    def chunk(kind: bytes, body: bytes) -> bytes:
        return struct.pack(">I", len(body)) + kind + body + struct.pack(">I", zlib.crc32(kind + body))

    rows = b"".join(b"\0" + out[y * width * 4:(y + 1) * width * 4] for y in range(height))
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 6, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(rows)) + chunk(b"IEND", b""))


def _largest(pictures: list[_Block]) -> Optional[bytes]:
    for b in sorted(pictures, key=lambda b: b.params[1] * b.params[2], reverse=True):
        if picture := _picture(b):
            return picture
    return None


def thumbnail(f: BinaryIO) -> Optional[bytes]:
    """The largest preview picture, without reading the moves (the pictures come before them)."""
    pictures = []
    try:
        for b in _blocks(f):
            if b.type == _GCODE or f.tell() > MAX_HEAD_BYTES:
                break
            if b.type == _THUMBNAIL:
                pictures.append(b)
    except ValueError:
        pass                                         # only the first part of a file (inside a ZIP): what is there
    return _largest(pictures)


# --------------------------------------------------------------------------
# The whole file
# --------------------------------------------------------------------------
def _comments(ini: bytes) -> list[str]:
    """Settings ("key=value" lines) as the comments PrusaSlicer writes in a text file."""
    out = []
    for line in ini.decode("utf-8", errors="replace").splitlines():
        key, eq, value = line.partition("=")
        if eq:
            out.append(f"; generated by {value.strip()}" if key.strip() == "Producer"
                       else f"; {key.strip()} = {value.strip()}")
    return out


def read_text(data: bytes, progress: Optional[Callable[[float], None]] = None) -> tuple[str, Optional[bytes]]:
    """(the file as text G-code, its preview picture or None)."""
    notes: list[str] = []
    code: list[bytes] = []
    pictures: list[_Block] = []
    total = 0
    f = io.BytesIO(data)
    for b in _blocks(f):
        if b.type == _THUMBNAIL:
            pictures.append(b)
        elif b.type == _GCODE:
            if b.params[0] > 2:
                raise ValueError("This binary G-code file is packed in a way PrintView3D cannot read yet.")
            part = _unpack(b)
            code.append(meatpack(part) if b.params[0] else part)
            total += len(code[-1])
        elif b.type in _META:
            part = _unpack(b)
            total += len(part)
            notes += _comments(part)
        if total > MAX_FILE_BYTES:
            raise ValueError(_TOO_BIG)
        if progress:
            progress(f.tell() / len(data))
    text = "\n".join(notes) + "\n" + b"".join(code).decode("utf-8", errors="replace")
    return text, _largest(pictures)
