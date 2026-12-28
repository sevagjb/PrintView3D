"""Mesh loaders for STL and 3MF files.

Both return a ModelData object: a list of named meshes (vertices + triangles)
plus any extra information found in the file (thumbnail, printer settings,
embedded sliced G-code).

The 3MF reader understands the multi-file layout used by Creality Print,
OrcaSlicer and Bambu Studio (objects stored in 3D/Objects/*.model and
referenced from the main model through the 3MF "production" extension).
"""

from __future__ import annotations

import json
import math
import os
import re
import struct
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field, replace
from typing import Callable, Optional

import numpy as np

from ..safefile import reserved_on_windows, replacing
from . import zipsafe
from .gcode import GcodeData, _format_seconds, parse_bed_shape, parse_gcode_text
from .limits import MAX_COORDINATE, Placed
from .zipsafe import SafeZip


@dataclass
class MeshPart:
    name: str
    vertices: np.ndarray   # (N, 3) float32
    faces: np.ndarray      # (M, 3) int64
    # Colours saved in the file (OBJ materials, PLY/OFF colours, glTF materials), if any.
    color: Optional[str] = None                     # one colour for the part, "#rrggbb"
    vertex_colors: Optional[np.ndarray] = None      # (N, 3) uint8
    face_colors: Optional[np.ndarray] = None        # (M, 3) uint8
    printable: bool = True                          # False: a 3MF object set to "do not print"
    plate: int = 0                                  # 3MF projects with several plates: its plate's number

    @property
    def n_triangles(self) -> int:
        return int(len(self.faces))

    def size(self) -> Optional[tuple]:
        """(X, Y, Z) of the part's bounding box in mm, as placed in the file (issue #59)."""
        if not len(self.vertices):
            return None
        mn, mx = self.vertices.min(axis=0), self.vertices.max(axis=0)
        return (float(mx[0] - mn[0]), float(mx[1] - mn[1]), float(mx[2] - mn[2]))


@dataclass
class Plate:
    """One plate of a 3MF project with several."""
    number: int                         # 1, 2, ... as in the slicer
    name: str = ""                      # the name given to it in the slicer, if any
    origin: tuple = (0.0, 0.0)          # how far its corner is from the first plate's, in mm
    thumbnail: Optional[bytes] = None


@dataclass
class ModelData:
    parts: list[MeshPart]
    meta: dict = field(default_factory=dict)
    bed: Optional[tuple] = None
    thumbnail: Optional[bytes] = None
    embedded_gcode: list[str] = field(default_factory=list)   # zip member names
    freecad: Optional[dict] = None   # FreeCAD documents: object list and conversion status
    plates: list[Plate] = field(default_factory=list)   # 3MF projects with several plates, also empty ones

    @property
    def n_triangles(self) -> int:
        return sum(p.n_triangles for p in self.parts)

    def used_plates(self) -> list[Plate]:
        """The plates that have something on them."""
        used = {p.plate for p in self.parts}
        return [p for p in self.plates if p.number in used]

    def on_plate(self, number: int) -> "ModelData":
        """The project as if it had only this plate, with its objects where that plate lies alone."""
        plate = next(p for p in self.plates if p.number == number)
        return replace(self, parts=parts_on_plate(self.parts, plate), plates=[], thumbnail=plate.thumbnail,
                       embedded_gcode=[m for m in self.embedded_gcode if _plate_number(m) == number])

    def bounds(self):
        if not self.parts:
            return None
        allv = np.vstack([p.vertices for p in self.parts if len(p.vertices)])
        mn, mx = allv.min(axis=0), allv.max(axis=0)
        return (float(mn[0]), float(mx[0]), float(mn[1]), float(mx[1]), float(mn[2]), float(mx[2]))


def check_points(parts: list[MeshPart], what: str) -> list[MeshPart]:
    """Refuses a model with points at no real position ("not a number", infinite, or absurdly far).
    Points like that which no triangle uses are only left out: some scanners write them for spots
    they could not see."""
    for p in parts:
        # (Looking at the smallest and largest first needs no memory; "not a number" makes both NaN.)
        if not len(p.vertices) or (p.vertices.min() >= -MAX_COORDINATE and p.vertices.max() <= MAX_COORDINATE):
            continue
        with np.errstate(invalid="ignore"):
            good = (np.abs(p.vertices) <= MAX_COORDINATE).all(axis=1)
        if not good[p.faces].all():
            raise ValueError(f"This {what} file is damaged: some of its points have no valid position.")
        p.faces = (np.cumsum(good) - 1)[p.faces]
        p.vertices = p.vertices[good]
        if p.vertex_colors is not None:
            p.vertex_colors = p.vertex_colors[good]
    return parts


def parts_on_plate(parts: list[MeshPart], plate: Plate) -> list[MeshPart]:
    """The objects of one plate, moved from their place in the row of plates to that plate alone."""
    shift = np.array([*plate.origin, 0.0], np.float32)
    return [replace(p, vertices=p.vertices - shift) for p in parts if p.plate == plate.number]


def _plate_number(member: str) -> int:
    """2 for "Metadata/plate_2.gcode"."""
    m = re.search(r"(?i)plate_(\d+)\.", member)
    return int(m.group(1)) if m else 0


# ==========================================================================
# STL
# ==========================================================================
def _is_text_stl(data: bytes) -> bool:
    """Whether an STL is written as text. (A binary one can start with "solid" too.)"""
    head = data[:1024].lower()
    return b"\0" not in head and (b"facet" in head or b"vertex" in head)


def load_stl(path: str, progress: Optional[Callable[[float], None]] = None) -> ModelData:
    """Read binary or ASCII STL into a de-duplicated triangle mesh."""
    with open(path, "rb") as f:
        data = f.read()

    tris = None
    name = None
    if len(data) >= 84:
        n = struct.unpack_from("<I", data, 80)[0]
        size = 84 + n * 50
        # Some programs write a little more after the last triangle. Not every binary file can be
        # told by its size alone then, so a file that is text goes on below.
        if size == len(data) or (n and size < len(data) and not _is_text_stl(data)):
            rec = np.dtype([("n", "<f4", 3), ("v", "<f4", (3, 3)), ("a", "<u2")])
            tris = np.frombuffer(data, dtype=rec, count=n, offset=84)["v"]
        elif n and size > len(data) and not _is_text_stl(data):
            raise ValueError("This STL file is incomplete: it ends before the last of its triangles. "
                             "Download or export it again.")
    if tris is None:
        text = data.decode("utf-8", errors="replace")
        m = re.match(r"\s*solid\s*([^\r\n]*)", text, re.I)
        if m and m.group(1).strip():
            name = m.group(1).strip()
        nums = re.findall(r"vertex\s+(\S+)\s+(\S+)\s+(\S+)", text, re.I)
        if not nums:
            raise ValueError("This STL file contains no triangles (or is not a valid STL).")
        try:
            v = np.array(nums, dtype=np.float32)
        except ValueError:
            raise ValueError("This STL file is damaged: some of its points have no valid position.") from None
        tris = v[: (len(v) // 3) * 3].reshape(-1, 3, 3)

    if progress:
        progress(0.6)
    if len(tris) == 0:
        raise ValueError("This STL file contains no triangles.")

    flat = np.ascontiguousarray(tris.reshape(-1, 3), dtype=np.float32)
    verts, inverse = np.unique(flat, axis=0, return_inverse=True)
    faces = inverse.reshape(-1, 3).astype(np.int64)
    if progress:
        progress(1.0)

    import os
    part_name = name or os.path.splitext(os.path.basename(path))[0]
    return ModelData(parts=check_points([MeshPart(part_name, verts.astype(np.float32), faces)], "STL"))


# ==========================================================================
# 3MF
# ==========================================================================
NS_CORE = "http://schemas.microsoft.com/3dmanufacturing/core/2015/02"
NS_PROD = "http://schemas.microsoft.com/3dmanufacturing/production/2015/06"
NS_RELS = "http://schemas.openxmlformats.org/package/2006/relationships"
C = "{%s}" % NS_CORE
P_PATH = "{%s}path" % NS_PROD


# --------------------------------------------------------------------------
# Tolerant XML parsing
#
# Some slicers write 3MF model files that use a namespace prefix (for
# example "p:" or "slic3rpe:") without declaring it with xmlns:... . Strict
# XML parsers, including Python's, reject that with "unbound prefix".
# Slicers ignore the problem, so we do too: declare any missing prefixes on
# the root element and parse again.
# --------------------------------------------------------------------------
_PREFIX_USE = re.compile(rb"(?:</?|\s)([A-Za-z_][\w.-]*):[A-Za-z_][\w.-]*")
_PREFIX_DECL = re.compile(rb"xmlns:([A-Za-z_][\w.-]*)\s*=")
_ROOT_TAG = re.compile(rb"<(?![?!])[A-Za-z_][\w.:-]*")
KNOWN_PREFIXES = {b"p": NS_PROD.encode()}


def _parse_xml(data: bytes) -> ET.Element:
    try:
        return ET.fromstring(data)
    except ET.ParseError as e:
        if "unbound prefix" not in str(e):
            raise
    declared = set(_PREFIX_DECL.findall(data))
    used = set(_PREFIX_USE.findall(data))
    missing = sorted(used - declared - {b"xml", b"xmlns", b"http", b"https", b"urn"})
    m = _ROOT_TAG.search(data)
    if not missing or not m:
        raise ValueError("The 3MF file contains invalid XML that could not be repaired.")
    decl = b"".join(
        b' xmlns:' + pfx + b'="' + KNOWN_PREFIXES.get(pfx, b"urn:printview3d:undeclared:" + pfx) + b'"'
        for pfx in missing
    )
    return ET.fromstring(data[:m.end()] + decl + data[m.end():])


def _path_attr(el) -> Optional[str]:
    """The production-extension 'path' attribute, whatever its namespace."""
    v = el.get(P_PATH)
    if v:
        return v
    for k, val in el.attrib.items():
        if k.endswith("}path"):
            return val
    return None

UNIT_SCALE = {
    "micron": 0.001, "millimeter": 1.0, "centimeter": 10.0,
    "inch": 25.4, "foot": 304.8, "meter": 1000.0,
}


def _parse_transform(s: Optional[str], scale: float = 1.0) -> np.ndarray:
    """3MF transform: 12 numbers, row-vector convention -> 4x4 matrix. How far it moves is in the unit
    of the file it is written in: scale is that unit in millimetres."""
    m = np.eye(4)
    if not s:
        return m
    try:
        v = [float(t) for t in s.split()]
    except ValueError:
        return m
    if len(v) != 12:
        return m
    m[0, :3] = v[0:3]
    m[1, :3] = v[3:6]
    m[2, :3] = v[6:9]
    m[3, :3] = [t * scale for t in v[9:12]]
    return m


def _norm(p: str) -> str:
    return p.lstrip("/")


def _find_root_model(z: SafeZip) -> str:
    try:
        rels = _parse_xml(zipsafe.read(z, "_rels/.rels", zipsafe.MAX_SMALL_BYTES))
        for r in rels.iter("{%s}Relationship" % NS_RELS):
            if r.get("Type", "").endswith("/3dmodel"):
                return _norm(r.get("Target", ""))
    except KeyError:
        pass
    for name in z.namelist():
        if name.lower().endswith(".model") and name.lower().startswith("3d/"):
            return name
    raise ValueError("No 3D model found inside this 3MF file.")


def _mesh_arrays(mesh_el) -> tuple[np.ndarray, np.ndarray]:
    vs = mesh_el.find(C + "vertices")
    ts = mesh_el.find(C + "triangles")
    if vs is None or ts is None:
        return np.zeros((0, 3), np.float32), np.zeros((0, 3), np.int64)
    try:
        verts = np.array([(v.get("x"), v.get("y"), v.get("z")) for v in vs.iter(C + "vertex")], dtype=np.float64)
        faces = np.array([(t.get("v1"), t.get("v2"), t.get("v3")) for t in ts.iter(C + "triangle")], dtype=np.int64)
    except (TypeError, ValueError, OverflowError):
        raise ValueError("This 3MF file contains a mesh with missing or invalid numbers.") from None
    if verts.size == 0 or faces.size == 0:
        return np.zeros((0, 3), np.float32), np.zeros((0, 3), np.int64)
    verts, faces = verts.reshape(-1, 3), faces.reshape(-1, 3)
    # Every triangle must use vertices that exist. The 3D engine does not check this itself: a
    # triangle pointing outside the vertex list made the whole program crash.
    if faces.min() < 0 or faces.max() >= len(verts):
        raise ValueError("This 3MF file refers to vertices that do not exist.")
    return verts, faces


# --------------------------------------------------------------------------
# Part types written by slicers
#
# A slicer project can hold more than printable geometry: modifiers (a box
# that changes settings inside it), negative parts (cut away from the model)
# and support blockers / enforcers. They are stored as ordinary meshes, and
# the slicer records what each one is in its own settings file:
#   - Creality Print, OrcaSlicer, Bambu Studio: Metadata/model_settings.config
#     <object id="..."><part id="..." subtype="normal_part | modifier_part |
#     negative_part | support_blocker | support_enforcer">, where the object id
#     is the build item's object and the part id the component's object.
#   - PrusaSlicer / SuperSlicer: Metadata/Slic3r_PE_model.config
#     <object id="..."><volume firstid=".." lastid=".."> with a "volume_type"
#     (ModelPart, ParameterModifier, NegativeVolume, SupportBlocker,
#     SupportEnforcer) or the older "modifier" = 1, as triangle ranges of the
#     object's single mesh.
#   - The 3MF core itself: <object type="support"> or type="other".
# --------------------------------------------------------------------------
NON_MODEL_TYPES = ("support", "other")


@dataclass
class _SlicerParts:
    names: dict = field(default_factory=dict)       # build object id -> name
    subtypes: dict = field(default_factory=dict)    # (object id, part id) -> subtype
    keep_ranges: dict = field(default_factory=dict)  # object id -> [(first, last)] model-part triangles
    plates: list = field(default_factory=list)      # [Plate], when the project has several
    on_plate: dict = field(default_factory=dict)    # (build object id, how many-th copy) -> plate number


MAX_PLATES = 100                     # slicers stop at 36


def _read_plates(root: ET.Element, sp: _SlicerParts) -> None:
    """The plates in model_settings.config: <plate> with its number ("plater_id"), its name and a
    <model_instance> for each object on it, which names the object and which copy of it."""
    def values(el) -> dict:
        return {md.get("key"): md.get("value") or "" for md in el.findall("metadata")}

    plates = root.findall("plate")
    if not 2 <= len(plates) <= MAX_PLATES:
        return
    found, on_plate = [], {}
    for i, el in enumerate(plates):
        info = values(el)
        number = int(info.get("plater_id") or i + 1)
        found.append(Plate(number, info.get("plater_name", "").strip()))
        for inst in el.findall("model_instance"):
            v = values(inst)
            on_plate[(v.get("object_id"), int(v.get("instance_id") or 0))] = number
    sp.plates, sp.on_plate = sorted(found, key=lambda p: p.number), on_plate


def _place_plates(plates: list[Plate], bed: Optional[tuple]) -> None:
    """Where each plate lies. Slicers put them in rows, as many in a row as there are rows (or
    more), with a fifth of a plate between them; the objects' positions count from the first one."""
    if not bed:
        return
    columns = math.ceil(math.sqrt(len(plates)))
    width, depth = 1.2 * (bed[1] - bed[0]), 1.2 * (bed[3] - bed[2])
    for i, p in enumerate(plates):
        p.origin = (i % columns * width, -(i // columns) * depth)


def _read_slicer_parts(z: SafeZip, lower: dict) -> _SlicerParts:
    sp = _SlicerParts()
    name = lower.get("metadata/model_settings.config")
    if name:
        try:
            root = _parse_xml(zipsafe.read(z, name, zipsafe.MAX_SMALL_BYTES))
            for obj in root.iter("object"):
                oid = obj.get("id")
                for md in obj.findall("metadata"):
                    if md.get("key") == "name" and md.get("value"):
                        sp.names[oid] = md.get("value")
                for part in obj.iter("part"):
                    sp.subtypes[(oid, part.get("id"))] = part.get("subtype") or "normal_part"
            _read_plates(root, sp)
        except (ET.ParseError, ValueError):
            pass
    name = lower.get("metadata/slic3r_pe_model.config")
    if name:
        try:
            root = _parse_xml(zipsafe.read(z, name, zipsafe.MAX_SMALL_BYTES))
            for obj in root.iter("object"):
                oid = obj.get("id")
                keep, any_volume = [], False
                for md in obj.findall("metadata"):
                    if md.get("key") == "name" and md.get("value"):
                        sp.names.setdefault(oid, md.get("value"))
                for vol in obj.iter("volume"):
                    any_volume = True
                    meta = {md.get("key"): md.get("value") for md in vol.iter("metadata")}
                    vtype = meta.get("volume_type")
                    if vtype is None:
                        vtype = "ParameterModifier" if meta.get("modifier") == "1" else "ModelPart"
                    if vtype == "ModelPart":
                        try:
                            keep.append((int(vol.get("firstid")), int(vol.get("lastid"))))
                        except (TypeError, ValueError):
                            pass
                if any_volume:
                    sp.keep_ranges[oid] = keep
        except (ET.ParseError, ValueError):
            pass
    return sp


def _in_ranges(ranges: list[tuple[int, int]], n: int) -> np.ndarray:
    """For each of n triangles, whether it is in one of the (first, last) ranges."""
    steps = np.zeros(n + 1, np.int64)               # +1 where a range starts, -1 after its end
    for first, last in ranges:
        first, end = max(first, 0), min(last + 1, n)
        if first < end:
            steps[first] += 1
            steps[end] -= 1
    return np.cumsum(steps[:n]) > 0


def _read_3mf_objects(z: SafeZip, raw: bool = False,
                      progress: Optional[Callable[[float], None]] = None):
    """Read the build items of a 3MF as MeshParts, in millimetres and placed
    on the plate. raw=True leaves out modifiers, negative parts and support blockers /
    enforcers (see above); the viewer shows everything (raw=False).

    Returns (objects, root element of the main model, {lowercase name: zip name}, plates)."""
    names = z.namelist()
    lower = {n.lower(): n for n in names}
    root_path = _find_root_model(z)
    slicer = _read_slicer_parts(z, lower)   # object names (both) and part types (raw only)

    parts_cache: dict[str, tuple[dict, float, ET.Element]] = {}

    def get_part(part_path: str):
        part_path = _norm(part_path)
        if part_path not in parts_cache:
            real = lower.get(part_path.lower(), part_path)
            root = _parse_xml(zipsafe.read(z, real))
            scale = UNIT_SCALE.get(root.get("unit", "millimeter"), 1.0)
            objects = {}
            res = root.find(C + "resources")
            if res is not None:
                for obj in res.iter(C + "object"):
                    objects[obj.get("id")] = obj
            parts_cache[part_path] = (objects, scale, root)
        return parts_cache[part_path]

    # Counted over the whole file: a crafted one can make every object place several others, level
    # after level, which is millions of millions and never finishes.
    placed = Placed("3MF")
    on_path: set[tuple[str, Optional[str]]] = set()     # the objects being placed right now
    meshes: dict[tuple[str, Optional[str]], tuple] = {}  # an object placed many times is read once
    n_vertices = 0                                      # of the build item being collected

    def collect(part_path, obj_id, matrix, out_v, out_f, top_id, depth=0):
        nonlocal n_vertices
        placed.add(objects=1)               # first: also what is left out below takes time
        if depth > 16:
            return
        key = (_norm(part_path).lower(), obj_id)
        if key in on_path:                  # an object that contains itself: the spec forbids it
            return
        objects, scale, _ = get_part(part_path)
        obj = objects.get(obj_id)
        if obj is None:
            return
        if raw:     # the viewer shows everything, as the slicer does
            if obj.get("type", "model") in NON_MODEL_TYPES:
                return
            if depth > 0 and slicer.subtypes.get((top_id, obj_id), "normal_part") != "normal_part":
                return
        mesh = obj.find(C + "mesh")
        if mesh is not None:
            if key not in meshes:
                meshes[key] = _mesh_arrays(mesh)
            v, f = meshes[key]
            if raw and depth == 0 and _norm(part_path) == _norm(root_path) and obj_id in slicer.keep_ranges:
                f = f[_in_ranges(slicer.keep_ranges[obj_id], len(f))]
            if len(v) and len(f):
                placed.add(vertices=len(v), triangles=len(f))
                v = v * scale
                vh = np.hstack([v, np.ones((len(v), 1))])
                v = (vh @ matrix)[:, :3]
                if np.linalg.det(matrix[:3, :3]) < 0:
                    f = f[:, ::-1]                      # mirrored: keep the outside facing out
                out_f.append(f + n_vertices)
                out_v.append(v.astype(np.float32))
                n_vertices += len(v)
        comps = obj.find(C + "components")
        if comps is not None:
            on_path.add(key)
            try:
                for c in comps.iter(C + "component"):
                    sub_path = _path_attr(c) or part_path
                    m = _parse_transform(c.get("transform"), scale) @ matrix
                    collect(sub_path, c.get("objectid"), m, out_v, out_f, top_id, depth + 1)
            finally:
                on_path.discard(key)

    objects, root_scale, root = get_part(root_path)
    build = root.find(C + "build")
    items = list(build.iter(C + "item")) if build is not None else []
    if not items:   # Some exporters omit <build>: show every mesh object.
        items = [ET.Element("item", {"objectid": oid}) for oid in objects]

    found = []
    copies: dict[Optional[str], int] = {}               # of each object, placed so far
    for i, item in enumerate(items):
        if progress:
            progress(0.1 + 0.8 * i / max(1, len(items)))
        item_path = _path_attr(item) or root_path
        oid = item.get("objectid")
        copy = copies.get(oid, 0)
        copies[oid] = copy + 1
        out_v, out_f = [], []
        n_vertices = 0
        collect(item_path, oid, _parse_transform(item.get("transform"), root_scale), out_v, out_f, oid)
        if not out_v:
            continue
        obj_el = get_part(item_path)[0].get(oid)
        name = ((obj_el.get("name") if obj_el is not None else None)
                or slicer.names.get(oid) or f"Object {i + 1}")
        found.append(MeshPart(name, np.vstack(out_v), np.vstack(out_f),
                              printable=item.get("printable", "1").strip().lower() not in ("0", "false"),
                              plate=slicer.on_plate.get((oid, copy), 0)))
    return found, root, lower, slicer.plates


def read_3mf_for_export(path: str, progress: Optional[Callable[[float], None]] = None) -> list[MeshPart]:
    """The objects of a 3MF as raw geometry for STL export: printable parts only (no
    modifiers, negative parts or support blockers / enforcers), no colours or settings,
    in millimetres and placed as in the file."""
    with SafeZip(path) as z:
        found = _read_3mf_objects(z, raw=True, progress=progress)[0]
    if progress:
        progress(1.0)
    return check_points(found, "3MF")


MAX_PLATE_PICTURE = 8 * 1024 ** 2    # each plate's picture is kept while the project is open


def _picture(z: SafeZip, name: str, limit: int = zipsafe.MAX_SMALL_BYTES) -> Optional[bytes]:
    """An embedded preview picture, or None when it is unreasonably large."""
    try:
        return zipsafe.read(z, name, limit)
    except ValueError:
        return None


def _3mf_picture(z: SafeZip, names: list[str]) -> Optional[bytes]:
    """A 3MF project's preview picture (the first plate's, if there are several)."""
    lower = {n.lower(): n for n in names}
    for cand in ("metadata/plate_1.png", "metadata/thumbnail.png", "metadata/top_1.png"):
        if cand in lower:
            return _picture(z, lower[cand])
    for n in names:
        nl = n.lower()
        if (nl.startswith("metadata/") or nl.startswith("thumbnails/")) and nl.endswith((".png", ".jpg", ".jpeg")):
            return _picture(z, n)
    return None


def read_3mf_thumbnail(path: str) -> Optional[bytes]:
    """Only the preview picture of a 3MF file (for the start page), not its objects."""
    with SafeZip(path) as z:
        return _3mf_picture(z, z.namelist())


def load_3mf(path: str, progress: Optional[Callable[[float], None]] = None) -> ModelData:
    """A 3MF file. One with only sliced G-code (Bambu Studio's .gcode.3mf) has no parts: see
    load_sliced_plate."""
    with SafeZip(path) as z:
        names = z.namelist()
        parts, root, lower, plates = _read_3mf_objects(z, raw=False, progress=progress)
        meta = {}
        for md in root.iter(C + "metadata"):
            n = md.get("name")
            if n in ("Title", "Designer", "Application", "Description") and (md.text or "").strip():
                meta[{"Application": "Created with"}.get(n, n)] = md.text.strip()

        check_points(parts, "3MF")
        gcodes = sorted((n for n in names if re.match(r"(?i)metadata/plate_\d+\.gcode$", n)), key=_plate_number)
        if not parts and not gcodes:
            raise ValueError("This 3MF file contains no printable objects.")

        # ---- slicer project settings (Creality Print / Orca / Bambu) ----
        bed = None
        cfg_name = lower.get("metadata/project_settings.config")
        if cfg_name:
            try:
                cfg = json.loads(zipsafe.read(z, cfg_name, zipsafe.MAX_SMALL_BYTES).decode("utf-8", "replace"))

                def first(v):
                    return v[0] if isinstance(v, list) and v else v

                for key, label in (("printer_model", "Printer"),
                                   ("printer_settings_id", "Printer profile"),
                                   ("print_settings_id", "Process profile"),
                                   ("layer_height", "Layer height"),
                                   ("nozzle_diameter", "Nozzle"),
                                   ("filament_type", "Filament type"),
                                   ("filament_settings_id", "Filament profile")):
                    val = first(cfg.get(key))
                    if val not in (None, ""):
                        meta.setdefault(label, str(val))
                if cfg.get("printable_area"):
                    bed = parse_bed_shape(cfg["printable_area"])
            except (ValueError, KeyError):
                pass

        _place_plates(plates, bed)
        for p in plates:
            if picture := lower.get(f"metadata/plate_{p.number}.png"):
                p.thumbnail = _picture(z, picture, MAX_PLATE_PICTURE)
        thumb = _3mf_picture(z, names)

    if progress:
        progress(1.0)
    return ModelData(parts=parts, meta=meta, bed=bed, thumbnail=thumb, embedded_gcode=gcodes,
                     plates=plates)


def read_embedded_gcode(path: str, member: str) -> str:
    with SafeZip(path) as z:
        return zipsafe.read(z, member).decode("utf-8", errors="replace")


def load_sliced_plate(path: str, project: ModelData, member: str = "",
                      progress: Optional[Callable[[float], None]] = None) -> GcodeData:
    """The toolpaths of a sliced 3MF without objects: one plate of it (the first by default)."""
    member = member or project.embedded_gcode[0]
    g = parse_gcode_text(read_embedded_gcode(path, member), progress)
    with SafeZip(path) as z:
        picture = re.sub(r"(?i)\.gcode$", ".png", member).lower()
        picture = next((n for n in z.namelist() if n.lower() == picture), None)
        g.thumbnail = (_picture(z, picture) if picture else None) or g.thumbnail
        for key, value in _slice_info(z).get(_plate_number(member), {}).items():
            g.meta.setdefault(key, value)
    g.bed = g.bed or project.bed
    for key, value in project.meta.items():
        g.meta.setdefault(key, value)
    g.sliced_plates, g.sliced_plate = list(project.embedded_gcode), member
    if len(g.sliced_plates) > 1:
        # Keep just the shared settings and member names for the next plate.
        g.sliced_project = replace(project, plates=[], parts=[], thumbnail=None)
    else:  # With several plates, the project preview can belong to a different plate.
        g.thumbnail = g.thumbnail or project.thumbnail
    return g


def _slice_info(z: SafeZip) -> dict[int, dict]:
    """Print time and filament weight of each plate, from Bambu Studio's slice_info.config."""
    name = next((n for n in z.namelist() if n.lower() == "metadata/slice_info.config"), None)
    out: dict[int, dict] = {}
    if name is None:
        return out
    try:
        for plate in _parse_xml(zipsafe.read(z, name, zipsafe.MAX_SMALL_BYTES)).iter("plate"):
            v = {md.get("key"): md.get("value") or "" for md in plate.findall("metadata")}
            info = out[int(v.get("index") or 1)] = {}
            if float(v.get("prediction") or 0) > 0:
                info["Print time"] = _format_seconds(float(v["prediction"]))
            if float(v.get("weight") or 0) > 0:
                info["Filament (g)"] = v["weight"]
    except (ET.ParseError, ValueError, OverflowError):
        pass
    return out


# ==========================================================================
# Writing STL
# ==========================================================================
STL_HEADER = b"PrintView3D export"


def write_binary_stl(parts: list[MeshPart], path: str) -> str:
    """Write the parts as one binary STL: triangles with facet normals, coordinates as they
    are (millimetres), nothing else (no colours, names or settings)."""
    if parts:
        tris = np.concatenate([p.vertices[p.faces].astype(np.float32) for p in parts if len(p.faces)]
                              or [np.zeros((0, 3, 3), np.float32)])
    else:
        tris = np.zeros((0, 3, 3), np.float32)
    rec = np.zeros(len(tris), dtype=[("n", "<f4", 3), ("v", "<f4", (3, 3)), ("a", "<u2")])
    rec["v"] = tris
    if len(tris):
        t = tris.astype(np.float64)
        n = np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0])
        length = np.linalg.norm(n, axis=1)
        ok = length > 0
        n[ok] /= length[ok, None]
        n[~ok] = 0.0
        rec["n"] = n
    folder = os.path.dirname(os.path.abspath(path))
    os.makedirs(folder, exist_ok=True)
    with replacing(path) as f:
        # A binary STL header must not start with "solid" (that marks an ASCII STL).
        f.write(STL_HEADER.ljust(80, b" "))
        f.write(np.uint32(len(tris)).astype("<u4").tobytes())
        f.write(rec.tobytes())
    return path


_BAD_FILE_CHARS = re.compile(r'[<>:"/\\|?*\x00-\x1f]')


def safe_file_name(name: str, fallback: str = "object") -> str:
    """An object name made safe as a file name on Windows, Linux and macOS."""
    s = _BAD_FILE_CHARS.sub("_", name or "").strip().rstrip(". ")
    if s.lower().endswith(".stl"):
        s = s[:-4].rstrip(". ")
    if not s:
        s = fallback
    elif reserved_on_windows(s):
        stem, dot, rest = s.partition(".")
        s = stem + "_" + dot + rest
    return s[:120]


def stl_file_names(names: list[str]) -> list[str]:
    """One distinct "<name>.stl" per object; repeated names get " (2)", " (3)", ..."""
    out, used = [], set()
    for name in names:
        base = safe_file_name(name)
        cand, k = base, 2
        while cand.lower() in used:
            cand = f"{base} ({k})"
            k += 1
        used.add(cand.lower())
        out.append(cand + ".stl")
    return out
