"""How much a 3D file may become in memory.

A small file can ask for a lot of work: one mesh placed a hundred thousand times, an arc command of
ten characters that draws 128 lines, a header that promises a trillion triangles. The limits are far
above real models (a slicer struggles with a tenth of this), and only stop files made to harm.
"""

from __future__ import annotations

import os

MAX_MODEL_BYTES = 2 * 1024 ** 3      # the file itself; most formats are read into memory as a whole
# Formats that can place one mesh many times (3MF, glTF), counted over the whole file:
MAX_PLACED = 200_000                 # placed objects; real projects have a few thousand at most
MAX_TRIANGLES = 50_000_000
MAX_VERTICES = 50_000_000
# A coordinate beyond this (in mm: a light year is 1e19) is a mistake or made to harm, and so are
# "not a number" and infinity. They make sizes meaningless and can crash the 3D engine.
MAX_COORDINATE = 1e15            # the same as kMaxCoord in thumbcore.cpp


def check_file_size(path: str) -> None:
    if os.path.getsize(path) > MAX_MODEL_BYTES:
        raise ValueError(f"This file is larger than {MAX_MODEL_BYTES // 1024 ** 3} GB, too large to open.")


class Placed:
    """Counts what a file places; add() refuses with ValueError once it is too much."""

    def __init__(self, what: str):
        self.what = what
        self.objects = self.vertices = self.triangles = 0

    def add(self, objects: int = 0, vertices: int = 0, triangles: int = 0) -> None:
        self.objects += objects
        self.vertices += vertices
        self.triangles += triangles
        if self.objects > MAX_PLACED:
            many = "objects"
        elif self.vertices > MAX_VERTICES or self.triangles > MAX_TRIANGLES:
            many = "triangles"
        else:
            return
        raise ValueError(f"This {self.what} file places far more {many} than a 3D file normally does. "
                         "It was not opened, to protect your computer.")
