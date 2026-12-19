"""Make the pictures and short videos of the website's "Look inside your models" page from the
real program, with examples/demo_housing.3mf (python tools/make_inside_demo.py).

Videos show only the 3D view, so one set serves every language; the still pictures show the
whole window and are made per language, so the Arabic page shows the Arabic program.

Needs a display (on Linux: xvfb-run) and ffmpeg:
    xvfb-run -a -s "-screen 0 1600x1000x24" python tools/make_clips.py
    python tools/make_clips.py --lang en ar --out docs/assets/inside
Result: docs/assets/inside/*.mp4 (with a .jpg poster each) and *.png.

--theme light / ember makes the website's Light and Ember versions of the pictures
(name--light.webp, name--ember.webp; no videos): the website shows the one matching its theme.
"""

from __future__ import annotations

import argparse
import os
import shutil
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "src"))
os.environ.setdefault("QT_API", "pyside6")

from PySide6.QtCore import QPoint  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

DEMO = os.path.join(ROOT, "examples", "demo_housing.3mf")
FPS = 30
WIDTH = 960                      # video width in pixels (the page shows it at most this wide)


ONLY: set[str] = set()          # --only: the pictures to write (names without extension); empty: all


class Capture:
    def __init__(self, app, out: str, theme_name: str = "dark"):
        self.app = app
        self.out = out
        self.theme = theme_name
        self.w = None

    def save(self, img, name: str):
        """A picture under its name in Dark; name--light.webp / name--ember.webp in the others
        (dots become dashes, so the website's language plugin never reads ".ar." as a language).
        With --only, other pictures are not written."""
        if ONLY and name.split(".")[0] not in ONLY:
            return name + " (skipped, --only)"
        if self.theme == "dark":
            path = os.path.join(self.out, name)
            if hasattr(img, "toImage"):
                img.save(path)
            else:
                img.save(path, optimize=True)
            return name
        stem = os.path.splitext(name)[0].replace(".", "-")
        name = f"{stem}--{self.theme}.webp"
        from PIL import Image
        if hasattr(img, "toImage"):
            tmp = os.path.join(tempfile.mkdtemp(), "shot.png")
            img.save(tmp)
            img = Image.open(tmp)
        img.save(os.path.join(self.out, name), "WEBP", quality=88, method=6)
        return name

    # ---------------------------------------------------------------- window
    def open(self, lang: str):
        from printview3d import i18n
        from printview3d.settings import Settings
        from printview3d.ui import theme
        from printview3d.ui.main_window import MainWindow
        if self.w is not None:
            self.w.close()
            self.w.deleteLater()
            self.settle()
        theme.apply_theme(self.app, self.theme)
        i18n.apply_language(self.app, lang)
        settings = Settings(os.path.join(tempfile.mkdtemp(), "settings.json"))
        settings.set("language", lang)
        settings.set("thumbnail_open", False)      # more room for the panel boxes
        self.w = MainWindow(settings)
        self.w.resize(1440, 900)
        self.w.show()
        self.w.load_sync(DEMO)
        self.settle()

    def settle(self, n: int = 12):
        for _ in range(n):
            self.app.processEvents()

    def render(self):
        self.w.plotter.render()
        self.settle(3)

    def iso(self):
        self.w.scene.set_view("iso", render=False)
        cam = self.w.plotter.camera
        cam.Azimuth(-20)
        cam.Elevation(-4)
        cam.Zoom(1.15)
        self.render()

    def view_rect(self):
        """The 3D view's place in the window (for cropping the videos)."""
        p = self.w.plotter
        tl = p.mapTo(self.w, QPoint(0, 0))
        return tl.x(), tl.y(), p.width(), p.height()

    def frame(self):
        from PIL import Image
        img = self.w.grab().toImage()
        x, y, wd, ht = self.view_rect()
        img = img.copy(x, y, wd, ht).convertToFormat(img.Format.Format_RGB888)
        ptr = img.constBits()
        im = Image.frombuffer("RGB", (img.width(), img.height()), bytes(ptr), "raw", "RGB",
                              img.bytesPerLine(), 1)
        h = round(im.height * WIDTH / im.width / 2) * 2
        return im.resize((WIDTH, h), Image.LANCZOS)

    def still(self, name: str):
        self.w.statusBar().clearMessage()        # "Opened /path/on/this/computer/..."
        self.render()
        print("  ", self.save(self.w.grab(), name))

    # ---------------------------------------------------------------- video
    def video(self, name: str, steps, poster_at: float = 0.0):
        """steps: a list of callables, one per frame; each changes the view a little. The poster
        (shown before the video plays) is the frame at poster_at (0 = first, 0.5 = halfway)."""
        tmp = tempfile.mkdtemp()
        for i, step in enumerate(steps):
            step()
            self.render()
            self.frame().save(os.path.join(tmp, f"f{i:04d}.png"))
        mp4 = os.path.join(self.out, name + ".mp4")
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-framerate", str(FPS),
                        "-i", os.path.join(tmp, "f%04d.png"), "-c:v", "libx264", "-preset", "veryfast",
                        "-crf", "27", "-pix_fmt", "yuv420p", "-movflags", "+faststart", "-an", mp4], check=True)
        k = min(int(poster_at * len(steps)), len(steps) - 1)
        shutil.copy(os.path.join(tmp, f"f{k:04d}.png"), os.path.join(tmp, "poster.png"))
        from PIL import Image
        Image.open(os.path.join(tmp, "poster.png")).convert("RGB").save(
            os.path.join(self.out, name + ".jpg"), quality=82, optimize=True)
        shutil.rmtree(tmp, ignore_errors=True)
        print("  ", name + ".mp4", f"{os.path.getsize(mp4) // 1024} KB")

    def turn(self, seconds: float, degrees: float = 360.0):
        n = int(seconds * FPS)
        cam = self.w.plotter.camera
        return [lambda: cam.Azimuth(degrees / n) for _ in range(n)]

    def off(self):
        w = self.w
        for a in (w.act_wireframe, w.act_xray, w.act_clip, w.act_clip_face, w.act_lock_face,
                  w.act_measure, w.act_check):
            if a.isChecked():
                a.setChecked(False)
        if w.measure.items:
            w.measure.clear()
        for i in range(len(w.scene.model_actors)):           # the file's own colours again
            w.scene.set_part_color(i, None)
        self.show_colors()
        w.grid_labels.set_enabled(False)
        w.act_view.setChecked(False)                      # the View section closed
        self.settle()

    def show_colors(self):
        """The colour boxes in the Objects list follow the colours the parts are drawn in."""
        from printview3d.ui.main_window import _ColorButton
        w = self.w
        n = len(w.model.parts)
        for i, box in enumerate(w.findChildren(_ColorButton)):
            if i < n:
                box.set_color(w._object_color(i, w.model.parts[i], n))

    def measurements(self):
        """Measure on, with one of each kind on the housing (world coordinates, mm): the height
        of the front wall with its ΔX ΔY ΔZ, the right angle of the top front edge, and the
        14 mm inlet on top (Ø 14, R 7)."""
        import math
        import numpy as np
        from printview3d.ui.measure import Item
        w = self.w
        w.measure_deltas_cb.setChecked(True)
        w.choose_measure_mode("distance")           # turns Measure on, the section opens
        self.settle()
        m = w.measure
        cx, cy, top = 175.0, 175.0, 46.0           # see tools/make_inside_demo.py
        front = cy - 32.0
        dist = Item("distance")
        dist.points = [np.array(p) for p in ((205.0, front, top), (205.0, front, 0.0))]
        ang = Item("angle")
        ang.points = [np.array(p) for p in ((150.0, front + 16.0, top), (150.0, front, top), (150.0, front, top - 20.0))]
        circ = Item("circle")
        circ.points = [np.array((cx - 14.0 + 7.0 * math.cos(t), cy + 7.0 * math.sin(t), top))
                       for t in (math.radians(200), math.radians(300), math.radians(60))]
        m.items = [dist, ang, circ]
        m.current = dist
        m.hover_point = None
        m._update()
        self.settle()


def make_videos(c: Capture):
    w = c.w
    print("videos")
    # Clip facing you: the model turns through the cut, once round.
    c.off()
    c.iso()
    w.act_clip_face.setChecked(True)
    w.face_slider.setValue(int(w.CLIP_STEPS * 0.52))
    c.video("clip-facing", c.turn(8.0))

    # Clip from the top: the cut moves down through the model and back up, turning slowly.
    c.off()
    c.iso()
    w.act_clip.setChecked(True)
    cam = w.plotter.camera
    n = int(3.0 * FPS)
    top, low = w.CLIP_STEPS, int(w.CLIP_STEPS * 0.12)
    values = [round(top + (low - top) * i / (n - 1)) for i in range(n)]
    values += values[::-1]

    def step(v):
        return lambda: (w.face_slider.setValue(v), cam.Azimuth(40.0 / len(values)))
    c.video("clip-top", [step(v) for v in values], poster_at=0.4)   # poster: cut part-way down

    # X-ray: see-through, once round.
    c.off()
    c.iso()
    w.act_xray.setChecked(True)
    c.video("xray", c.turn(8.0))

    # Wireframe: a picture is enough (thin lines make a video large and blurry).
    c.off()
    c.iso()
    w.act_wireframe.setChecked(True)
    c.render()
    c.save(c.frame(), "wireframe.png")
    print("   wireframe.png")
    c.off()


def make_stills(c: Capture, lang: str):
    w = c.w
    sfx = "" if lang == "en" else "." + lang
    print("stills", lang)
    c.off()
    c.iso()
    c.still(f"objects{sfx}.png")                    # Objects list with each object's size
    w.act_clip_face.setChecked(True)
    w.face_slider.setValue(int(w.CLIP_STEPS * 0.52))
    c.still(f"clip-facing{sfx}.png")                # the cut and its box in the side panel
    c.off()
    w.act_clip.setChecked(True)
    w.clip_slider.setValue(int(w.CLIP_STEPS * 0.45))
    w.act_xray.setChecked(True)
    c.still(f"xray-clip{sfx}.png")                  # options work together
    c.off()
    # 0.28: Measure, the object colours.
    c.iso()
    c.measurements()
    c.still(f"measure{sfx}.png")                    # distance with ΔX ΔY ΔZ, angle, circle
    c.off()
    c.iso()
    w.act_xray.setChecked(True)                     # see-through, so the impeller shows too
    w.scene.set_part_color(0, "#ef791b")            # Ember orange and teal
    w.scene.set_part_color(1, "#2cc1b2")
    c.show_colors()
    c.still(f"colors{sfx}.png")
    c.off()
    make_stills_029(c, lang)


def make_stills_029(c: Capture, lang: str):
    """0.29: Check model, and measuring on the outline of a cut."""
    import numpy as np
    from printview3d.ui.measure import Item
    w = c.w
    sfx = "" if lang == "en" else "." + lang
    cx, cy = 175.0, 175.0                         # see tools/make_inside_demo.py
    # Check: overhangs (the roofs of the chamber, the channel and the pocket, seen with X-ray) and,
    # with a 1.2 mm nozzle, the 1 mm wall in front of the hidden pocket as a thin wall.
    c.off()
    c.iso()
    nozzle = w.check.nozzle
    w.check_rows["thin"][0].setChecked(True)
    w.check_nozzle.set_mm(1.2)
    w.act_check.setChecked(True)
    w.act_xray.setChecked(True)                   # the overhangs inside show through
    c.settle()
    w.check.wait_for_thin()
    w._update_check_panel()
    c.settle()
    c.still(f"check{sfx}.png")
    w.check_nozzle.set_mm(nozzle)
    w.check_rows["thin"][0].setChecked(False)
    c.off()
    # Measure on the cut: Clip from the top through the chamber, the chamber's diameter on the
    # cut's outline (Ø 44) and the wall between the chamber and the front (10 mm).
    c.iso()
    z = 25.0
    lo, hi = w.scene.model_z_range()
    w.act_clip.setChecked(True)
    w.clip_slider.setValue(round((z - lo) / (hi - lo) * w.CLIP_STEPS))
    z = w._clip_height(w.clip_slider.value())
    w.choose_measure_mode("distance")
    c.settle()
    m = w.measure
    chx = cx - 14.0
    wall = Item("distance")
    wall.points = [np.array(p) for p in ((chx, cy - 32.0, z), (chx, cy - 22.0, z))]
    circ = Item("circle")
    circ.points = [np.array((chx + 22.0 * np.cos(t), cy + 22.0 * np.sin(t), z))
                   for t in np.radians((150.0, 30.0, 270.0 + 50.0))]
    m.items = [wall, circ]
    m.current = circ
    m.hover_point = None
    m._update()
    c.settle()
    c.still(f"measure-cut{sfx}.png")
    c.off()
    make_stills_031(c, lang)
    make_stills_032(c, lang)


def make_stills_032(c: Capture, lang: str):
    """0.32: Measure -> Faces (#102) on examples/demo_ledge.stl (python tools/make_faces_demo.py), a
    block with rounded edges: the ledge's height (top to top) and depth (front to front), each
    picked by clicking two faces. Loads that file, so it comes last."""
    w = c.w
    sfx = "" if lang == "en" else "." + lang
    ledge = os.path.join(os.path.dirname(DEMO), "demo_ledge.stl")
    c.off()
    w.load_sync(ledge)
    c.settle()
    c.iso()
    w.plotter.camera.Zoom(1.15)
    c.render()
    w.choose_measure_mode("faces")
    c.settle()
    m = w.measure

    def click(p):
        ren = w.plotter.renderer
        ren.SetWorldPoint(*p, 1.0)
        ren.WorldToDisplay()
        x, y, _ = ren.GetDisplayPoint()
        m.click(int(round(x)), int(round(y)))

    for a, b in (((165.0, 160.0, 14.0), (165.0, 190.0, 34.0)),      # height: the two tops
                 ((200.0, 150.0, 7.0), (200.0, 174.0, 20.0))):      # depth: the two fronts
        click(a)
        click(b)
    m.hover_point = None
    m._update()
    c.settle()
    c.still(f"measure-faces{sfx}.png")
    c.off()

    # The angle between two faces: the V from the issue (examples/demo_vblock.stl), its two inner
    # faces, 40° (140° on the other side), with the faces extended to where they meet.
    w.load_sync(os.path.join(os.path.dirname(DEMO), "demo_vblock.stl"))
    c.settle()
    w.scene.set_view("front", render=True)              # straight in front, then from above:
    cam = w.plotter.camera                              # both inner faces show
    cam.Elevation(35)
    cam.OrthogonalizeViewUp()
    w.plotter.reset_camera(bounds=w.scene.focus_bounds)
    cam.Zoom(1.25)
    w.plotter.reset_camera_clipping_range()
    c.render()
    w.choose_measure_mode("faces")
    c.settle()
    m = w.measure
    click((175.0 - 7.5, 175.0, 33.0))                   # the inner face of the left arm
    click((175.0 + 7.5, 175.0, 33.0))                   # ... and of the right arm
    m.hover_point = None
    m._update()
    c.settle()
    c.still(f"measure-faces-angle{sfx}.png")
    c.off()


def make_stills_031(c: Capture, lang: str):
    """0.31: measuring from the centre of a measured circle (#92): the inlet on top (Ø 14) and the
    front right screw hole (Ø 3.4) measured as circles, the distance between their centres with
    its ΔX ΔY ΔZ, and the mouse on the centre of the back right screw hole (measured too), showing
    the snap."""
    import math
    import numpy as np
    from printview3d.ui.measure import Item, circle_through
    w = c.w
    sfx = "" if lang == "en" else "." + lang
    cx, cy, top = 175.0, 175.0, 46.0             # see tools/make_inside_demo.py
    inlet = (cx - 14.0, cy, 7.0)
    screws = [(cx + 41.5, cy - 25.5, 1.7), (cx + 41.5, cy + 25.5, 1.7)]   # front right, back right
    c.off()
    c.iso()
    cam = w.plotter.camera
    cam.Elevation(16)                            # more from above: the holes are on the top
    cam.OrthogonalizeViewUp()
    w.plotter.reset_camera(bounds=w.scene.focus_bounds)
    cam.Zoom(1.3)
    w.plotter.reset_camera_clipping_range()
    c.render()
    w.measure_deltas_cb.setChecked(True)
    w.choose_measure_mode("distance")
    c.settle()
    m = w.measure

    def circle(x, y, r, angles=(200, 300, 60)):
        it = Item("circle")
        it.points = [np.array((x + r * math.cos(math.radians(t)), y + r * math.sin(math.radians(t)), top))
                     for t in angles]
        return it

    a, b = circle(*inlet), circle(*screws[0])
    dist = Item("distance")
    dist.points = [circle_through(*a.points)[0], circle_through(*b.points)[0]]
    m.items = [a, b, dist]
    m.current = dist
    m.hover_point = np.array((screws[1][0], screws[1][1], top))
    m.hover_kind = "centre"
    m.items.insert(2, circle(*screws[1]))
    m._update()
    c.settle()
    c.still(f"measure-centres{sfx}.png")
    w.measure_deltas_cb.setChecked(False)
    c.off()


def make_grid(c: Capture):
    """The numbers along the plate (3D view only, the same in every language)."""
    w = c.w
    c.off()
    w.grid_labels.set_step(0)
    w.grid_labels.set_enabled(True)
    w.scene.set_view("iso", render=False)
    cam = w.plotter.camera
    cam.Azimuth(-20)
    cam.Elevation(14)
    cam.Zoom(0.29)
    c.render()
    c.save(c.frame(), "grid-numbers.png")
    print("   grid-numbers.png")
    c.off()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--lang", nargs="+", default=["en", "ar", "nl"])
    ap.add_argument("--out", default=os.path.join(ROOT, "docs", "assets", "inside"))
    ap.add_argument("--no-videos", action="store_true")
    ap.add_argument("--theme", default="dark", choices=["dark", "light", "ember"])
    ap.add_argument("--only", default="", help="only these pictures, e.g. measure,measure-centres")
    a = ap.parse_args()
    ONLY.update(n.strip() for n in a.only.split(",") if n.strip())
    if a.theme != "dark":
        a.no_videos = True                  # one set of videos (Dark) serves every theme
    if not os.path.isfile(DEMO):
        raise SystemExit("examples/demo_housing.3mf is missing: python tools/make_inside_demo.py")
    if shutil.which("ffmpeg") is None and not a.no_videos:
        raise SystemExit("ffmpeg is needed for the videos (or use --no-videos)")
    os.makedirs(a.out, exist_ok=True)
    subprocess.run([sys.executable, os.path.join(ROOT, "tools", "i18n.py"), "compile"], check=True,
                   stdout=subprocess.DEVNULL)
    app = QApplication([])
    c = Capture(app, a.out, a.theme)
    for i, lang in enumerate(a.lang):
        c.open(lang)
        if i == 0 and not a.no_videos:
            make_videos(c)
        if i == 0:
            make_grid(c)
        make_stills(c, lang)
    c.w.close()


if __name__ == "__main__":
    main()
