"""Measure -> Faces (#102): pick flat faces, and the distance between parallel ones."""
import math
import os

import numpy as np
import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from printview3d.ui import measure as ms  # noqa: E402
from printview3d.ui import measure_faces as mf  # noqa: E402

from test_measure import CUBE, _click, _measuring, _patch_iren, _screen, app, window  # noqa: E402,F401


# ------------------------------------------------------------ geometry (no window)
def _mesh(poly):
    import pyvista as pv
    m = poly.triangulate().clean() if isinstance(poly, pv.PolyData) else poly
    return mf.FaceMesh(np.asarray(m.points), m.faces.reshape(-1, 4)[:, 1:]), m


def _face(fm, m, point):
    return fm.face(int(m.find_closest_cell(point)))


def _rounded_box(w, d, h, r, n=8):
    """A box w x d x h with its vertical edges rounded (radius r): no sharp corner to click."""
    import pyvista as pv
    pts = []
    for cx, cy, a0 in ((w - r, d - r, 0), (r, d - r, 90), (r, r, 180), (w - r, r, 270)):
        for k in range(n + 1):
            a = math.radians(a0 + 90 * k / n)
            pts.append((cx + r * math.cos(a), cy + r * math.sin(a), 0.0))
    base = pv.PolyData(np.array(pts), faces=[len(pts)] + list(range(len(pts))))
    return base.extrude((0, 0, h), capping=True)


def _step_block():
    """An L-shaped block: 40 long (x), 20 deep (y); the left half 10 high, the right half 20."""
    import pyvista as pv
    prof = np.array([(0, 0), (40, 0), (40, 20), (20, 20), (20, 10), (0, 10)], dtype=float)   # (x, z)
    pts = np.array([(x, 0.0, z) for x, z in prof])
    base = pv.PolyData(pts, faces=[len(pts)] + list(range(len(pts))))
    return base.extrude((0, 20, 0), capping=True).triangulate().clean()


def test_a_face_is_every_flat_triangle_around_the_click():
    fm, m = _mesh(_rounded_box(40, 30, 20, 4))
    top = _face(fm, m, (20, 15, 20))
    tri_top = sum(1 for c in m.cell_normals if c[2] > 0.99)
    assert len(top.tris) == tri_top                                    # the whole top, not one triangle
    assert np.allclose(np.abs(top.normal), (0, 0, 1), atol=1e-9)
    assert top.area == pytest.approx(40 * 30 - (4 - math.pi) * 16, rel=0.01)   # rounded corners


def test_the_face_stops_at_a_rounded_edge():
    fm, m = _mesh(_rounded_box(40, 30, 20, 4))
    side = _face(fm, m, (0, 15, 10))
    assert np.allclose(np.abs(side.normal), (1, 0, 0), atol=1e-9)
    xs = fm.points[fm.tris[side.tris]][..., 0]
    assert np.allclose(xs, 0.0)                                         # none of the rounding


def test_distance_between_parallel_faces():
    fm, m = _mesh(_rounded_box(40, 30, 20, 4))
    a, b = _face(fm, m, (0, 15, 10)), _face(fm, m, (40, 15, 10))
    r = mf.between(a, b, on_b=(40, 15, 10))
    assert r["parallel"] and r["angle"] == pytest.approx(0, abs=1e-6)
    assert r["distance"] == pytest.approx(40.0)
    p, q = r["line"]
    assert np.linalg.norm(p - q) == pytest.approx(40.0)
    assert np.allclose(p, (40, 15, 10)) and np.allclose(q, (0, 15, 10))  # straight across from the click


def test_off_the_axes():
    """Tilted 30° and 20°: still 25 mm thick (the deltas trick of #102 doesn't work here)."""
    import pyvista as pv
    box = pv.Box(bounds=(0, 60, 0, 40, 0, 25)).triangulate().rotate_z(30, inplace=False).rotate_x(20, inplace=False)
    fm, m = _mesh(box)
    up = np.array([0, -math.sin(math.radians(20)), math.cos(math.radians(20))])
    top, bot = int(np.argmax(fm.normals @ up)), int(np.argmin(fm.normals @ up))
    assert mf.between(fm.face(top), fm.face(bot))["distance"] == pytest.approx(25.0, abs=1e-6)


def test_angle_is_the_smaller_one():
    fm, m = _mesh(_rounded_box(40, 30, 20, 4))
    side, top = _face(fm, m, (0, 15, 10)), _face(fm, m, (20, 15, 20))
    r = mf.between(side, top)
    assert not r["parallel"] and r["angle"] == pytest.approx(90.0)
    assert "distance" not in r


def test_rough_mesh_with_no_shared_points():
    """Like a poor export: every triangle has its own copy of its corners, and the surface is
    uneven (0.02 mm). The top is still picked as a whole and measured."""
    import pyvista as pv
    rng = np.random.default_rng(1)
    box = pv.Box(bounds=(0, 50, 0, 50, 0, 10), level=20).triangulate()
    tris = box.faces.reshape(-1, 4)[:, 1:]
    pts = (np.asarray(box.points) + rng.normal(0, 0.02, (box.n_points, 3)))[tris].reshape(-1, 3)
    fm = mf.FaceMesh(pts, np.arange(len(pts)).reshape(-1, 3))
    cen = pts.reshape(-1, 3, 3).mean(axis=1)
    top = fm.face(int(np.argmin(np.linalg.norm(cen - (25, 25, 10), axis=1))))
    bot = fm.face(int(np.argmin(np.linalg.norm(cen - (25, 25, 0), axis=1))))
    on_top = int(((cen[:, 2] > 9.9)).sum())
    assert len(top.tris) == on_top
    r = mf.between(top, bot)
    assert r["parallel"] and r["distance"] == pytest.approx(10.0, abs=0.01) and r["angle"] < 0.5


def test_a_triangle_of_no_size_is_no_face():
    fm = mf.FaceMesh(np.array([(0, 0, 0), (1, 0, 0), (2, 0, 0)], float), np.array([[0, 1, 2]]))
    assert fm.face(0) is None


def test_values_written_next_to_two_faces():
    fm, m = _mesh(_rounded_box(40, 30, 20, 4))
    a, b = _face(fm, m, (0, 15, 10)), _face(fm, m, (40, 15, 10))
    s = ms.shape_of("faces", [(0, 15, 10), (40, 15, 10)], faces=[a, b])
    assert s.values["distance"] == pytest.approx(40.0) and s.label[1] == "40.00 mm"
    assert len(s.dist_lines) == 1 and s.lines == []            # clicked straight opposite: no extensions
    side, top = a, _face(fm, m, (20, 15, 20))
    s = ms.shape_of("faces", [(0, 15, 10), (20, 15, 20)], faces=[side, top])
    assert not s.values["parallel"] and s.values["other_angle"] == pytest.approx(90.0)
    assert "90.0" in s.label[1] and s.dist_lines == []


def test_slightly_off_parallel_says_so():
    a = mf.Face(np.zeros(3), np.array([0, 0, 1.0]), 1.0, np.array([0]), 0)
    t = math.radians(0.3)
    b = mf.Face(np.array([0, 0, 12.4]), np.array([0, math.sin(t), math.cos(t)]), 1.0, np.array([1]), 0)
    r = mf.between(a, b)
    assert r["parallel"] and r["angle"] == pytest.approx(0.3)
    assert ms.faces_text(r) == "12.40 mm  ·  0.3° off parallel"


# ------------------------------------------------------------ in the window
def _faces_on(w, tmp_path, mesh=None):
    path = str(tmp_path / "step.stl")
    (mesh if mesh is not None else _step_block()).save(path)
    w.load_sync(path)
    w.plotter.ren_win.SetSize(800, 600)
    w.scene.set_view("iso", render=True)
    w.choose_measure_mode("faces")
    w.plotter.render()
    return w.measure


LOW, HIGH = (8.0, 10.0, 10.0), (30.0, 10.0, 20.0)      # the two top faces of the step block


def test_two_parallel_faces_in_the_window(window, tmp_path):
    w = window
    m = _faces_on(w, tmp_path)
    assert w.measure_actions["faces"].isChecked()
    _click(w, LOW)
    assert len(m.items) == 1 and len(m.items[0].faces) == 1
    assert m._face_actor.GetVisibility() and m._face_poly.GetNumberOfCells() > 0   # the face lights up
    _click(w, HIGH)
    v = m.current_values()
    assert v["kind"] == "faces" and v["parallel"]
    assert v["distance"] == pytest.approx(10.0, abs=1e-6)
    assert m.label_texts == ["10.00 mm"]
    # The two tops don't overlap: the line across, and each click joined to it along its face.
    assert m._lines_poly.GetNumberOfLines() == 3


def test_two_faces_at_an_angle_in_the_window(window, tmp_path):
    w = window
    m = _faces_on(w, tmp_path)
    _click(w, HIGH)                                     # a top ...
    _click(w, (30.0, 0.0, 10.0))                        # ... and the front
    v = m.current_values()
    assert not v["parallel"] and v["angle"] == pytest.approx(90.0)
    assert m.label_texts and "90.0" in m.label_texts[0]


def test_the_same_face_twice_measures_nothing(window, tmp_path):
    w = window
    m = _faces_on(w, tmp_path)
    _click(w, LOW)
    _click(w, (4.0, 16.0, 10.0))                        # elsewhere on the same face
    assert len(m.items) == 1 and not m.items[0].complete


def test_face_points_cant_be_dragged_but_can_be_deleted(window, tmp_path):
    w = window
    m = _faces_on(w, tmp_path)
    _click(w, LOW)
    _click(w, HIGH)
    assert not m.grab(*_screen(w, LOW))                 # a left-drag there turns the view
    assert m.remove_at(*_screen(w, LOW))
    assert m.items == [] and m._face_poly.GetNumberOfCells() == 0


def test_faces_are_hidden_with_measure_off_and_back_on(window, tmp_path):
    w = window
    m = _faces_on(w, tmp_path)
    _click(w, LOW)
    _click(w, HIGH)
    w.act_measure.setChecked(False)
    assert not m._face_actor.GetVisibility() and len(m.items) == 1          # kept (#94), not shown
    w.act_measure.setChecked(True)
    assert m._face_actor.GetVisibility() and m.current_values()["distance"] == pytest.approx(10.0)


def test_another_model_drops_the_faces(window, tmp_path):
    w = window
    m = _faces_on(w, tmp_path)
    _click(w, LOW)
    _click(w, HIGH)
    w.load_sync(CUBE)
    assert m.items == [] and m._face_meshes == {}
    w.plotter.render()
    assert not m._face_actor.GetVisibility() or m._face_poly.GetNumberOfCells() == 0


def test_faces_hover_does_not_snap(window, tmp_path):
    w = window
    m = _faces_on(w, tmp_path)
    sx, sy = _screen(w, (20.0, 0.0, 20.0))              # a corner: no snapping in Faces
    m.hover(sx + 3, sy - 3)
    assert m.hover_kind == "free"


def test_switching_kind_drops_a_half_done_faces_measurement(window, tmp_path):
    w = window
    m = _faces_on(w, tmp_path)
    _click(w, LOW)
    w.choose_measure_mode("distance")
    assert m.items == []
    _click(w, LOW)
    _click(w, HIGH)
    assert m.items[0].kind == "distance"


def test_faces_hint_key_and_icon(window, tmp_path):
    w = window
    _faces_on(w, tmp_path)
    assert any("two flat faces" in t for t in w.hints.texts)
    assert w.measure_actions["faces"].shortcut().toString() == "E"
    assert not w.measure_actions["faces"].icon().isNull()
    assert w.settings.get("measure_mode") == "faces"


def test_right_click_deletes_a_faces_measurement(window, tmp_path, monkeypatch):
    w = window
    m = _faces_on(w, tmp_path)
    _click(w, LOW)
    _click(w, HIGH)
    pos = [_screen(w, HIGH)]
    _patch_iren(w, monkeypatch, pos)
    w.controls._right_down()
    w.controls._button_up()
    assert m.items == []


def test_inside_out_mesh_measures_the_same():
    """Some poor exports have every triangle facing in. The faces, and the distance, are the same."""
    fm, m = _mesh(_rounded_box(40, 30, 20, 4))
    inside_out = mf.FaceMesh(fm.points, fm.tris[:, ::-1])
    a, b = _face(inside_out, m, (0, 15, 10)), _face(inside_out, m, (40, 15, 10))
    assert mf.between(a, b)["distance"] == pytest.approx(40.0)
    assert len(a.tris) == len(_face(fm, m, (0, 15, 10)).tris)


def test_the_lit_face_is_drawn_on_both_sides(window, tmp_path):
    """So it also shows on an inside-out mesh, whose faces point into the model."""
    w = window
    m = _faces_on(w, tmp_path)
    _click(w, LOW)
    face = m.items[0].faces[0]
    assert m._face_poly.GetNumberOfCells() == 2 * len(face.tris)


# ------------------------------------------------------------ part 2: the angle between faces
def _v_block(spread=40.0, thick=8.0, arm=50.0, depth=15.0):
    """A V of two arms `thick` mm thick, `spread` degrees apart (the example in #102)."""
    import pyvista as pv
    a = math.radians(spread / 2)
    outer_r = (arm * math.sin(a) + thick / 2 * math.cos(a), arm * math.cos(a) - thick / 2 * math.sin(a))
    inner_r = (arm * math.sin(a) - thick / 2 * math.cos(a), arm * math.cos(a) + thick / 2 * math.sin(a))
    notch = (0.0, thick / 2 / math.sin(a))
    base_r = (thick / 2 / math.cos(a), 0.0)
    outline = [(-base_r[0], 0.0), base_r, outer_r, inner_r, notch, (-inner_r[0], inner_r[1]), (-outer_r[0], outer_r[1])]
    pts = np.array([(x, y, 0.0) for x, y in outline])
    return pv.PolyData(pts, faces=[len(pts)] + list(range(len(pts)))).extrude((0, 0, depth), capping=True)


def _draft_block(draft=2.0, w=40.0, h=30.0):
    import pyvista as pv
    d = h * math.tan(math.radians(draft))
    bot = [(0, 0), (w, 0), (w, w), (0, w)]
    top = [(d, d), (w - d, d), (w - d, w - d), (d, w - d)]
    pts = np.array([(x, y, 0.0) for x, y in bot] + [(x, y, h) for x, y in top])
    faces = [4, 3, 2, 1, 0, 4, 4, 5, 6, 7, 4, 0, 1, 5, 4, 4, 1, 2, 6, 5, 4, 2, 3, 7, 6, 4, 3, 0, 4, 7]
    return pv.PolyData(pts, faces=faces)


def _side(fm, normal):
    return fm.face(int(np.argmax(fm.normals @ np.asarray(normal, dtype=np.float32))))


def test_the_v_of_the_issue_gives_40_degrees():
    """Left side of the left arm and left side of the right arm: the smaller angle, 40°."""
    fm, m = _mesh(_v_block())
    a = math.radians(20)
    left_left = _side(fm, (-math.cos(a), -math.sin(a), 0))
    right_left = _side(fm, (-math.cos(a), math.sin(a), 0))
    r = mf.between(left_left, right_left)
    assert not r["parallel"] and r["angle"] == pytest.approx(40.0)
    assert ms.faces_text(r) == "40.0°\n140.0° on the other side"


def test_a_draft_reads_as_from_square():
    fm, m = _mesh(_draft_block(2.0))
    front, bottom = _side(fm, (0, -1, math.tan(math.radians(2)))), _side(fm, (0, 0, -1))
    r = mf.between(front, bottom)
    assert r["angle"] == pytest.approx(88.0)
    assert ms.faces_text(r) == "88.0°  (2.0° from square)\n92.0° on the other side"


def test_square_faces_say_just_90():
    fm, m = _mesh(_rounded_box(40, 30, 20, 4))
    r = mf.between(_face(fm, m, (0, 15, 10)), _face(fm, m, (20, 15, 20)))
    assert ms.faces_text(r) == "90.0°"


def test_the_corner_is_where_the_faces_meet():
    fm, m = _mesh(_draft_block(2.0))
    front, bottom = _side(fm, (0, -1, math.tan(math.radians(2)))), _side(fm, (0, 0, -1))
    g = mf.meeting(front, bottom, on_a=(20, 0.5, 15), on_b=(20, 20, 0))
    c = g["corner"]
    assert c[1] == pytest.approx(0.0, abs=1e-6) and c[2] == pytest.approx(0.0, abs=1e-6)   # the bottom front edge
    assert c[0] == pytest.approx(20.0)                                  # level with the clicks
    assert np.dot(g["dir_a"], (0, 0, 1)) > 0.99                         # up the front ...
    assert np.dot(g["dir_b"], (0, 1, 0)) > 0.99                         # ... and in along the bottom
    assert not g["far"]


def test_the_arc_spans_the_smaller_angle():
    fm, m = _mesh(_draft_block(2.0))
    front, bottom = _side(fm, (0, -1, math.tan(math.radians(2)))), _side(fm, (0, 0, -1))
    g = mf.meeting(front, bottom, on_a=(20, 0.5, 15), on_b=(20, 20, 0))
    spanned = math.degrees(math.acos(np.clip(np.dot(g["dir_a"], g["arc_b"]), -1, 1)))
    assert spanned == pytest.approx(88.0, abs=1e-4)                     # inside the block: 88°
    # The V: the arc between the arms, where the 40° is.
    fm, m = _mesh(_v_block())
    a = math.radians(20)
    f1, f2 = _side(fm, (-math.cos(a), -math.sin(a), 0)), _side(fm, (-math.cos(a), math.sin(a), 0))
    g = mf.meeting(f1, f2, on_a=f1.centroid, on_b=f2.centroid)
    spanned = math.degrees(math.acos(np.clip(np.dot(g["dir_a"], g["arc_b"]), -1, 1)))
    assert spanned == pytest.approx(40.0, abs=1e-4)


def test_when_the_bigger_angle_is_towards_the_clicks_the_arc_turns_to_the_other_side():
    """Two faces whose rays towards the clicks make 140°: the arc spans the 40° beside face b's
    extension, which is drawn too."""
    a = mf.Face(np.zeros(3), np.array([0, 0, 1.0]), 1.0, np.array([0]), 0)          # the floor (z = 0)
    t = math.radians(40)
    nb = np.array([0, math.sin(t), math.cos(t)])                                     # tilted 40° from it
    b = mf.Face(np.zeros(3), nb, 1.0, np.array([1]), 0)
    on_a = (0, 10, 0)                                     # on the floor, at +y
    along_b = np.cross([1, 0, 0], nb)                     # a direction within face b
    on_b = tuple(-10 * along_b / np.linalg.norm(along_b) * np.sign(along_b[1] or 1))   # at -y side
    g = mf.meeting(a, b, on_a, on_b)
    towards = math.degrees(math.acos(np.clip(np.dot(g["dir_a"], g["dir_b"]), -1, 1)))
    spanned = math.degrees(math.acos(np.clip(np.dot(g["dir_a"], g["arc_b"]), -1, 1)))
    assert towards == pytest.approx(140.0) and spanned == pytest.approx(40.0)
    s = ms.shape_of("faces", [on_a, on_b], faces=[a, b])
    assert s.values["angle"] == pytest.approx(40.0)
    assert len(s.lines) >= 4                               # two faces, b's extension, the arc


def test_nearly_parallel_faces_far_apart_draw_no_lines():
    fm, m = _mesh(_draft_block(2.0))
    front = _side(fm, (0, -1, math.tan(math.radians(2))))
    back = _side(fm, (0, 1, math.tan(math.radians(2))))
    r = mf.between(front, back)
    assert not r["parallel"] and r["angle"] == pytest.approx(4.0)
    g = mf.meeting(front, back, on_a=(20, 0.5, 15), on_b=(20, 39.5, 15))
    assert g["far"]                                       # they meet some 280 mm above the block
    s = ms.shape_of("faces", [(20, 0.5, 15), (20, 39.5, 15)], faces=[front, back])
    assert s.lines == [] and s.label[1].startswith("4.0°")


def test_angle_between_faces_in_the_window(window, tmp_path):
    w = window
    m = _faces_on(w, tmp_path, _draft_block(2.0).translate((150, 150, 0), inplace=False))
    _click(w, (170.0, 150.0 + 0.6, 15.0))                 # the drafted front
    _click(w, (188.0, 170.0, 30.0))                       # the top
    v = m.current_values()
    assert not v["parallel"] and v["angle"] == pytest.approx(88.0)     # front to top: 92° inside, 88° shown
    assert m.label_texts and m.label_texts[0].startswith("88.0°")
    assert m._lines_poly.GetNumberOfLines() >= 3          # the extended faces and the arc
def test_faces_that_dont_overlap_leave_no_click_on_its_own():
    """#102: the ledge's two fronts don't overlap. The line goes straight across midway between
    the clicks, and each click is joined to its end of it along its own face."""
    import sys
    sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "tools"))
    import make_faces_demo
    block = make_faces_demo.build()
    fm, m = _mesh(block)
    low, high = (200.0, 150.0, 7.0), (200.0, 174.0, 20.0)          # the lower front, the upper front
    a, b = _face(fm, m, low), _face(fm, m, high)
    s = ms.shape_of("faces", [low, high], faces=[a, b])
    assert s.values["distance"] == pytest.approx(24.0)
    (q, p), = s.dist_lines
    assert np.linalg.norm(p - q) == pytest.approx(24.0)
    assert len(s.lines) == 2                                       # one extension for each click
    ends = [tuple(np.round(e[0], 6)) for e in s.lines]
    assert tuple(np.round(low, 6)) in ends and tuple(np.round(high, 6)) in ends
    for e in s.lines:                                              # each lies in its own face's plane
        f = a if np.allclose(e[0], low) else b
        assert abs(np.dot(e[1] - f.centroid, f.normal)) < 1e-6
    mid_line = (p + q) / 2
    assert mid_line[2] == pytest.approx((7.0 + 20.0) / 2)          # midway between the clicks


def _bulged_wall():
    """A post with a shallow bulge, like the Echo Dot holder in #102: straight sides up to z = 8,
    a slope out by 7.1° to z = 10, a slope back in to z = 12, straight again up to z = 18."""
    import pyvista as pv
    t = 2.0 * math.tan(math.radians(7.125))
    half = 4.0
    prof = [(-half, 0), (half, 0), (half, 8), (half + t, 10), (half, 12), (half, 18),
            (-half, 18), (-half, 12), (-half - t, 10), (-half, 8)]            # (x, z)
    pts = np.array([(x, 0.0, z) for x, z in prof])
    base = pv.PolyData(pts, faces=[len(pts)] + list(range(len(pts))))
    return base.extrude((0, 8, 0), capping=True).triangulate().clean()


def test_a_shallow_crease_stops_the_face_wherever_it_is_clicked():
    """#102: clicking one particular triangle of the bulge's lower slope gave a face of that slope
    and the wall below (7° apart), with a direction in between. Every click on a slope must give
    the slope alone, and every click on the wall the wall alone."""
    fm, m = _mesh(_bulged_wall())
    tilt = np.degrees(np.arccos(np.clip(fm.normals[:, 0], -1, 1)))      # how far each leans off +x
    right = np.flatnonzero(fm.normals[:, 0] > 0.9)                       # the +x side: wall and bulge
    assert len(right) >= 6
    for seed in right:
        f = fm.face(int(seed))
        own = tilt[f.tris]
        assert np.ptp(own) < 1.0, (seed, own)                            # one flat part only
        assert abs(math.degrees(math.acos(min(1.0, abs(f.normal[0])))) - tilt[seed]) < 1.0


def test_the_bulge_measures_from_its_faces():
    fm, m = _mesh(_bulged_wall())
    low = fm.face(int(np.flatnonzero((fm.normals[:, 0] > 0.9) & (fm.normals[:, 2] < -0.1))[0]))
    up = fm.face(int(np.flatnonzero((fm.normals[:, 0] > 0.9) & (fm.normals[:, 2] > 0.1))[0]))
    wall = fm.face(int(np.flatnonzero(fm.normals[:, 0] > 0.999)[0]))
    assert mf.between(low, wall)["angle"] == pytest.approx(7.125, abs=1e-3)
    assert mf.between(low, up)["angle"] == pytest.approx(14.25, abs=1e-3)


def test_the_two_faces_light_up_in_different_colours(window, tmp_path):
    """#102: two picked faces that touch looked like one face. The first is amber, the second pink."""
    w = window
    m = _faces_on(w, tmp_path)
    _click(w, LOW)
    _click(w, HIGH)
    from vtkmodules.util.numpy_support import vtk_to_numpy
    rgb = vtk_to_numpy(m._face_poly.GetCellData().GetScalars())
    n0 = 2 * len(m.items[0].faces[0].tris)
    assert {tuple(c) for c in rgb[:n0]} == {ms.FACE_RGB[0]}
    assert {tuple(c) for c in rgb[n0:]} == {ms.FACE_RGB[1]}
