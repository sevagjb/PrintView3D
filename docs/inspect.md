# Look inside your models

Hollow walls, hidden parts, channels, screw holes: the **View** button in the toolbar lets you look
inside a model before you print it. It works for STL, 3MF, OBJ and the other model formats
(G-code has its layer slider for this). The button opens a **View** section in the side panel with
every option as a button: Wireframe, X-ray, Clip from the top and Clip facing you. The controls of a
cut (its slider, the cut-away part, the cutting plane and Lock facing cut) appear in the same section while
the cut is on, and the section ends with **Reset view** and **Close**. Close (or the View button) turns every view
option off; Reset view does the same and fits the model. A button that is on is drawn darker, so you
see at a glance what is active. In a narrow side panel the buttons get a smaller font; the panel never
gets so narrow that an icon or a letter has to go.
*New in PrintView3D 0.25; the View section is new in 0.28.*

<video class="pv-video" src="assets/inside/clip-facing.mp4" poster="assets/inside/clip-facing.jpg"
       autoplay loop muted playsinline preload="metadata"
       aria-label="A pump housing turning through an upright cut: the chamber, impeller, pocket and outlet channel come into view"></video>

## Clip facing you

An upright cut that always faces you and hides the part of the model in front of it.
**Turn the view and the model turns through the cut**; move (pan) the view and it slides across,
as if you held the model up to a scanner. For a cut straight from the front or the side, click
that face on the view cube.

The slider in the side panel moves the cut nearer or further; **Depth** shows how far the cut is
into the model, out of the model's depth in that direction. **Lock facing cut** (<kbd>L</kbd>, the
button left of Reset view in the View section) stops the cut turning with the view, so you can turn
and move the model and look at the cut from the side; its slider still moves it. Measuring on the
cut? Lock it first: a point stays where you placed it, so when the view turns, an unlocked cut
moves on and leaves the point in the air. While the cut is unlocked, the Measure section shows a red dot and *Facing cut not locked*, left of Clear; hover over it for the details. *Lock facing cut is new in 0.29; it replaces Freeze the cutting plane.* The inside of the walls the cut lays open is drawn in red, so on a solid part you see the cut
face.

![The cut and its slider in the side panel](assets/inside/clip-facing.png)

## Clip from the top

Hides everything above a height, like the layer slider does for G-code. Move the slider in the
side panel to go down through the model, layer by layer.

<video class="pv-video" src="assets/inside/clip-top.mp4" poster="assets/inside/clip-top.jpg"
       autoplay loop muted playsinline preload="metadata"
       aria-label="A cut moving down through the pump housing and back up"></video>

## See what the cut takes away

What a cut hides stays as a white, see-through **ghost** with outlined edges, and the **cutting
plane** shows as a faint sheet the size of the model, so you see what the cut takes away and where.
Under the sliders, **Show the cut-away part** and **Show the cutting plane** turn each on or off
(both on at first; your choice is remembered). In **Settings → Viewer**, **Cut-away part** and
**Cutting plane** each have a Fainter … Stronger slider, and the 3D view changes while you drag.
*New in PrintView3D 0.26.*

## Both cuts at once

<kbd>T</kbd> and <kbd>Y</kbd> each turn their own cut on and off, so both can be on together: the
model then keeps only what both cuts keep, a corner cut away. The side panel has a slider for each,
**Height** and **Depth**. What the cuts hide still shows as one even, see-through ghost, and each
cutting plane stops where the other cut is (**Settings → Viewer → Don't let the two cutting planes
cut each other** draws both whole, with a faint line where they meet). The cut buttons in the View section, or the keys, end each cut.
*New in PrintView3D 0.27.*

## Drag the cuts in the 3D view

Rather move a cut where you are looking than on its slider? Tick **Settings → Viewer → Also move
the cutting planes by dragging them in the 3D view**. Each cut then gets a small round handle on the edge of its
cutting plane (a disc in the plane's colour with a light ring), with a short line through it that
shows which way the cut moves: Clip from the top's on the side of the plane furthest right, Clip
facing you's on the top edge of its plane. Under the mouse the disc and ring swap colours; drag it and the cut follows, with its slider. Seen straight from above
(or the upright cut from eye level), drag up to move the cut up or further away. Off by default.
*New in PrintView3D 0.29.*

## X-ray

The parts become see-through, so parts inside other parts, cavities, channels and screw holes
show, from every side.

<video class="pv-video" src="assets/inside/xray.mp4" poster="assets/inside/xray.jpg"
       autoplay loop muted playsinline preload="metadata"
       aria-label="The pump housing see-through, turning: the impeller and channels inside"></video>

The options work together, for example X-ray with a cut:

![X-ray and clip from the top together](assets/inside/xray-clip.png)

## Wireframe

The triangles of the mesh: to see how fine a model is, or to spot broken geometry.

![The pump housing as a wireframe](assets/inside/wireframe.png)

## The size of every object

The **Objects** list shows each object's size (X × Y × Z) next to its name; the size of the
whole model is in **Details**. Untick an object to hide it.

![The Objects list with each object's size](assets/inside/objects.png)

## Measure

The **Measure** button next to **View** (or <kbd>M</kbd>) opens the Measure section. Choose what to
measure with the buttons in it:

- **Distance**: click two points. The line follows the mouse and the distance is written next to
  it. Turn on **Show ΔX ΔY ΔZ** to write the distance along each axis under every distance, handy for
  "how tall from here to there".
- **Angle**: click a point on one side, the corner, then a point on the other side.
- **Circle**: click three points on the edge of a circle or hole to read its diameter and radius.
- **Faces**: click two flat faces. Parallel faces give the distance between them, measured straight
  across; other faces give the angle between them, also when they don't meet. Handy when there is no
  clean corner to click, such as on a box with rounded edges, for a wall's thickness or a draft angle.
  See [Faces](#faces) below.

How to use the chosen tool is written at the bottom of the 3D view while Measure is on, after *Measure:* (the hints of Clip start with *Clip:*, so two at once stay apart). A click places a point, a drag still turns the view, so you can turn the model between points.
Finished measurements stay on screen with their value written next to them, and the next click
starts another; **Clear** (<kbd>K</kbd>) removes them all. Turning Measure off only hides them: they
come back when you turn it on again, until you clear them or open another file. Drag a placed point to move it;
right-click it to delete that one measurement (a right-drag still pans the view). **Snapping** (on at
every start) jumps to the nearest corner, the middle of an edge or a point on an edge. With a cut
on (View → Clip), the outline of the cut counts as an edge too: its corners, the middles of its
straight runs and any point on it, so you can measure walls and holes inside the model. Only the
part you can see is snapped to. The centre of every circle you measured counts as a corner too,
although a hole's centre is empty space: measure from hole to hole, or from a hole to a corner or
an edge. With **Show ΔX ΔY ΔZ** on you can read how far a hole is from an edge along each axis.
A point placed on a centre stays where it is if you change the circle afterwards. **Dotted line**
draws the lines as dots. How thick the lines are is a slider in **Settings → Viewer**
(**Measurement lines**). Values that would overlap, such as concentric circles, are stacked above
each other. **Reset view** leaves your measurements in place. *New in PrintView3D 0.28; measuring on
the cut is new in 0.29.*

![A distance with its ΔX ΔY ΔZ, a right angle and the diameter of the inlet, measured on the pump housing](assets/inside/measure.png)

With a cut on, the outline of the cut can be measured too, here the chamber's diameter and the wall
in front of it, cut through at 25 mm:

![Clip from the top through the pump housing: the chamber's diameter (44 mm) and the 10 mm wall in front of it, measured on the outline of the cut](assets/inside/measure-cut.png)

From hole to hole: measure each hole as a **Circle**, then measure a **Distance** from centre to
centre. Here the inlet and a screw hole are 61.08 mm apart, 55.50 mm along X and 25.50 mm along Y:

![The inlet and a screw hole measured as circles, and the distance between their centres with its ΔX ΔY ΔZ](assets/inside/measure-centres.png)

### Faces {#faces}

**Faces** (<kbd>E</kbd>) measures between two flat faces instead of points. A click picks the whole
flat face around it, and the face lights up (the first face amber, the second pink; violet and sky
blue on an orange or yellow part), so you see exactly what was picked, also where two faces touch. It takes every triangle connected to the click that points the same
way, and stops where the surface bends, so a rounded edge is not part of the face. On an uneven
surface, such as a scan or a poor export, the triangles that lean a little but still lie on the face
count too. A flat plane is then fitted through the whole face.

- **Parallel faces** (within 0.5°): the distance between them, straight across, as a line from where
  you clicked the second face. If they are not exactly parallel, it says how far off they are, for
  example *12.40 mm · 0.3° off parallel*.
- **Faces that are not parallel**: the angle between them. Two faces always make two angles that add
  up to 180°; the smaller one is shown (at most 90°), as CAD programs do, with the other one under
  it. Close to 90° it also says how far from square it is, which is what a draft check needs, for
  example *88.0° (2.0° from square)*. Both faces are drawn extended to the line where they would
  meet, with the arc in the gap the angle belongs to, so it is clear what was measured, also when
  the faces don't touch, like the two arms of a V. Faces that are nearly parallel meet far away:
  then only the value is written.

This works where clicking points can't: the faces don't need to line up with an axis, and the model
doesn't need a sharp corner. Click the same face twice and nothing is measured. The points of a
Faces measurement can't be dragged (a drag there turns the view), but a right-click deletes it.

![A block with rounded edges: the ledge's height (20 mm, top to top) and depth (24 mm, front to front), each measured by clicking two faces; the picked faces are lit up](assets/inside/measure-faces.png)

The angle between the inner faces of a V, whose arms don't meet in a sharp corner: 40°, with 140°
on the other side, and the faces extended to where they would meet:

![A V of two thick arms: the angle between their inner faces, 40.0° (140.0° on the other side), drawn with the faces extended to where they meet](assets/inside/measure-faces-angle.png)

## Colours and the side panel

The **Objects** list comes first in the side panel and the **Details** last; click *Details* to fold
them away (the choice is remembered). At the top you see the file type and size. Click the colour
box of an object to pick another colour for that object alone; right-click it to go back to the
colour from the file. Colours you pick are not saved: they are back to normal after you restart.
Next to the file type and size, *Preview picture* folds the picture the slicer saved away or opens it. *New in PrintView3D 0.28.*

![The housing and the impeller in colours of your own choice, seen with X-ray](assets/inside/colors.png)

## Check before printing

The **Check** button (<kbd>C</kbd>, between Plate and View) opens the **Check model** section, below
Measure, and colours what may cause trouble when printing. Its **Close** button (<kbd>C</kbd> again)
turns it off:

- **Overhangs**: faces that face down and lean further from vertical than an angle (45° by default)
  usually need supports. Faces resting on the plate don't count.
- **Thin walls**: walls and pins thinner than the nozzle (0.4 mm by default). This looks at every
  face and runs in the background, so it is off until you tick it. The nozzle width stays in
  millimetres when lengths are in inches (nozzles are sold as 0.4 mm, 0.6 mm ...), unless you tick
  **Nozzle width in inches too** beside **Settings → Language and units → Lengths in**.
- **Mesh problems**:
  - **Holes**: edges with a face on one side only (technical term: open edges).
  - **Tangled edges**: edges shared by three or more faces (non-manifold edges).
  - **Inside-out faces**: faces whose front points into the model (flipped normals).
  - **Loose parts**: small pieces not connected to the main body, up to a size you set (5 mm by
    default, their longest side). Bigger pieces count as objects of their own, and a hollow inside
    a part is not a loose part. The count is the number of loose parts, the ones coloured.

  Triangles with no area (three corners on one line, common in exported files) are left out: they
  don't change the shape and slicers ignore them.

Each has a colour box (click to change it) and a count; a red dot marks the counts of problems
found (thin walls and the mesh problems; not overhangs, which most models
have). Hover over a name to see what it means and its technical term. The highlights follow the cuts and the objects you hide. Which checks are on,
the angle, the nozzle width and the loose-part size are remembered. The colours go back to their
defaults when you restart, unless you tick **Settings → Viewer → Remember the colours of the Check
section on restart** (in its **Measure, View and Check** box). *New in PrintView3D 0.29.*

![Check model with X-ray: the overhangs inside the housing in red, the 1 mm wall in front of the hidden pocket as a thin wall (with a 1.2 mm nozzle) in orange](assets/inside/check.png)

Check works on models (STL, 3MF, OBJ and the other model formats), not on G-code. It tells you
where to look; your slicer still decides how to print it.

## Open a folder

**Menu → Open folder…** lists the 3D files of a folder in the side panel and opens the first one.
<kbd>↑</kbd> / <kbd>↓</kbd> step through them, as in a ZIP, or click a name. ZIP files in the folder
are not listed: open them with **Open file or ZIP…** (<kbd>Ctrl</kbd>+<kbd>O</kbd>).
*New in PrintView3D 0.29.*

## Millimetres or inches

**Settings → Language and units → Lengths in** shows every length in millimetres or in inches: sizes,
measurements, the cuts, the grid and its numbers, and the plate size. Files are not changed; 3D
files are always in millimetres. *New in PrintView3D 0.29.*

## Scale numbers on the grid

**Settings → Viewer → Show scale numbers on the grid** (off by default) writes small numbers (in the
unit you chose) along the build plate, as many as fit at the zoom you look at: zoom in on a small
part and they come every 10 mm, zoom out and every 50, 100 or 250 mm. They are always on grid lines
and never closer than the fine lines (**Grid lines every**). They sit just outside the two
edges nearest to you, in the grid's own colour, stay upright whichever way you look, and hide when
you look from under the plate. They count from the plate's front-left corner (0 there, written once
beside the corner), whatever coordinates the printer uses, so there are no negative numbers. With the endless grid they follow the
area around the model and count from the model's front-left corner, where the grid's lines start too.
**Spacing of the numbers** chooses another spacing, from 5 to 100 mm (for example 10 mm), instead
of the automatic one. **Grid lines every** and **Main grid lines every** set the spacing of the grid
itself (automatic: 10 and 50 mm on a normal plate, ¼ and 1 inch in inches). Main lines always fall
on fine lines, so the grid stays even: with fine lines every 20 mm you can pick main lines every 20,
100 or 200 mm, and *Automatic* then means every 100 mm. *New in PrintView3D 0.28; the grid spacing,
the numbers that follow the zoom and counting from 0 are new in 0.29.*

![Distances in millimetres along the edges of the build plate](assets/inside/grid-numbers.png)

## X, Y and Z on the plate

**Settings → Viewer → Also show the X, Y and Z axes on the build plate** (off by default, just under
*Show build plate grid*) draws three small arrows (X red, Y green, Z blue, as in the marker in the
corner of the view) just beside the back-right corner of the model, about a tenth of its size. They
stay there as you turn the view and hide with the plate. *New in PrintView3D 0.29.*

## Keys

| Key | |
|---|---|
| <kbd>W</kbd> | Wireframe on / off |
| <kbd>X</kbd> | X-ray on / off |
| <kbd>T</kbd> | Clip from the top on / off |
| <kbd>Y</kbd> | Clip facing you on / off |
| <kbd>F</kbd> | Fit: the whole model in the view (nothing else changes) |
| <kbd>R</kbd> | Reset view: wireframe, X-ray and the cuts off, model fitted (measurements stay); on G-code it fits the view |
| <kbd>M</kbd> | Measure on / off |
| <kbd>D</kbd> / <kbd>A</kbd> / <kbd>O</kbd> / <kbd>E</kbd> | Measure a distance, an angle, a circle, between two faces |
| <kbd>V</kbd> | View section on / off |
| <kbd>C</kbd> | Check model on / off |
| <kbd>P</kbd> | Build plate on / off |
| <kbd>S</kbd> | Settings |

These are the keys PrintView3D comes with; **Settings → Keyboard and mouse** gives any of them a key
of your own (and **Reset to defaults** puts them back).

The toolbar buttons and the buttons of the View and Measure sections show their key, for example
*Measure (M)*, *Fit (F)* and *Wireframe (W)*, and they follow when you change a key.

Wireframe and X-ray stay on when you open the next model; the cuts and the measurements are removed.

## Try it yourself

The pump housing on this page is
[`examples/demo_housing.3mf`](https://github.com/sevagjb/PrintView3D/raw/main/examples/demo_housing.3mf)
in the source code: download it and open it in PrintView3D. The block with the ledge, for
**Faces**, is [`examples/demo_ledge.stl`](https://github.com/sevagjb/PrintView3D/raw/main/examples/demo_ledge.stl), and the V is
[`examples/demo_vblock.stl`](https://github.com/sevagjb/PrintView3D/raw/main/examples/demo_vblock.stl).

These features were suggested, and Measure, the View section, the object colours, the grid
numbers and Check model built, by [@covrig](https://github.com/covrig)
([#59](https://github.com/sevagjb/PrintView3D/issues/59),
[#60](https://github.com/sevagjb/PrintView3D/issues/60),
[#77](https://github.com/sevagjb/PrintView3D/pull/77),
[#80](https://github.com/sevagjb/PrintView3D/pull/80)). Have an idea too?
[Open an issue](https://github.com/sevagjb/PrintView3D/issues/new/choose).
