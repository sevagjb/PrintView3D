"""Faces for Measure (#102): pick a flat face of a mesh and measure between two of them.

A click hits one triangle. The face is that triangle and every triangle connected to it that
points the same way (within FLAT_DEG), so a flat face made of many triangles is picked as a whole.
A plane is fitted through those triangles, weighted by their size.

Uneven faces (a scan, a poor export): some of their triangles tilt more than FLAT_DEG. A last pass
also takes a neighbour that tilts up to ROUGH_DEG if its middle lies on the face's plane, within
the face's own roughness. A rounded edge curves away from the plane, so it stays out. The plane
is still the one fitted on the triangles within FLAT_DEG.

Two faces:
  * parallel (within PARALLEL_DEG): the distance between them, measured straight across;
  * otherwise: the angle between them, the smaller of the two (at most 90°). Drawn where the
    faces' planes meet (meeting()): each face extended to that line, and the arc in the gap that
    angle belongs to. "Outside" or "inside" can't be told in general (two arms of a V that don't
    touch), so the smaller angle is the one shown, as CAD programs do (#102).

Only numpy, no VTK, so it can be tested on its own. measure.py does the picking and drawing.

Speed: FaceMesh is made once per part, when a face of it is first clicked: each triangle's
direction and size, and which triangles share an edge, as compact numpy arrays (about 32 bytes per
triangle: 64 MB for 2 million). Growing a face then walks only that face, a ring of neighbours at a
time.
"""

from __future__ import annotations

import math
from typing import NamedTuple, Optional

import numpy as np

FAR = 10.0              # the faces meet further away than this many times the clicks are apart:
                        # nearly parallel faces; only the value is written, nothing is drawn
FLAT_DEG = 2.0          # triangles of one face point the same way within this
ROUGH_DEG = 10.0        # ... or within this, on an uneven face, if they lie on its plane
PARALLEL_DEG = 0.5      # two faces this close to parallel: a distance, not an angle


class Face(NamedTuple):
    """A picked face: its fitted plane (a point on it and its unit normal), its area, and the
    triangles it is made of (indices into its FaceMesh), plus which part it is on."""
    centroid: np.ndarray
    normal: np.ndarray
    area: float
    tris: np.ndarray
    part: int


class FaceMesh:
    """One part's triangles, prepared for growing faces."""

    def __init__(self, points: np.ndarray, tris: np.ndarray, size: Optional[float] = None):
        points = np.asarray(points, dtype=float)
        tris = np.asarray(tris).reshape(-1, 3)
        self.points, self.tris = points, tris
        m = len(tris)
        # Direction and size of each triangle, done in chunks so big meshes need little extra memory.
        self.normals = np.zeros((m, 3), dtype=np.float32)
        self.area = np.zeros(m, dtype=np.float32)
        for a in range(0, m, 1 << 20):
            v = points[tris[a:a + (1 << 20)]]
            cross = np.cross(v[:, 1] - v[:, 0], v[:, 2] - v[:, 0])
            twice = np.linalg.norm(cross, axis=1)
            with np.errstate(invalid="ignore", divide="ignore"):
                self.normals[a:a + len(v)] = np.where(twice[:, None] > 0, cross / twice[:, None], 0.0)
            self.area[a:a + len(v)] = twice / 2.0
        # Which triangles share an edge. Points at the same place count as one: a mesh drawn with
        # its sharp edges split, or an STL whose triangles share no points at all, still has its
        # neighbours (and a sharp edge stops a face anyway: the normals differ there). Points are
        # rounded to a millionth of the model's size and packed into one number (20 bits a side).
        if size is None:
            size = float(np.ptp(points, axis=0).max()) if len(points) else 1.0
        step = max(size, 1e-6) * 1e-6
        q = np.round((points - points.min(axis=0)) / step).astype(np.int64)
        np.clip(q, 0, (1 << 21) - 1, out=q)
        _, merged = np.unique((q[:, 0] << 42) | (q[:, 1] << 21) | q[:, 2], return_inverse=True)
        t = merged.reshape(-1)[tris]
        del q, merged
        edges = np.concatenate([t[:, [0, 1]], t[:, [1, 2]], t[:, [2, 0]]])
        del t
        edges.sort(axis=1)
        key = edges[:, 0] * (int(edges[:, 1].max()) + 1 if len(edges) else 1) + edges[:, 1]
        del edges
        order = np.argsort(key, kind="stable")
        key = key[order]
        owner = (order % m).astype(np.int32) if m else order.astype(np.int32)   # the triangle of each edge
        del order
        same = key[1:] == key[:-1]                                # consecutive triangles on one edge
        del key
        a, b = owner[:-1][same], owner[1:][same]
        del owner, same
        keep = a != b
        a, b = a[keep], b[keep]
        src = np.concatenate([a, b])
        dst = np.concatenate([b, a])
        del a, b
        order = np.argsort(src, kind="stable")
        self.nbr = dst[order]                                     # neighbours, grouped per triangle
        self.ptr = np.zeros(m + 1, dtype=np.int64)
        np.add.at(self.ptr, src.astype(np.int64) + 1, 1)
        np.cumsum(self.ptr, out=self.ptr)

    def __len__(self) -> int:
        return len(self.tris)

    def _neighbours(self, ids: np.ndarray) -> np.ndarray:
        starts, ends = self.ptr[ids], self.ptr[ids + 1]
        counts = ends - starts
        total = int(counts.sum())
        if total == 0:
            return np.zeros(0, dtype=np.int64)
        # All of [starts[i], ends[i]) for every i, without a Python loop.
        offsets = np.repeat(starts - np.concatenate([[0], np.cumsum(counts)[:-1]]), counts)
        return self.nbr[np.arange(total) + offsets]

    def _grow(self, seed: int, ref: np.ndarray, plane: Optional[tuple] = None) -> np.ndarray:
        """The triangles connected to `seed` that point like `ref` (within FLAT_DEG); with
        plane = (point, normal, tolerance) also those within ROUGH_DEG whose middle is that close
        to the plane."""
        cos = self.normals @ np.asarray(ref, dtype=np.float32)
        ok = cos >= math.cos(math.radians(FLAT_DEG))
        if plane is not None:
            c0, n, tol = plane
            maybe = np.flatnonzero(~ok & (cos >= math.cos(math.radians(ROUGH_DEG))))
            if len(maybe):
                mid = self.points[self.tris[maybe]].mean(axis=1)
                ok[maybe[np.abs((mid - c0) @ n) <= tol]] = True
        ok[seed] = True                                           # the clicked one, always
        seen = np.zeros(len(self.tris), dtype=bool)
        seen[seed] = True
        frontier = np.array([seed], dtype=np.int64)
        while len(frontier):
            nb = self._neighbours(frontier)
            nb = nb[ok[nb] & ~seen[nb]]
            if not len(nb):
                break
            nb = np.unique(nb)
            seen[nb] = True
            frontier = nb
        return np.flatnonzero(seen)

    def face(self, seed: int, part: int = 0) -> Optional[Face]:
        """The flat face around triangle `seed`, or None (a triangle of no size)."""
        if not 0 <= seed < len(self.tris) or self.area[seed] <= 0:
            return None
        # Which way the face points. If the clicked triangle has neighbours lying flat with it (any
        # clean mesh), those decide: the face is grown from them, and a shallow crease (a 7° slope
        # next to a wall, #102) stops it. Only on an uneven surface, where the clicked triangle
        # leans on its own and has no such neighbour, the average of two rings of neighbours
        # (within ROUGH_DEG of it) is used instead: averaging on a clean mesh would let a shallow
        # crease's other side pull the direction over.
        near = np.array([seed], dtype=np.int64)
        for _ in range(2):
            near = np.unique(np.concatenate([near, self._neighbours(near)]))
        near = near[(self.normals[near] @ self.normals[seed]) >= math.cos(math.radians(ROUGH_DEG))]
        own = self._grow(seed, self.normals[seed].astype(float))
        if len(own) >= 2:
            ref = self._fit(own)[1]
        else:
            ref = self._fit(near)[1]
        if ref is None:
            ref = self.normals[seed].astype(float)
        tris = self._grow(seed, ref)
        n = self._fit(tris)[1]
        if n is not None:
            tris = self._grow(seed, n)                # again, with the face's own direction
        centroid, n, area = self._fit(tris)
        if n is None:
            return None
        # Rough faces: their tilted triangles that still lie on the plane (see the top). How rough:
        # the spread of the triangles' middles around the plane, here or around the click.
        def spread(ids):
            mid = self.points[self.tris[ids]].mean(axis=1)
            return float(np.sqrt(np.mean(((mid - centroid) @ n) ** 2)))
        flat_near = near[(self.normals[near] @ np.asarray(n, dtype=np.float32))
                         >= math.cos(math.radians(FLAT_DEG))]     # not the start of a rounded edge
        rms = max(spread(tris), spread(flat_near) if len(flat_near) else 0.0)
        if rms > 0:
            more = self._grow(seed, n, plane=(centroid, n, 3.0 * rms))
            if len(more) > len(tris):
                if len(tris) < len(more) / 2:         # mostly found by the rough pass: fit on all
                    centroid, n2, _ = self._fit(more)
                    n = n2 if n2 is not None else n
                tris = more
                area = float(self.area[tris].sum())
        return Face(centroid, n, area, tris, part)

    def _fit(self, tris: np.ndarray):
        """(centroid, unit normal, area) of a set of triangles, each weighted by its size."""
        w = self.area[tris].astype(float)
        area = float(w.sum())
        n = _unit((self.normals[tris].astype(float) * w[:, None]).sum(axis=0))
        centres = self.points[self.tris[tris]].mean(axis=1)
        centroid = (centres * w[:, None]).sum(axis=0) / max(area, 1e-30)
        return centroid, n, area

    def triangles(self, face: Face) -> np.ndarray:
        """The corner points of the face's triangles, (k, 3, 3), for drawing it."""
        return self.points[self.tris[face.tris]]


def _unit(v) -> Optional[np.ndarray]:
    n = float(np.linalg.norm(v))
    return None if n < 1e-12 else np.asarray(v, dtype=float) / n


def same_face(a: Face, b: Face) -> bool:
    return a.part == b.part and len(a.tris) == len(b.tris) and bool(np.array_equal(a.tris, b.tris))


def angle_between(a: Face, b: Face) -> float:
    """The angle between the planes of two faces in degrees: the smaller of the two, 0 to 90."""
    c = abs(float(np.dot(a.normal, b.normal)))
    return math.degrees(math.acos(max(-1.0, min(1.0, c))))


def between(a: Face, b: Face, on_a=None, on_b=None) -> dict:
    """What two faces measure. Always: "angle" (0 to 90°) and "parallel". Parallel faces also
    give "distance" (straight across, between their fitted planes) and "line": where to draw it,
    as long as the distance, from face b's plane to face a's. With both clicks (on_a, on_b) it
    goes straight across midway between them, like a dimension in a drawing, and "ext_a" /
    "ext_b" join each click to its end of the line along its own face, so neither click is left
    on its own when the faces don't overlap (#102). With on_b alone it starts at on_b; with
    neither, at face b's centre."""
    ang = angle_between(a, b)
    out = {"angle": ang, "parallel": ang <= PARALLEL_DEG}
    if out["parallel"]:
        n = _unit(a.normal + (b.normal if np.dot(a.normal, b.normal) >= 0 else -b.normal))
        if n is None:
            n = a.normal
        d = float(np.dot(b.centroid - a.centroid, n))
        if on_a is not None and on_b is not None:
            pa, pb = np.asarray(on_a, dtype=float), np.asarray(on_b, dtype=float)
            p = (pa + pb) / 2
        else:
            pa = None
            pb = p = b.centroid if on_b is None else np.asarray(on_b, dtype=float)
        start = p - np.dot(p - b.centroid, n) * n               # on face b's plane
        end = start - d * n                                       # on face a's plane
        out["distance"] = abs(d)
        out["line"] = (start, end)
        out["ext_b"] = (pb, start)
        out["ext_a"] = (pa, end) if pa is not None else None
    return out


def meeting(a: Face, b: Face, on_a, on_b) -> Optional[dict]:
    """How to draw the angle between two faces that are not parallel, clicked at on_a and on_b.
    In the plane across the line where the faces' planes meet, through the point of that line
    nearest the middle of the two clicks ("corner"):
      "dir_a", "len_a": the way from the corner along face a towards its click, and how far;
      "dir_b", "len_b": the same for face b;
      "arc_b": the direction the arc ends in: dir_b, or -dir_b when the angle between dir_a and
               dir_b is the bigger one, so the arc always spans the smaller angle;
      "far": True when the faces meet far away (nearly parallel): then nothing is drawn.
    None for parallel faces."""
    d = _unit(np.cross(a.normal, b.normal))
    if d is None:
        return None
    pa, pb = np.asarray(on_a, dtype=float), np.asarray(on_b, dtype=float)
    mid = (pa + pb) / 2
    m = np.array([a.normal, b.normal, d])
    corner = np.linalg.solve(m, [a.normal @ a.centroid, b.normal @ b.centroid, d @ mid])
    out = {"corner": corner, "line": d}
    for key, f, p in (("a", a, pa), ("b", b, pb)):
        u = _unit(np.cross(d, f.normal))
        along = float(np.dot(p - corner, u))
        if abs(along) < 1e-9:                     # clicked right on the meeting line: use its middle
            along = float(np.dot(f.centroid - corner, u)) or 1.0
        if along < 0:
            u, along = -u, -along
        out["dir_" + key], out["len_" + key] = u, along
        out["end_" + key] = corner + u * along    # in the plane across the line, at the click
        out["click_" + key] = p
    big = float(np.dot(out["dir_a"], out["dir_b"])) < 0          # their angle is over 90°
    out["arc_b"] = -out["dir_b"] if big else out["dir_b"]
    apart = max(float(np.linalg.norm(pa - pb)), 1e-9)
    out["far"] = max(out["len_a"], out["len_b"]) > FAR * apart
    return out
