"""The Check button: overhangs, thin walls and problems in the mesh, coloured in the 3D view.

  * Overhangs: faces facing down that lean further from vertical than an angle (45° by default)
    usually need supports. Faces lying on the plate (the model's bottom) are not overhangs.
  * Thin walls: a short ray is cast from every face, straight into the model; when it meets the
    model's other side within the nozzle width (0.4 mm by default) the wall or pin there is
    thinner than one line of plastic. This runs in the background with progress.
  * Mesh check: open edges (holes: an edge with one face), non-manifold edges (an edge shared by
    more than two faces), flipped normals (faces turned the other way than their neighbours, or a
    closed part that is inside out) and loose parts (pieces not connected to the biggest one).

The analysis works on the parts as loaded (millimetres, triangles), with vertices at the same
place merged first, so a mesh written as separate triangles is still seen as one surface. The
highlights are extra actors on top of the model: its own colours stay as they are, and they
follow its cuts and its hidden objects.
"""

from __future__ import annotations

import math
import threading
from typing import Callable, Optional

import numpy as np
import pyvista as pv
from PySide6.QtCore import QObject, QTimer, Signal
from vtkmodules.vtkCommonCore import reference
from vtkmodules.vtkCommonDataModel import vtkStaticCellLocator

OVERHANG_DEFAULT = 45.0          # degrees from vertical
NOZZLE_DEFAULT = 0.4             # mm
FLOOR_TOL = 0.05                 # mm: a face this close to the model's bottom lies on the plate
# STL and 3MF coordinates are rounded, so a face of exactly 45° or a wall of exactly 0.4 mm comes out
# a hair more or less. This much past the limit still counts as being on it.
ANGLE_TOL = 0.05                 # degrees
WIDTH_TOL = 1e-3                 # mm
MERGE_TOL = 1e-5                 # mm: vertices closer than this are the same vertex

DEFAULT_COLORS = {
    "overhang": "#e5484d",       # red
    "thin": "#f59e0b",           # amber
    "open": "#ff3b30",           # open edges: bright red lines
    "nonmanifold": "#d946ef",    # magenta lines
    "flipped": "#3b82f6",        # blue faces
    "loose": "#facc15",          # yellow faces
}
MESH_KINDS = ("open", "nonmanifold", "flipped", "loose")


# ---------------------------------------------------------------- geometry (no VTK, no Qt)
def merge_vertices(vertices: np.ndarray, faces: np.ndarray, tol: float = MERGE_TOL) -> tuple:
    """(vertices, faces) with vertices at the same place (within tol) made one."""
    v = np.asarray(vertices, dtype=np.float64)
    keys = np.ascontiguousarray(np.round(v / tol).astype(np.int64))
    rows = keys.view(np.dtype((np.void, keys.dtype.itemsize * 3))).reshape(-1)    # one value per row
    _, first, inverse = np.unique(rows, return_index=True, return_inverse=True)
    return v[first], inverse.reshape(-1)[np.asarray(faces, dtype=np.int64)]


def face_normals(vertices: np.ndarray, faces: np.ndarray) -> tuple:
    """(unit normals, areas) of the triangles; degenerate triangles get a zero normal."""
    v = np.asarray(vertices, dtype=np.float64)
    f = np.asarray(faces, dtype=np.int64)
    n = np.cross(v[f[:, 1]] - v[f[:, 0]], v[f[:, 2]] - v[f[:, 0]])
    length = np.linalg.norm(n, axis=1)
    out = np.zeros_like(n)
    ok = length > 1e-12
    out[ok] = n[ok] / length[ok, None]
    return out, length / 2


def overhang_faces(vertices, faces, angle_deg: float = OVERHANG_DEFAULT, floor_z: Optional[float] = None,
                   tol: float = FLOOR_TOL) -> np.ndarray:
    """Which faces are overhangs: facing down and leaning further than angle_deg from vertical
    (a flat ceiling leans 90°, a wall 0°). Faces lying on the floor (all three corners within tol
    of floor_z, the model's bottom) rest on the plate and are not overhangs."""
    if not len(faces):
        return np.zeros(0, dtype=bool)
    if floor_z is None:
        floor_z = float(np.asarray(vertices)[:, 2].min())
    return _over(*_leaning(vertices, faces), angle_deg, floor_z, tol)


def _leaning(vertices, faces) -> tuple:
    """What overhang_faces needs of each face: how much it faces down (-z of its normal) and the
    height of its highest corner."""
    v = np.asarray(vertices, dtype=np.float64)
    f = np.asarray(faces, dtype=np.int64).reshape(-1, 3)
    return -face_normals(v, f)[0][:, 2], v[:, 2][f].max(axis=1, initial=-np.inf)


def _over(down: np.ndarray, top: np.ndarray, angle_deg: float, floor_z: float, tol: float = FLOOR_TOL) -> np.ndarray:
    # leaning angle from vertical, for a face facing down: asin(-n_z)
    over = down > math.sin(math.radians(max(0.0, min(89.9, angle_deg + ANGLE_TOL))))
    return over & (top > floor_z + tol)


def _edges(faces: np.ndarray) -> np.ndarray:
    """Every face's three edges as directed (a, b) pairs, face by face."""
    f = np.asarray(faces, dtype=np.int64)
    return np.stack([f[:, [0, 1]], f[:, [1, 2]], f[:, [2, 0]]], axis=1).reshape(-1, 2)


def components(n_vertices: int, faces: np.ndarray) -> np.ndarray:
    """The connected piece every face belongs to (0, 1, ...; pieces touching at a vertex are
    one). Union-find with pointer jumping, in numpy."""
    f = np.asarray(faces, dtype=np.int64)
    parent = np.arange(n_vertices, dtype=np.int64)
    e = _edges(f)
    a, b = e[:, 0], e[:, 1]
    while True:
        pa, pb = parent[a], parent[b]
        lo, hi = np.minimum(pa, pb), np.maximum(pa, pb)
        before = parent.copy()
        np.minimum.at(parent, hi, lo)
        while True:                                     # point every vertex at its root
            nxt = parent[parent]
            if np.array_equal(nxt, parent):
                break
            parent = nxt
        if np.array_equal(parent, before):
            break
    roots = parent[f[:, 0]]
    _, piece = np.unique(roots, return_inverse=True)
    return piece.reshape(-1)


LOOSE_DEFAULT = 5.0              # mm: a loose piece is at most this big (its longest side)


MAX_PAIRS = 2_000_000            # looked at in one go (some 100 MB)


def _pairs(starts: np.ndarray, counts: np.ndarray):
    """For each i the numbers starts[i], starts[i] + 1, ... (counts[i] of them), as two arrays
    (i, number); in portions, so that many of them don't fill the memory."""
    total = np.cumsum(counts)
    i = 0
    while i < len(counts):
        done = total[i - 1] if i else 0
        end = max(i + 1, int(np.searchsorted(total, done + MAX_PAIRS, side="right")))
        n = counts[i:end]
        owner = np.repeat(np.arange(i, end), n)
        yield owner, np.arange(len(owner)) - np.repeat(total[i:end] - n - done, n) + starts[owner]
        i = end


def _crossings(points: np.ndarray, tris: np.ndarray, t_lo: np.ndarray, t_hi: np.ndarray,
               axis: int) -> np.ndarray:
    """How many triangles a ray from each point along +axis passes through (k points, (m, 3, 3)
    triangles with their boxes t_lo / t_hi). Hits exactly on an edge are not counted."""
    uw = [a for a in range(3) if a != axis]
    u, w = uw
    out = np.zeros(len(points), dtype=np.int64)
    # Rays from round places (the centre of a box) run exactly along the edges between the
    # triangles of a face, and would miss both. A tiny, odd sideways shift avoids that.
    span = float((t_hi.max(axis=0) - t_lo.min(axis=0)).max()) or 1.0
    shift = np.zeros(3)
    shift[u], shift[w] = 0.618034e-6 * span, 0.414214e-6 * span
    points = points + shift
    # Seen along the axis, the triangles are sorted into the squares of a grid over the points: each
    # point only looks at the triangles that touch its square.
    first, last = points[:, uw].min(axis=0), points[:, uw].max(axis=0)
    near = np.flatnonzero((t_hi[:, uw] >= first).all(axis=1) & (t_lo[:, uw] <= last).all(axis=1)
                          & (t_hi[:, axis] > points[:, axis].min()))
    if not len(near):
        return out
    size = int(min(512, max(1, math.sqrt(min(len(near), 4 * len(points))))))
    while True:
        step = np.maximum((last - first) / size, 1e-12)

        def square(p):
            return np.clip((p - first) / step, 0, size - 1).astype(np.int64)

        lo, hi = square(t_lo[near][:, uw]), square(t_hi[near][:, uw])
        wide = hi - lo + 1
        if size == 1 or wide.prod(axis=1).sum() <= 8 * len(near) + 100_000:
            break
        size //= 2                                    # big triangles that touch very many squares
    n = wide.prod(axis=1)
    tri = np.repeat(np.arange(len(near)), n)
    k = np.arange(len(tri)) - np.repeat(np.cumsum(n) - n, n)
    cell = (lo[tri, 0] + k % wide[tri, 0]) * size + lo[tri, 1] + k // wide[tri, 0]
    in_order = near[tri[np.argsort(cell, kind="stable")]]
    count = np.bincount(cell, minlength=size * size)
    start = np.cumsum(count) - count
    at = square(points[:, uw])
    at = at[:, 0] * size + at[:, 1]
    for i, number in _pairs(start[at], count[at]):
        t = in_order[number]
        pt = points[i]
        ok = ((t_lo[t][:, uw] <= pt[:, uw]).all(axis=1) & (t_hi[t][:, uw] >= pt[:, uw]).all(axis=1)
              & (t_hi[t, axis] > pt[:, axis]))
        i, pt, t = i[ok], pt[ok], tris[t[ok]]
        a, b, c = t[:, 0], t[:, 1], t[:, 2]

        def side(p, q):                    # which side of the edge p -> q the point is, seen along axis
            return (q[:, u] - p[:, u]) * (pt[:, w] - p[:, w]) - (q[:, w] - p[:, w]) * (pt[:, u] - p[:, u])

        e0, e1, e2 = side(a, b), side(b, c), side(c, a)
        hit = ((e0 > 0) & (e1 > 0) & (e2 > 0)) | ((e0 < 0) & (e1 < 0) & (e2 < 0))
        # where the ray meets the triangle's plane: it must be ahead of the point
        n = np.cross(b[hit] - a[hit], c[hit] - a[hit])
        d = np.einsum("ij,ij->i", n, a[hit] - pt[hit])
        ahead = (np.abs(n[:, axis]) > 1e-12) & (d * n[:, axis] > 0)
        out += np.bincount(i[hit][ahead], minlength=len(points))
    return out


def _may_hold(asks: np.ndarray, lo: np.ndarray, hi: np.ndarray, vol: np.ndarray) -> dict:
    """piece j -> the pieces of `asks` that may be inside it: their box lies in its box, and it has
    more volume. The pieces are grouped by width and sorted by where they start, so a scan with
    thousands of specks doesn't compare each speck with every other one."""
    eps = 1e-6
    holders: dict[int, list] = {}
    width = hi[:, 0] - lo[:, 0]
    group = np.floor(np.log2(np.maximum(width, 1e-9))).astype(np.int64)
    for g in np.unique(group):
        members = np.flatnonzero(group == g)
        members = members[np.argsort(lo[members, 0], kind="stable")]
        starts = lo[members, 0]
        first = np.searchsorted(starts, hi[asks, 0] - 2 * eps - width[members].max(), side="left")
        end = np.searchsorted(starts, lo[asks, 0] + eps, side="right")
        for i, number in _pairs(first, np.maximum(end - first, 0)):
            i, j = asks[i], members[number]
            ok = ((np.abs(vol[j]) > np.abs(vol[i])) & (lo[j] <= lo[i] + eps).all(axis=1)
                  & (hi[j] >= hi[i] - eps).all(axis=1))
            for a, b in zip(i[ok].tolist(), j[ok].tolist()):
                holders.setdefault(b, []).append(a)
    return holders


def inside(points: np.ndarray, tris: np.ndarray) -> np.ndarray:
    """Which points lie inside the closed surface made of these triangles: rays along X, Y and Z
    each cross it an odd number of times from inside; the majority of the three decides."""
    points = np.asarray(points, dtype=float).reshape(-1, 3)
    tris = np.asarray(tris, dtype=float)
    if not len(tris) or not len(points):
        return np.zeros(len(points), dtype=bool)
    t_lo, t_hi = tris.min(axis=1), tris.max(axis=1)
    votes = sum((_crossings(points, tris, t_lo, t_hi, axis) % 2 == 1).astype(int) for axis in range(3))
    return votes >= 2


ZERO_AREA = 1e-9                 # mm²: a triangle this small is a sliver with no surface


def mesh_report(vertices, faces, loose_max: float = LOOSE_DEFAULT) -> dict:
    """What is wrong with a mesh (after merging vertices at the same place):
    open: (k, 2, 3) open edges (edges with one face) as point pairs; nonmanifold: the same for
    edges shared by more than two faces; flipped: bool per face (turned against a neighbour, or
    part of a closed piece that is inside out); loose: bool per face (in a small piece, at most
    loose_max mm across, that is not the biggest and not inside another piece); pieces: the
    number of pieces; loose_pieces: how many of them are loose; inside_out: closed pieces turned inside out; slivers: triangles without
    area.

    Triangles without area (slivers: three corners on one line, or two in the same place) are
    common in exported meshes and invisible. They still close the surface, so they count for
    open edges, but not for the other checks: there they only gave invisible "problems".
    A closed piece inside another one with its normals pointing inwards is a cavity (the inside
    of a hollow part), not an inside-out piece, and not a loose one."""
    v, f = merge_vertices(vertices, faces)
    nf = len(f)
    report = {"open": np.zeros((0, 2, 3)), "nonmanifold": np.zeros((0, 2, 3)),
              "flipped": np.zeros(nf, dtype=bool), "loose": np.zeros(nf, dtype=bool),
              "pieces": 0, "loose_pieces": 0, "inside_out": 0, "slivers": 0}
    if not nf:
        return report
    _, area = face_normals(v, f)
    solid = area > ZERO_AREA                          # faces with a surface
    report["slivers"] = int((~solid).sum())
    directed = _edges(f)
    face_of = np.repeat(np.arange(nf), 3)
    nv = np.int64(len(v))
    und = np.sort(directed, axis=1)
    # Edges as one number each (a * n + b): unique on numbers is much faster than on rows.
    ukey, inv, cnt = np.unique(und[:, 0] * nv + und[:, 1], return_inverse=True, return_counts=True)
    inv = inv.reshape(-1)
    pairs = np.column_stack([ukey // nv, ukey % nv])
    report["open"] = v[pairs[cnt == 1]]
    # Only faces with a surface count for shared edges and their direction.
    on_solid = solid[face_of]
    cnt_solid = np.bincount(inv[on_solid], minlength=len(ukey))
    report["nonmanifold"] = v[pairs[cnt_solid > 2]]
    # Two faces that run along a shared edge in the same direction face opposite ways.
    dkey = directed[:, 0] * nv + directed[:, 1]
    _, dinv, dcnt = np.unique(dkey[on_solid], return_inverse=True, return_counts=True)
    same_way = np.zeros(len(dkey), dtype=bool)
    same_way[np.flatnonzero(on_solid)] = dcnt[dinv.reshape(-1)] > 1
    flipped = np.zeros(nf, dtype=bool)
    flipped[face_of[same_way & (cnt_solid[inv] == 2)]] = True
    # Pieces, their size, place and volume.
    piece = components(len(v), f)
    n_pieces = int(piece.max()) + 1
    report["pieces"] = n_pieces
    fv = v[f]
    lo = np.full((n_pieces, 3), np.inf)
    hi = np.full((n_pieces, 3), -np.inf)
    np.minimum.at(lo, piece, fv.min(axis=1))
    np.maximum.at(hi, piece, fv.max(axis=1))
    p0, p1, p2 = fv[:, 0], fv[:, 1], fv[:, 2]
    vol = np.bincount(piece, weights=np.einsum("ij,ij->i", p0, np.cross(p1, p2)) / 6.0, minlength=n_pieces)
    open_piece = np.zeros(n_pieces, dtype=bool)
    open_piece[np.unique(piece[face_of[cnt[inv] == 1]])] = True
    # Inside another piece: within the box of a piece with more volume, and really inside that
    # piece (a point of it - the centre of its biggest face - is inside its surface). The box alone
    # is not enough: a stray bit in the empty corner of an L-shaped part lies in its box too.
    # Only pieces whose answer matters are tested: closed inside-out ones (a cavity or not) and
    # small ones (loose or not), each against the pieces whose box holds it - all its candidates
    # against one piece at once.
    small = (hi - lo).max(axis=1) <= loose_max
    asks = ((vol < 0) & ~open_piece) | small
    inside_piece = np.zeros(n_pieces, dtype=bool)
    holders = _may_hold(np.flatnonzero(asks), lo, hi, vol) if n_pieces > 1 else {}
    if holders:
        best_face = np.zeros(n_pieces, dtype=np.int64)
        order = np.lexsort((area, piece))             # by piece, and in each its biggest face last
        by_piece = piece[order]
        last = np.r_[by_piece[1:] != by_piece[:-1], True]
        best_face[by_piece[last]] = order[last]
        ends = np.flatnonzero(last) + 1               # where each piece's faces end in that order
        starts = np.r_[0, ends[:-1]]
        centre = fv[best_face].mean(axis=1)           # a point of the piece: its biggest face's centre
        for j, members in holders.items():
            todo = [i for i in members if not inside_piece[i]]
            if todo:
                inside_piece[todo] = inside(centre[todo], fv[order[starts[j]:ends[j]]])
    # A closed piece with a negative volume is inside out - unless it is a cavity in another piece.
    inside_out = (vol < 0) & ~open_piece & ~inside_piece
    report["inside_out"] = int(inside_out.sum())
    flipped |= inside_out[piece]
    report["flipped"] = flipped & solid
    # Loose: small pieces on their own, away from the biggest one.
    if n_pieces > 1:
        biggest = int(np.argmax(np.bincount(piece, weights=area, minlength=n_pieces)))
        loose_piece = small & ~inside_piece
        loose_piece[biggest] = False
        report["loose"] = loose_piece[piece]
        report["loose_pieces"] = int(loose_piece.sum())
    return report


def thin_faces(vertices, faces, width: float = NOZZLE_DEFAULT, progress: Optional[Callable[[float], None]] = None,
               cancelled: Optional[Callable[[], bool]] = None) -> Optional[np.ndarray]:
    """Which faces lie on a wall or pin thinner than `width` (mm): a ray from the face's centre
    straight into the model meets its other side within `width`. None when cancelled."""
    v, f = merge_vertices(vertices, faces)
    nf = len(f)
    thin = np.zeros(nf, dtype=bool)
    if not nf:
        return thin
    n, area = face_normals(v, f)
    centre = v[f].mean(axis=1)
    mesh = pv.PolyData(v, faces=np.hstack([np.full((nf, 1), 3), f]).ravel())
    loc = vtkStaticCellLocator()
    loc.SetDataSet(mesh)
    loc.BuildLocator()
    eps = max(1e-4, width * 1e-3)
    width -= WIDTH_TOL
    t, sub, cell = reference(0.0), reference(0), reference(0)
    x, pc = [0.0, 0.0, 0.0], [0.0, 0.0, 0.0]
    step = max(1, nf // 100)
    for i in range(nf):
        if area[i] <= 0:
            continue
        a = centre[i] - n[i] * eps
        b = centre[i] - n[i] * width
        if loc.IntersectWithLine(a, b, 1e-9, t, x, pc, sub, cell) and int(cell) != i:
            thin[i] = True
        if i % step == 0:
            if cancelled is not None and cancelled():
                return None
            if progress is not None:
                progress(i / nf)
    if progress is not None:
        progress(1.0)
    return thin


# ---------------------------------------------------------------- the highlights in the 3D view
class _Signals(QObject):
    thin_done = Signal(int, object)        # token, list of masks per part (or None)
    thin_progress = Signal(int, float)
    lean_done = Signal(int, object)        # token, list of _leaning() per part
    mesh_done = Signal(int, object)        # token, list of mesh reports per part


BACKGROUND_FACES = 20_000       # a mesh check on more faces than this runs in the background


def _polygon_offset_only_where_asked():
    """Lets a highlight be drawn just in front of the faces it lies on (a per-actor offset).

    VTK's offset mode is one setting for every mapper, and it comes with default offsets for all
    of them: lines (the plate grid) are pulled 4 depth units towards the camera. Zoomed out, with
    the far-reaching grid, that is many millimetres and the grid showed through the model - even
    after the Check section was closed. So the shared offsets are zero: only an actor that asks for
    one (the highlights) moves."""
    from vtkmodules.vtkRenderingCore import vtkMapper
    vtkMapper.SetResolveCoincidentTopologyToPolygonOffset()
    vtkMapper.SetResolveCoincidentTopologyPolygonOffsetParameters(0.0, 0.0)
    vtkMapper.SetResolveCoincidentTopologyLineOffsetParameters(0.0, 0.0)
    vtkMapper.SetResolveCoincidentTopologyPointOffsetParameter(0.0)


class PrintCheck:
    """Keeps the analyses of the model on screen and the actors that show them."""

    def __init__(self, plotter, scene, on_change: Optional[Callable[[], None]] = None,
                 request_render: Optional[Callable[[], None]] = None):
        self.p = plotter
        self.scene = scene
        self.on_change = on_change
        self.request_render = request_render or plotter.render
        self.parts: list = []                # the model's parts (MeshPart)
        self.active = False                  # the Check section is open
        self.show = {"overhang": True, "thin": False, **{k: True for k in MESH_KINDS}}
        self.colors = dict(DEFAULT_COLORS)
        self.angle = OVERHANG_DEFAULT
        self.nozzle = NOZZLE_DEFAULT
        self.loose_max = LOOSE_DEFAULT
        self.reports: list = []              # mesh_report per part
        self.overhangs: list = []            # mask per part
        self._lean: Optional[list] = None    # _leaning() per part: the same for every angle
        self._overhangs_for = None           # the angle and floor they were made for
        self.thin: Optional[list] = None     # mask per part, None while not (yet) known
        self.thin_progress: Optional[float] = None
        self._token = 0
        self._actors: dict = {}              # name -> actor
        self._signals = _Signals()
        self._signals.thin_done.connect(self._thin_done)
        self._signals.thin_progress.connect(self._thin_step)
        self._signals.lean_done.connect(self._lean_done)
        self._signals.mesh_done.connect(self._mesh_done)
        self.mesh_busy = False
        self._mesh_token = 0
        self._angle_timer = QTimer(self._signals)
        self._angle_timer.setSingleShot(True)
        self._angle_timer.setInterval(200)
        self._angle_timer.timeout.connect(lambda: self.analyse() if self.active else None)
        plotter.renderer.AddObserver("StartEvent", self._sync)

    # --- the model
    def set_model(self, parts: list):
        """A new model (or none): forget everything about the old one."""
        self._token += 1
        self._mesh_token += 1
        self.mesh_busy = False
        self.parts = list(parts or [])
        self.reports, self.overhangs, self.thin, self.thin_progress = [], [], None, None
        self._overhangs_for = self._lean = None
        self._remove_actors()
        if self.active:
            self.analyse()

    def set_active(self, on: bool):
        self.active = bool(on)
        if self.active:
            self.analyse()
        else:
            self._token += 1                 # a thin-wall run still going is not wanted any more
            self.thin_progress = None
            self._remove_actors()
            self._changed()

    def analyse(self):
        """Overhangs and the mesh check now (in the background for a big model), thin walls in the
        background if wanted."""
        big = sum(len(p.faces) for p in self.parts) > BACKGROUND_FACES
        if self._lean is None and not big:
            self._lean = [_leaning(p.vertices, p.faces) for p in self.parts]
        floor = min((float(p.vertices[:, 2].min()) for p in self.parts if len(p.vertices)), default=0.0)
        key = (self.angle, floor)
        if self._lean is not None and self._overhangs_for != key:    # (not when only a highlight is switched)
            self.overhangs = [_over(down, top, self.angle, floor) for down, top in self._lean]
            self._overhangs_for = key
        if len(self.reports) != len(self.parts) and not self.mesh_busy:
            if not big:
                self.reports = [mesh_report(p.vertices, p.faces, self.loose_max) for p in self.parts]
            else:
                self._start_mesh()
        if self.show["thin"] and self.thin is None and self.thin_progress is None:
            self.start_thin()
        self._draw()

    # --- options
    def set_angle(self, deg: float):
        self.angle = float(deg)
        if not self.active:
            return
        if sum(len(p.faces) for p in self.parts) > BACKGROUND_FACES:
            self._angle_timer.start()        # a big model: once, when the field stops changing
        else:
            self.analyse()

    def set_nozzle(self, mm: float):
        self.nozzle = float(mm)
        self.thin = None
        self._token += 1
        self.thin_progress = None
        if self.active:
            self.analyse()

    def set_loose_max(self, mm: float):
        """Loose parts are pieces up to this size (mm, their longest side): the mesh check again."""
        self.loose_max = float(mm)
        self._mesh_token += 1
        self.mesh_busy = False
        self.reports = []
        if self.active:
            self.analyse()

    def set_shown(self, kind: str, on: bool):
        self.show[kind] = bool(on)
        if self.active:
            self.analyse()

    def set_color(self, kind: str, color: str):
        self.colors[kind] = color
        if self.active:
            self._draw()

    # --- thin walls, in the background
    def start_thin(self):
        self._token += 1
        token = self._token
        parts = [(p.vertices.copy(), p.faces.copy()) for p in self.parts]
        width = self.nozzle
        total = max(1, sum(len(f) for _, f in parts))
        self.thin_progress = 0.0
        self._changed()

        def work():
            masks, done = [], 0
            for v, f in parts:
                def step(frac, done=done, nf=len(f)):
                    self._signals.thin_progress.emit(token, (done + frac * nf) / total)
                m = thin_faces(v, f, width, step, lambda: token != self._token)
                if m is None:
                    return
                masks.append(m)
                done += len(f)
            self._signals.thin_done.emit(token, masks)

        threading.Thread(target=work, daemon=True).start()

    def _start_mesh(self):
        self._mesh_token += 1
        token = self._mesh_token
        parts = [(p.vertices, p.faces) for p in self.parts]      # (nothing changes them while they are shown)
        self.mesh_busy = True
        lean = self._lean
        loose_max = self.loose_max

        def work():
            leaning = lean if lean is not None else [_leaning(v, f) for v, f in parts]
            self._signals.lean_done.emit(token, leaning)
            self._signals.mesh_done.emit(token, [mesh_report(v, f, loose_max) for v, f in parts])

        threading.Thread(target=work, daemon=True).start()

    def _lean_done(self, token: int, lean):
        if token == self._mesh_token and self._lean is None:
            self._lean = lean
            if self.active:
                self.analyse()

    def _mesh_done(self, token: int, reports):
        if token != self._mesh_token:
            return
        self.reports, self.mesh_busy = reports, False
        if self.active:
            self._draw()

    def _thin_step(self, token: int, frac: float):
        if token == self._token:
            self.thin_progress = frac
            self._changed()

    def _thin_done(self, token: int, masks):
        if token != self._token:
            return
        self.thin, self.thin_progress = masks, None
        if self.active:
            self._draw()

    def wait_for_thin(self, timeout: float = 60.0):
        """Tests: compute thin walls right away (in this thread)."""
        self._token += 1
        self.thin = [thin_faces(p.vertices, p.faces, self.nozzle) for p in self.parts]
        self.thin_progress = None
        if self.active:
            self._draw()

    # --- counts for the side panel
    def counts(self) -> dict:
        c = {"overhang": int(sum(int(m.sum()) for m in self.overhangs)),
             "thin": None if self.thin is None else int(sum(int(m.sum()) for m in self.thin)),
             "open": sum(len(r["open"]) for r in self.reports),
             "nonmanifold": sum(len(r["nonmanifold"]) for r in self.reports),
             "flipped": int(sum(int(r["flipped"].sum()) for r in self.reports)),
             "loose": sum(r["loose_pieces"] for r in self.reports)}
        if self.mesh_busy:                   # not known yet
            for k in MESH_KINDS:
                c[k] = None
            if self._lean is None:
                c["overhang"] = None
        return c

    # --- drawing
    def _remove_actors(self):
        for name in list(self._actors):
            if name in self.p.actors:
                self.p.remove_actor(name, render=False)
        self._actors = {}

    def _add_faces(self, name: str, part, mask, color: str):
        if mask is None or not mask.any():
            return
        f = np.asarray(part.faces, dtype=np.int64)[mask]
        mesh = pv.PolyData(np.asarray(part.vertices, dtype=np.float32),
                           faces=np.hstack([np.full((len(f), 1), 3), f]).ravel())
        a = self.p.add_mesh(mesh, color=color, name=name, reset_camera=False, pickable=False,
                            lighting=True, show_scalar_bar=False)
        _polygon_offset_only_where_asked()
        # A small constant pull only. The slope part of an offset grows without limit on faces
        # seen edge-on: down-facing faces hidden under a finger or a lip were pulled out in front
        # of the faces covering them, and showed through the model (much more on some graphics
        # drivers). The highlight is the same triangles as the model, so a constant pull is
        # enough to win the tie: from below it covers exactly the same pixels as before.
        a.GetMapper().SetRelativeCoincidentTopologyPolygonOffsetParameters(0.0, -2.0)
        a.SetUseBounds(False)
        self._actors[name] = a

    def _add_edges(self, name: str, pairs: np.ndarray, color: str):
        if not len(pairs):
            return
        pts = pairs.reshape(-1, 3).astype(np.float32)
        cells = np.column_stack([np.full(len(pairs), 2), np.arange(0, 2 * len(pairs), 2),
                                 np.arange(1, 2 * len(pairs), 2)]).ravel()
        a = self.p.add_mesh(pv.PolyData(pts, lines=cells), color=color, name=name, line_width=3,
                            render_lines_as_tubes=True, lighting=False, reset_camera=False, pickable=False,
                            show_scalar_bar=False)
        a.SetUseBounds(False)
        self._actors[name] = a

    def _draw(self):
        self._remove_actors()
        if self.active:
            for i, part in enumerate(self.parts):
                if self.show["overhang"] and i < len(self.overhangs):
                    self._add_faces(f"check_overhang_{i}", part, self.overhangs[i], self.colors["overhang"])
                if self.show["thin"] and self.thin is not None and i < len(self.thin):
                    self._add_faces(f"check_thin_{i}", part, self.thin[i], self.colors["thin"])
                if i >= len(self.reports):
                    continue
                r = self.reports[i]
                # flipped / loose are masks over the merged mesh's faces: the same order as the part's
                for kind in ("loose", "flipped"):
                    if self.show[kind]:
                        self._add_faces(f"check_{kind}_{i}", part, r[kind], self.colors[kind])
                for kind in ("open", "nonmanifold"):
                    if self.show[kind]:
                        self._add_edges(f"check_{kind}_{i}", r[kind], self.colors[kind])
        self._sync()
        self._changed()

    def _sync(self, *_):
        """Before every frame: a highlight is shown while its object is, and is cut by the cuts."""
        if not self._actors:
            return
        actors = self.scene.model_actors
        planes = self.scene._model_planes() if hasattr(self.scene, "_model_planes") else []
        for name, a in self._actors.items():
            i = int(name.rsplit("_", 1)[1])
            visible = i < len(actors) and bool(actors[i].GetVisibility())
            if bool(a.GetVisibility()) != visible:
                a.SetVisibility(visible)
            m = a.GetMapper()
            have = [m.GetClippingPlanes().GetItem(k) for k in range(m.GetNumberOfClippingPlanes())] \
                if m.GetClippingPlanes() is not None else []
            if have != planes:
                m.RemoveAllClippingPlanes()
                for pl in planes:
                    m.AddClippingPlane(pl)

    def _changed(self):
        if self.on_change:
            self.on_change()
        self.request_render()
