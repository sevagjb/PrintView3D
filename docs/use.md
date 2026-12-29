# Using PrintView3D

**Open a file:** double-click it (if PrintView3D is the default), drag it onto the window, use
**Open file or ZIP…** (`Ctrl+O`), or pick it from **Recent** in the **☰** menu or on the start page. Try the files in [`examples/`](https://github.com/sevagjb/PrintView3D/blob/main/examples) to get started.

**Home:** the house button (`Ctrl+W`) closes the open file and goes back to the start page, with
your recent files. It also gives back the memory the file took, which matters most after a large
G-code or ZIP.

On the start page, hold the mouse over a recent file and a card in the bottom right corner shows its preview
picture (3MF projects, G-code and FreeCAD files that have one), its name and the folder it is in.
A ZIP shows the maker's photo or render inside it, or else the picture of its first 3MF or G-code.
The card stays in the same place for every file, so you can run down the list and compare. Don't
want it? Untick **Settings → Viewer → Start page → Show a preview of recent files when the mouse is
over them**; then the files are not read until you open them.

![The start page: recent files, with the preview card of the one under the mouse](screenshot-start-page.png)

**A whole folder:** **☰ → Open folder…** lists the 3D files of a folder in the side panel; step
through them with `↑` / `↓` or a click.

**One window:** a file you double-click while PrintView3D is already open is shown in that window,
which comes to the front. To give every file its own window (to compare two models side by side),
tick **Settings → Files → Open each file in a new window**. Starting PrintView3D from the Start
menu or applications menu, without a file, always opens a new window.

## Mouse

| Action | What it does |
|---|---|
| **Left-drag** | Rotate. Press *on the model* to rotate around that exact point; press on empty space to rotate around the model's centre. The plate always stays level. |
| **Right-drag** (or middle-drag, or Shift + left-drag) | Move (pan) |
| **Mouse wheel** | Zoom towards the mouse pointer |
| **View cube** (top-right corner) | A see-through cube with a dashed ring. Click a face to jump to that view (Top, Front, Right, Back, Left or Bottom). Drag the cube to rotate, or drag the ring under it to turn without tilting. With the mouse over the cube, **arrows** and a **Home** icon appear: ◀ ▶ turn the model to the next 45° stop, ▲ ▼ tilt it 45° towards Top or Bottom, and Home goes back to the fitted Iso view. Hide it in **Settings → Viewer** and the Iso, Top, Front and Right buttons come back. |

While you turn, move or zoom, the pointer shows it (circling arrows, four arrows, a magnifier), and is the normal arrow again when you let go.

Looking from underneath? The plate gets out of the way so you can see the bottom of the part.

## Keyboard

These are the keys PrintView3D comes with. **Settings → Keyboard and mouse** lists them all, and
you can give any of them a key of your own there: click its field and press the new key (the
clear button removes it). The buttons then show your key (tooltips name no keys). **Reset to defaults** puts
them all back. Keys the system uses (the Windows or Super key, Alt+F4, Alt+Tab, ⌘Q, Ctrl+Alt+Del
and the like), Tab, Enter, Esc and Space can't be chosen, and neither can a key another action
already has. The mouse controls are fixed.

| Key | Action |
|---|---|
| `Ctrl+O` | Open a file |
| `Ctrl+W` | Close the file (back to the start page) |
| `Ctrl+P` | Open the file in your default slicer |
| `Ctrl+E` | Export STL (3MF projects, FreeCAD and STEP files) |
| `S` | Settings (it stays open beside the main window, which keeps working) |
| `Ctrl+Shift+S` | Save a screenshot of the 3D view. It asks where, or saves straight to a folder of your choice: **Settings → Files → Screenshots** |
| `Ctrl+T` | Next theme style (Default → Gray → Graphite → Ember), same light/dark mode |
| `Ctrl+Shift+T` | Switch the theme between light and dark |
| `F` | Fit the model in the view |
| `1` · `2` · `3` · `4` | Iso · Top · Front · Right view |
| `P` | Build plate on / off |
| `C` · `V` | Check section · View section, on / off (models) |
| `W` · `X` · `T` · `Y` | Wireframe · X-ray · Clip from the top · Clip facing you, on / off (models) |
| `L` | Lock the facing cut: it stops turning with the view (models) |
| `R` | Reset view: wireframe, X-ray and the cuts off, model fitted (on G-code: fit) |
| `M` | Measure on / off (models) |
| `D` · `A` · `O` · `E` | Measure a distance · an angle · a circle · between two faces |
| `K` | Remove all measurements (Measure stays on) |
| `↑` / `↓` | Next / previous layer (G-code), or the file above / below in a ZIP or folder |
| `Page Up` / `Page Down` | 10 layers up / down |
| `Home` / `End` | First / last layer |

## View: wireframe, X-ray and clip

The **View** button in the toolbar opens the **View** section in the side panel, with every option
as a button (a button that is on is drawn darker). It changes how a model is drawn (STL, 3MF, OBJ
and the other model formats; G-code has its layer slider instead):

- **Wireframe** (`W`): the triangles of the mesh, to see how fine it is or spot broken geometry.
- **X-ray** (`X`): the parts become see-through, so parts inside other parts, cavities and
  hollow walls show.
- **Clip from the top** (`T`): hides everything above a height. A slider in the side panel moves
  the cut; the inside of the walls that the cut lays open is drawn in red. `T` or the button
  again shows the whole model.
- **Clip facing you** (`Y`): an upright cut that always faces you and hides the part of the model
  in front of it. Turn the view and the model turns through the cut; move (pan) the view and it
  slides across, as if you held the model up to a scanner. For a cut from the front or the side,
  click that face on the view cube. The slider moves the cut nearer or further, and **Depth**
  shows how far it is into the model. **Lock facing cut** (`L`, the button left of Reset view)
  stops the cut turning with the view, so you can turn the model and look at the cut from the side;
  the slider still moves it. While the cut is not locked, the Measure section shows a red dot and
  *Facing cut not locked*; hover over it for why: points placed on the cut stay behind when the
  view turns.
- **Both cuts at once**: `T` and `Y` each turn their own cut on and off, so both can be on together
  for a corner cut away, with a **Height** and a **Depth** slider in the side panel. **Reset view**
  ends both.
- **Show the cut-away part** and **Show the cutting plane** (under the sliders, both on by
  default): what the cut hides stays as a white, see-through ghost with outlined edges, and the
  cutting plane shows as a faint sheet the size of the model. Your choice is remembered. In
  **Settings → Viewer**, **Cut-away part** and **Cutting plane** each have a Fainter … Stronger
  slider; the 3D view changes while you drag.
- **Drag the cuts in the 3D view** (an option): tick **Settings → Viewer → Also move the cutting
  planes by dragging them in the 3D view** and each cut gets a small round handle on the edge of its cutting
  plane, with a short line showing which way it moves. Under the mouse its colours swap. Drag it
  to move the cut; its slider moves along.
- **Reset view** (`R`): turns all of the above off and fits the model, like **Fit**, in one go.
  Measurements stay.

Wireframe and X-ray stay on when you open the next model; the cuts and the measurements are removed. The options work together (X-ray and clip, for example).

## Measure, object colours and grid numbers

- **Measure** (`M`, the button next to **View**): **Distance** (with ΔX ΔY ΔZ if you like),
  **Angle**, **Circle** (diameter and radius) and **Faces** (the distance or the angle between two flat
  faces, also without a clean corner to click). A click places a point, a drag still turns the
  view, and a placed point can be dragged, or right-clicked to delete its measurement. Points snap
  to corners and edges, with a cut on also to the outline of the cut, so you can measure inside the
  model, and to the centre of a measured circle, so you can measure from hole to hole. The value is
  written next to every measurement, and **Clear** (`K`) removes them all. Turning Measure off only
  hides the measurements; they are back when you turn it on again.
- **Object colours**: click the colour box of an object in the **Objects** list to give it another
  colour; right-click goes back to the file's colour. Not saved.
- **Grid numbers**: **Settings → Viewer → Show scale numbers on the grid** writes millimetres
  along the build plate, as many as fit at the zoom you look at.
- **Settings** is also the gear icon at the right end of the toolbar, next to the theme icon
  (unless you hide it: see [Toolbar buttons](#toolbar-buttons)).

More, with pictures: [Look inside your models](inspect.md). Built by [@covrig](https://github.com/covrig).

## Check before printing

![Check model: overhangs in red and a thin wall in orange](assets/inside/check.png)

The **Check** button (`C`, between Plate and View) opens the **Check model** section and colours
what may cause trouble when printing, with a count for each (models only, not G-code):

- **Overhangs**: faces facing down and leaning further from vertical than an angle (45° by default);
  faces on the plate don't count.
- **Thin walls**: walls and pins thinner than your nozzle (0.4 mm by default). Runs in the
  background, so it is off until you tick it.
- **Mesh problems**: **Holes** (open edges), **Tangled edges** (non-manifold), **Inside-out faces**
  (flipped normals) and **Loose parts** up to a size you set (5 mm by default).

A red dot marks the problems found. Click a colour box to change its colour; hover over a name for
what it means. The highlights follow the cuts and the objects you hide.
More: [Check before printing](inspect.md#check-before-printing). Built by [@covrig](https://github.com/covrig).

## Millimetres or inches

**Settings → Language and units → Lengths in** shows every length (sizes,
measurements, cuts, the grid and the plate) in millimetres or inches. Files are not changed.

## Choosing your slicer

![Settings window](screenshot-settings.png)

**Settings → Slicer → Default slicer.** Each slicer is marked *installed* or *not found*. If yours
is installed in an unusual place, click **Browse…** and select its program file. For a slicer that
is not in the list, choose **Custom program…**, give it a name and select its program: the `.exe` on
Windows, the `.app` on macOS, or the program file or AppImage on Linux.

The green button is renamed to match ("Open in OrcaSlicer"). The small **▾** arrow next to it lists
your other installed slicers, for opening a file in one of them just once.

## 3MF projects with several plates

A project from Bambu Studio, OrcaSlicer or Creality Print can have several plates. PrintView3D draws
every plate in its own place, with its number at the front-left corner.

![A project with four plates, numbered 1 to 4, and the Plates list in the side panel](screenshot-plates.png)

- **Plates** at the top of the side panel shows **All plates** or one alone, with the name you gave it in
  your slicer.
- With one plate chosen, the objects, the size, the preview picture, the toolpaths (if the project is
  sliced) and **Export STL** are those of that plate.
- **Open in slicer** always sends the whole project, with all its plates.
- A **sliced file** (`.gcode.3mf`) with several plates opens with its first plate. Under **Sliced plates** in
  the side panel you choose another one; its picture, print time and filament come along.

## Export STL from 3MF

With a 3MF project open, **Export STL** in the toolbar (`Ctrl+E`) saves its objects as plain STL
files, for example to share a model or open it in a program that does not read 3MF.

- A dialog lists every object with its name and triangle count, all ticked; untick what you don't
  need.
- **The arrow next to the button** offers every way directly: *All objects as one STL*, *One STL per
  object* and *Choose objects…* (the dialog). The one a click makes is shown in bold.
- **What a click does** (and `Ctrl+E`) is chosen in **Settings → Files → Export STL**: show the list
  of objects (the default), save everything as one STL, or save one STL per object. *Change what a
  click does…* at the bottom of the arrow's menu opens that setting.
- **One combined STL**: the ticked objects in one file, placed as they are on the plate.
- **One STL per object**: each file is named after its object and saved into a folder you choose
  (PrintView3D asks before replacing files that are already there).
- A file with only one object always goes straight to the Save dialog.
- **Raw geometry only:** modifiers, negative parts and support blockers / enforcers are left out
  (as recorded by Creality Print, OrcaSlicer, Bambu Studio and PrusaSlicer), and so are colours,
  materials and print settings. Sizes are in millimetres; the files are binary STL.

## ZIP files

Model downloads often come as a ZIP. Open it like any other file (**Open file or ZIP…** or drag it onto the
window); there is no need to unpack it first.

<table>
<tr>
<td width="50%"><img src="screenshot-zip-showall.png" alt="Four models from a ZIP side by side, with the list of files in the ZIP"><br><sub><b>Show all side by side</b>: tick or untick each model; the G-code opens on its own.</sub></td>
<td width="50%"><img src="screenshot-zip-gcode.png" alt="The sliced G-code from the same ZIP, with the file list"><br><sub>Click a file in the list, or use ↑ / ↓: here the sliced G-code from the same ZIP.</sub></td>
</tr>
</table>

- **Only the 3D files are used**: STL, 3MF, OBJ, PLY, OFF, glTF/GLB, STEP, FreeCAD and G-code.
  Pictures, PDFs, read-me files, web links, ZIPs inside the ZIP and the hidden `__MACOSX` folder
  are skipped, and the panel says how many were skipped.
- **A ZIP with one 3D file** opens just like that file.
- **More files** are listed in the side panel with a coloured label for their type (STL, 3MF,
  G-code, …) and a short explanation of each type. The first file is shown; click another one, or
  use **↑ / ↓**, to switch.
- **Show all side by side** places the models next to each other: up to three in one row, then a
  grid (four as 2 × 2, six as 3 × 2, nine as 3 × 3, …), spaced by their real size. Untick models in
  **Objects** to hide them. G-code, STEP and FreeCAD files are opened one at a time.
- **Open in slicer** sends the model you are looking at; in Show all, the ticked models. The arrow
  next to the button has **Send all models in the ZIP**.
- A slicer opens a **3MF as a project on its own**, so it cannot take a 3MF together with other
  files. When the models to send include a 3MF, PrintView3D asks: the 3MF project (with its
  plates and settings), the other models on one plate, or **everything as STL** (the project's
  objects become a plain STL, so all models go on one plate).

  <img src="screenshot-zip-send.png" alt="The Send to slicer dialog: the 3MF project, the other models, or everything as STL" width="520">

The 3D files are unpacked into PrintView3D's own cache folder (slicers need real files); the sizes
are checked first, so a damaged or malicious ZIP cannot fill your disk. Files from ZIPs opened more
than a day ago are removed automatically.

## Language

**Settings → Language and units → Language** switches the whole program immediately, including file dialogs and
standard buttons. English is the default; *Automatic* follows your system language. Arabic uses a
right-to-left layout; measurements always use Western digits (0.20 mm).
A wrong or missing word? The link on that page leads to [How to translate](TRANSLATING.md).

## Themes

A theme is a **style** — **Default**, **Gray**, **Graphite** (warm coffee tones) or **Ember**
(orange and teal) — in a **mode**: **Light**, **Dark** or **System** (follows the dark/light setting
of your computer, and switches along when that changes). Every style has a light and a dark version.

Choose in **Settings → Appearance → Theme** (a picture card per style and a Light / Dark / System
selector), or with the **palette icon** at the right end of the toolbar. **`Ctrl+T`** steps to the
next style; **`Ctrl+Shift+T`** switches between light and dark.

The switch is immediate; the 3D background, plate and grid change with it, while G-code and
model colours stay the same so they always match your slicer.

![Settings → Appearance with a picture card for every theme style](screenshot-theme-picker.png)

![The theme menu on the toolbar](screenshot-theme-menu.png)

![The same G-code in the Dark, Gray, Graphite and Light themes](screenshot-themes.png)

### Window transparency (Windows 11)

**Settings → Appearance → Window transparency** lets the toolbar, side panel and status bar show
what lies behind the window, in any theme:

- **Mica**: a soft tint of your desktop wallpaper (as in File Explorer).
- **Acrylic**: frosted glass that blurs the desktop and other windows behind it.
- **Off** (default): solid, as before.

The 3D view always stays solid. It takes effect after a restart: when you click OK, PrintView3D
asks **Restart now** (it closes and opens again, with the same file) or **Later**. Windows draws the
effect itself and shows a plain colour while the window is not active, and switches it off with
*Transparency effects* off in Windows Settings or in battery saver. Windows 10 and other systems
keep the normal look.

## Toolbar buttons

**Settings → Toolbar** (also **☰ → Customize toolbar…**, or right-click the gear or an empty spot on the toolbar) chooses which
buttons the toolbar shows, for a calmer toolbar if you don't use every feature:

- **Can be hidden:** Home, Open, Check, View, Measure, Screenshot, Theme and Settings.
- **Always shown:** the **☰** menu, Open in slicer, Export STL (3MF and CAD files), Plate and Fit.
- **The order never changes.** A hidden button only leaves the toolbar; Plate stays the first of the
  view buttons and Fit the last.
- **Nothing gets lost.** A hidden button keeps its key (`C`, `V`, `M`, `Ctrl+W`, …), and the **☰**
  menu has everything, including Check, View, Measure and the Theme menu.
- **Right-click a button for its settings.** Each button offers one item that opens Settings at
  that button's own options:

  | Right-click on | Opens |
  |---|---|
  | Theme | **Appearance** (the themes) |
  | Screenshot | **Files → Screenshots** (the folder, save without asking) |
  | Open in slicer | **Slicer** (the default slicer) |
  | Export STL | **Files → Export STL** (what a click does) |
  | Plate | **Viewer → Build plate** |
  | Check, View, Measure | **Viewer → Measure, View and Check** |
  | Settings, Home, Open, Fit or an empty spot | **Customize toolbar…** |

Under **Look** you choose how the view buttons (Plate, Check, View, Measure and Fit) are labelled:
**icon, name and key** (*Plate (P)*, the default), **icon and name** (*Plate*), **icon and key**
(*P*) or **icon only** (the tooltip names it). **Join the view buttons into one group** draws them
as one connected bar.

![Settings → Toolbar: buttons switched off, shorter labels and a joined group, shown live on the toolbar](assets/toolbar-settings.gif)

Every change shows in the window, and in the picture at the top of the page, right away: **OK**
keeps it, **Cancel** goes back. **Reset to defaults** shows every button again.

## Updates

**Settings → Updates** shows your version and has **Check for updates now**. You can also switch on
**Check for updates automatically (once a day)**; PrintView3D asks once whether you want this (on
the second start), and you can change it there at any time.

When a new version exists, the version in the bottom-right corner shows a **red dot** (`● v0.10.0 →
0.11.0`), and so does *Updates* in Settings. Click it to see **What's new**, then:

- **Windows (installed with Setup.exe): Install update.** PrintView3D downloads the new installer,
  checks its SHA-256 fingerprint against the one GitHub publishes, installs it (no questions, your
  settings are kept) and starts the new version.
- **Linux (AppImage) and the portable Windows zip: Download update** opens the release page;
  download the new file and replace the old one. The AppImage can also be updated with
  [AppImageUpdate](https://github.com/AppImageCommunity/AppImageUpdate), which downloads only the
  changed parts.
- **Skip this version** hides that version; the next one is shown again.

After an update, the first start shows **What's new** since the version you had, once, however
you updated (installer, winget, zip or AppImage). A fresh install doesn't show it by itself. Any time
later, **☰ → What's new** shows the notes of the version you have. They come with the program, so
they need no connection, and are in your language where they are translated (Arabic and Dutch,
and some versions in Romanian), otherwise in English.

![Settings → Updates when a new version is available](screenshot-updates.png)

### Updates and privacy

PrintView3D works offline. It connects to the internet **only** for updates, and only when you
click *Check for updates now* or have switched on the daily check:

| | |
|---|---|
| **What is contacted** | `api.github.com` (to ask for the newest release of this project) and, when you click *Install update*, the download from `github.com` |
| **How often** | At most once a day (automatic check), or when you click *Check for updates now* |
| **What is sent** | Only the request for the newest version, with the program name and version (`PrintView3D/0.10.0`). No personal data, no files, no usage statistics, no ID. |
| **What GitHub sees** | Like any website: your IP address. See [GitHub's privacy statement](https://docs.github.com/site-policy/privacy-policies/github-general-privacy-statement). |
| **How to turn it off** | Settings → Updates → untick *Check for updates automatically*. Nothing is contacted after that. |

## Smoother rotation on laptops

Many laptops have two graphics chips and run programs on the slower one by default.
**Settings → Viewer → Graphics** shows which one PrintView3D uses. If it says *Intel*, tick
**Use the high-performance graphics card** and click OK; choose **Restart now** (or **Later**, and
it switches the next time you start PrintView3D).

## Notes and limits

- Windows 10/11 and Linux (x86-64) are packaged and tested. The Mac versions (Apple silicon and Intel,
  macOS 14.4+) are in [beta](install.md#macos). ARM Linux (Raspberry Pi etc.) is not packaged yet.
- A 3MF *project* saved in one brand of slicer may lose its printer/print settings when opened in a
  different brand. The model itself loads fine; that's how the slicers behave.
- Size limits, to protect your computer from harmful files: a file can be at most 2 GB, a part inside a
  ZIP, 3MF or FreeCAD file at most 1 GB, and a ZIP can hold up to 500 3D files (4 GB together).
- File Explorer thumbnails are made for 3MF, STL, G-code and FreeCAD files; not yet for
  binary G-code (`.bgcode`), OBJ, PLY, OFF and glTF.
  On macOS, Quick Look covers 3MF, STL, G-code, FreeCAD, OBJ and PLY (not STEP, OFF or glTF).
- FreeCAD documents need an installed FreeCAD for the 3D view (PrintView3D does not include
  FreeCAD's geometry engine). Very old or very new FreeCAD versions may not open each other's files.
