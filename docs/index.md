---
hide:
  - navigation
---

# PrintView3D

<p class="pv-lead">A fast, free viewer for <b>STL</b>, <b>3MF</b>, <b>G-code</b>, <b>FreeCAD</b>, <b>STEP</b>,
<b>OBJ</b>, <b>PLY</b> and <b>glTF</b> files on <b>Windows</b>, <b>Linux</b> and <b>macOS</b>, with a one-click
button that opens the file in <b>your slicer</b>.</p>

[Download :material-download:](https://github.com/sevagjb/PrintView3D/releases/latest){ .md-button .md-button--primary }
[How to install](install.md){ .md-button }
[Source code on GitHub :material-github:](https://github.com/sevagjb/PrintView3D){ .md-button }

![PrintView3D showing a sliced vase with the layer slider at 60 %](screenshot-gcode.png)

Microsoft retired its **3D Viewer** app, and Linux never had a good one. PrintView3D fills the gap, made for people who 3D-print:
it shows models *and* sliced G-code, tells you the size, print time and filament use, and sends the
file to Creality Print, OrcaSlicer, Bambu Studio, PrusaSlicer, Cura and others with one click.
Designing in FreeCAD? Open the `.FCStd` file and send it to your slicer as a model directly,
without exporting an STL first.

## New: several plates, face to face, hole to hole, your own toolbar, check and measure

**New in 0.36: more files open the way they should.** Sliced files with several plates keep their picture,
print time and filament when you choose another plate. Very dark glTF colours, PLY files with extra lists,
OBJ files with notes in them and G-code without spaces now show correctly. On macOS, any app can be your
slicer. [All changes](https://github.com/sevagjb/PrintView3D/blob/main/CHANGELOG.md)

**New in 0.35: sliced files from Bambu Studio.** A `.gcode.3mf` opens with its toolpaths, layers, print
time and picture, and G-code from Bambu Studio has its colours. Also: a long list of fixes, and a
faster Check and layer slider.

**New in 0.33: projects with several plates, and `.bgcode`.** Every plate of a 3MF project from Bambu
Studio, OrcaSlicer or Creality Print is drawn in its own place, with its number, or choose one to see it
alone. Prusa's binary G-code (`.bgcode`) opens like any other G-code. [How it works](use.md#3mf-projects-with-several-plates)

![A project with four plates, numbered 1 to 4, and the Plates list in the side panel](screenshot-plates.png)

**Safer with files made by others.** Versions 0.32.1 to 0.34.0 bring the fixes from a security review:
limits on files made to harm, a question before a FreeCAD or STEP file from the internet is converted,
and fixed, checked parts in every download. [What was done](https://github.com/sevagjb/PrintView3D/blob/main/SECURITY.md)

**New in 0.32: measure between faces.** Click two flat faces instead of points: parallel faces give
the distance between them, others the angle, also when they don't meet. Made for models without a
clean corner to click, like rounded edges, poor exports and scans. [How it works](inspect.md#faces)

![A block with rounded edges: the ledge's height (20 mm) and depth (24 mm), each measured by clicking two faces, which light up](assets/inside/measure-faces.png)

**New in 0.31: measure from hole to hole.** Measure a hole as a circle, and its centre becomes a
point to snap to: measure from centre to centre, or from a hole to a corner or an edge. Also new:
right-click a point to delete its measurement, measurements stay when you turn Measure off, Simplified
Chinese, and a faster start on Windows. [How it works](inspect.md#measure)

![The inlet and a screw hole of a pump housing measured as circles, and the distance between their centres with its ΔX ΔY ΔZ](assets/inside/measure-centres.png)

**New in 0.30: your own toolbar.** Hide the buttons you don't use, shorten the view buttons to a
name, a key or an icon, and join them into one group. Hidden buttons keep their keys, and everything
stays in the **☰** menu. [How it works](use.md#toolbar-buttons)

![Settings → Toolbar: buttons switched off, shorter labels and a joined group, shown live on the toolbar](assets/toolbar-settings.gif)

**New in 0.29: Check before printing.** One click colours what may give trouble when you print:
overhangs, walls thinner than your nozzle, holes, tangled edges, inside-out faces and loose parts,
each with a count. Also new: millimetres or inches, keyboard shortcuts of your own, open a whole
folder, and Measure now snaps to the outline of a cut, so you can measure walls inside the model.

![Check model: the overhangs inside a pump housing in red, a thin wall in orange](assets/inside/check.png)

**New in 0.28: Measure.** Click two points for a distance (with ΔX ΔY ΔZ), three for an angle or for
the diameter of a hole. Points snap to corners and edges, and every value is written right next to
its measurement.

![Measuring a distance, an angle and a hole on a pump housing](assets/inside/measure.png)

Turn a model through a cut that always faces you, slice it from the top, or use both cuts at once to
cut a corner away. What the cut takes away stays as a see-through ghost. Make it see-through, give
each object a colour of your own, and see the size of every object.

<video class="pv-video" src="assets/inside/clip-facing.mp4" poster="assets/inside/clip-facing.jpg"
       autoplay loop muted playsinline preload="metadata" aria-label="A pump housing turning through an upright cut, showing its insides"></video>

[See how it works](inspect.md){ .md-button .md-button--primary }

## Features

| | |
|---|---|
| **STL** | Smooth-shaded model on a build plate, with size, triangle count and volume. |
| **3MF** | Every object on the plate, including projects from Creality Print, OrcaSlicer and Bambu Studio. Show or hide each object (each with its size), see the project's printer and filament settings and its thumbnail. A project with several plates shows them all side by side, or one at a time ([details](use.md#3mf-projects-with-several-plates)). If the project is already sliced, view its toolpaths without re-slicing. **Export STL**: save the objects as plain STL files, combined or one per object. |
| **G-code** | Toolpaths coloured by type (walls, infill, top/bottom, supports, bridges, travel…), a layer slider, "show only this layer", print time, filament use and the slicer's preview picture. Also Prusa's binary G-code (`.bgcode`) and sliced files from Bambu Studio and OrcaSlicer (`.gcode.3mf`). |
| **Look inside** | **View** → wireframe, X-ray, clip from the top and a cut that turns with the view, on their own or both at once, with the cut-away part as a see-through ghost; plus the size of every object and **Measure** for distances, angles and circles, from hole to hole and between two faces. [Details](inspect.md). |
| **Check before printing** | **Check** → overhangs, thin walls, holes, tangled (non-manifold) edges, inside-out faces and loose parts, coloured on the model with a count for each. [Details](inspect.md#check-before-printing). |
| **FreeCAD** | Open `.FCStd` documents to look at them: shown in 3D exactly as FreeCAD displays them (visible bodies only), with one click to open in FreeCAD or send to your slicer as STL. Uses your installed FreeCAD; without it you still see the preview picture. [Details](cad.md#freecad-files). |
| **STEP** | Open `.step` / `.stp` CAD files: shown in 3D with the help of your installed FreeCAD (converted in the background, remembered afterwards), with the CAD program, author and date from the file. OrcaSlicer, PrusaSlicer and Bambu Studio get the STEP file itself; other slicers get an STL. [Details](cad.md#step-files). |
| **OBJ, PLY, OFF, glTF / GLB** | Other common 3D formats, with the colours saved in the file (textures are not shown). OBJ objects and glTF scenes are listed as separate objects. OBJ goes to your slicer as it is; PLY, OFF and glTF are sent as STL, because not every slicer reads them. [Details](cad.md#other-3d-formats). |
| **ZIP files** | Open a downloaded model package (Printables, Thingiverse, …) directly. Only the 3D files are used; pictures, documents and links are skipped. Pick a model from the list, or **show all** side by side; send one model or all of them to your slicer. [Details](use.md#zip-files). |
| **Open in your slicer** | One click (or `Ctrl+P`) opens the current file in your slicer. Installed slicers are found automatically. |
| **Default app** | Optional: make PrintView3D open `.stl`, `.3mf` and `.gcode` files when you double-click them. Fully reversible. |
| **Your language** | English, العربية (Arabic, right-to-left), Nederlands, Deutsch, Français, Español, Română and 简体中文; switch any time in Settings, no restart needed. [Help translate](contribute.md#translations). |
| **Themes** | Four styles — Default, Gray, Graphite (warm, easy on the eyes) and Ember (orange and teal) — each light or dark, or following your system, for the window and the 3D view. Switch with the palette icon, `Ctrl+T` (next style) or `Ctrl+Shift+T` (light ↔ dark). Toolpath colours stay the same in every theme. |
| **Thumbnails** | Windows File Explorer shows previews of 3MF, STL, G-code and FreeCAD files (installed with PrintView3D, optional). On macOS (beta), Finder shows thumbnails of 3MF, STL, G-code, FreeCAD, OBJ and PLY files, and **Quick Look** (space bar) shows STL, 3MF, OBJ and PLY models in 3D. [Details](install.md#quick-look). |
| **Updates** | **Check for updates** in Settings, or once a day if you allow it. On Windows one click downloads, checks and installs the new version. The version in the corner gets a red dot when an update is ready. [What is sent](use.md#updates-and-privacy). |
| **One window** | A file you double-click while PrintView3D is open is shown in that window, instead of opening another one. Prefer a window per file? **Settings → Files → Open each file in a new window**. |
| **Start page** | Your recent files, with a preview card for the one under the mouse: the picture saved in a 3MF, G-code (Creality Print too) or FreeCAD file, or the maker's photo in a ZIP, with its name and folder. Can be switched off. [Details](use.md). |
| **Your toolbar** | Hide the buttons you don't use, shorten the view buttons to a name, a key or an icon, and join them into one group (**Settings → Toolbar**). Hidden buttons keep their keys and stay in the **☰** menu. [Details](use.md#toolbar-buttons). |
| **Comfortable to use** | Slicer-style camera, drag & drop, recent files, open a whole folder, screenshots, millimetres or inches, and keyboard shortcuts you can change. |

<table>
<tr>
<td width="50%"><img src="screenshot-3mf.png" alt="A 3MF plate with four objects"><br><sub>3MF project: every object listed, each can be hidden.</sub></td>
<td width="50%"><img src="screenshot-layer.png" alt="One G-code layer seen from the top"><br><sub>"Show only this layer": walls and infill of a single layer.</sub></td>
</tr>
<tr>
<td width="50%"><img src="screenshot-model.png" alt="An STL model on the build plate"><br><sub>STL model with size and volume.</sub></td>
<td width="50%"><img src="screenshot-slicer-menu.png" alt="Slicer button with its menu"><br><sub>The ▾ arrow sends the file to another slicer just once.</sub></td>
</tr>
</table>

## Supported slicers

Found automatically when installed:

**Creality Print · OrcaSlicer · Bambu Studio · PrusaSlicer · UltiMaker Cura · Elegoo Slicer · Anycubic Slicer Next**

Any other slicer works too: choose it as **Custom** in Settings.
