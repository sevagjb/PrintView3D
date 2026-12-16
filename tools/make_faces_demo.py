"""Create examples/demo_ledge.stl: a block with a ledge and rounded edges, for Measure -> Faces.

All its edges along X are rounded, so there is no clean corner to click: the case Faces is made
for (#102). Seen from the front, from above (the Iso view), both tops and both fronts show:
  * the ledge's height: the lower top (z = 14) to the upper top (z = 34): 20 mm;
  * the ledge's depth: the lower front (y = 0) to the upper front (y = 24): 24 mm.

    python tools/make_faces_demo.py

Needs only pyvista (already needed by PrintView3D).
"""

from __future__ import annotations

import math
import os

import numpy as np
import pyvista as pv

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "..", "examples", "demo_ledge.stl")

LENGTH = 80.0                    # along X
R = 4.0                          # radius of the rounded edges
STEPS = 12                       # segments per rounded edge
# The profile (Y, Z), counter-clockwise: the lower front and top, the upper front and top, the back.
PROFILE = [(0.0, 0.0), (0.0, 14.0), (24.0, 14.0), (24.0, 34.0), (50.0, 34.0), (50.0, 0.0)]
ROUND = [False, True, False, True, True, False]     # which corners are rounded (the outer ones)


def _profile() -> np.ndarray:
    pts = []
    n = len(PROFILE)
    for i, (p, rnd) in enumerate(zip(PROFILE, ROUND)):
        if not rnd:
            pts.append(p)
            continue
        a, b, c = np.array(PROFILE[i - 1]), np.array(p), np.array(PROFILE[(i + 1) % n])
        u, v = (a - b) / np.linalg.norm(a - b), (c - b) / np.linalg.norm(c - b)
        s, e = b + u * R, b + v * R                     # where the rounding starts and ends
        centre = b + (u + v) * R                        # 90° corners
        a0 = math.atan2(*(s - centre)[::-1])
        a1 = math.atan2(*(e - centre)[::-1])
        d = (a1 - a0 + math.pi) % (2 * math.pi) - math.pi
        for k in range(STEPS + 1):
            t = a0 + d * k / STEPS
            pts.append(tuple(centre + R * np.array([math.cos(t), math.sin(t)])))
    return np.array(pts)


def build() -> pv.PolyData:
    prof = _profile()
    pts = np.array([(0.0, y, z) for y, z in prof])
    base = pv.PolyData(pts, faces=[len(pts)] + list(range(len(pts))))
    block = base.extrude((LENGTH, 0.0, 0.0), capping=True).triangulate().clean()
    block = block.translate((175.0 - LENGTH / 2, 175.0 - 25.0, 0.0), inplace=False)   # on a 350 mm plate
    return outward(block)


def outward(mesh: pv.PolyData) -> pv.PolyData:
    """Every triangle facing outwards, in the same way. An extrusion's two end caps face the same
    direction, so one of them faces in; vtkPolyDataNormals puts the order of each triangle right
    (consistency) and turns the whole outwards (auto-orient)."""
    m = mesh.compute_normals(cell_normals=True, point_normals=False, consistent_normals=True,
                             auto_orient_normals=True, split_vertices=False)
    return pv.PolyData(np.asarray(m.points), faces=m.faces)


def main():
    block = build()
    block.save(OUT, binary=True)
    print(f"{OUT}: {block.n_cells} triangles, closed: {block.n_open_edges == 0}")


if __name__ == "__main__":
    main()
