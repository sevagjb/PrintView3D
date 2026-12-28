"""Settings dialog: a sidebar with one page per topic.

Language · Appearance · Slicer · FreeCAD · Files (default program) · Viewer (and graphics) ·
Keyboard and mouse · Updates · About. MainWindow.open_settings(page="updates") opens a given page.
"""

from __future__ import annotations

import os
import sys

from PySide6.QtCore import QDateTime, QEvent, QLocale, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QIcon, QKeySequence, QPainter, QPixmap
from PySide6.QtWidgets import (
    QApplication, QButtonGroup, QCheckBox, QComboBox, QDialog, QDialogButtonBox, QFileDialog, QFormLayout,
    QFrame, QGridLayout, QGroupBox, QHBoxLayout, QLabel, QLineEdit, QListWidget, QListWidgetItem, QMessageBox,
    QKeySequenceEdit, QPushButton, QScrollArea, QSizePolicy, QSlider, QStackedWidget, QToolButton, QVBoxLayout,
    QWidget,
)

from .. import APP_NAME, __version__, file_assoc, gpu, i18n, units
from .. import updates as up
from .. import freecad as fc
from .. import slicer as sl
from ..i18n import tr
from . import keys, theme, toolbar_prefs as tp
from . import update_ui
from .labels import assoc_status, plate_mode_label

PAGES = ["language", "appearance", "slicer", "freecad", "files", "viewer", "keys", "updates", "about"]


class SettingsDialog(QDialog):
    applied = Signal()                      # Apply: saved; the main window shows the new settings now

    def __init__(self, settings, parent=None, gpu_info=None, page: str = "", section: str = ""):
        super().__init__(parent)
        self.settings = settings
        self.restart_now = False            # OK chose "Restart now" (MainWindow.open_settings restarts)
        self._restart_asked = False         # asked once per dialog, not on every Apply
        self.setWindowTitle(tr("Settings"))
        self.setWindowFlag(Qt.WindowContextHelpButtonHint, False)
        outer = QVBoxLayout(self)
        body = QHBoxLayout()
        outer.addLayout(body, 1)
        self.nav = QListWidget()
        self.nav.setObjectName("settingsNav")
        self.nav.setIconSize(QSize(20, 20))
        self.nav.setFixedWidth(200)
        self.nav.setUniformItemSizes(True)
        self.nav.setSpacing(1)
        self.pages = QStackedWidget()
        body.addWidget(self.nav)
        body.addWidget(self.pages, 1)
        self.nav.currentRowChanged.connect(self.pages.setCurrentIndex)
        self._page_keys: list[str] = []
        # Boxes a toolbar button's right-click opens Settings at: section name -> (page, box).
        self._sections: dict[str, tuple[str, QWidget]] = {}

        # ---------------- Language ----------------
        g0 = QGroupBox(tr("Language"))
        l0 = QFormLayout(g0)
        self.lang_combo = QComboBox()
        self.lang_combo.addItem(tr("Automatic (system language)"), "auto")
        completion = i18n.completion()
        for code, name in i18n.LANGUAGES.items():
            label = name
            if code != "en" and completion.get(code, 0) < 50:
                label += "  " + tr("(incomplete)")
            self.lang_combo.addItem(label, code)
        self.lang_combo.setCurrentIndex(max(0, self.lang_combo.findData(settings.get("language", "en"))))
        k0 = QLabel(tr("Language"))
        k0.setObjectName("formKey")
        l0.addRow(k0, self.lang_combo)
        guide = f'<a href="{up.TRANSLATING_URL}">{tr("How to translate on GitHub")}</a>'
        help_lbl = QLabel(tr("Missing or wrong translation? Anyone can correct it on GitHub: {guide}")
                          .format(guide=guide))
        help_lbl.setObjectName("muted")
        help_lbl.setWordWrap(True)
        help_lbl.setOpenExternalLinks(True)
        l0.addRow(help_lbl)
        # Millimetres or inches: for everything that shows a length (units.py).
        gu = QGroupBox(tr("Units"))
        lu = QFormLayout(gu)
        self.units_combo = QComboBox()
        for u in units.UNITS:
            self.units_combo.addItem(tr(units.UNIT_NAMES[u]), u)
        self.units_combo.setCurrentIndex(max(0, self.units_combo.findData(settings.get("units", "mm"))))
        ku = QLabel(tr("Lengths in"))
        ku.setObjectName("formKey")
        # Nozzles are sold by their diameter in mm, also in inch countries: the nozzle width stays
        # in mm unless this box (beside the unit, only with inches) says otherwise.
        units_row = QWidget()
        ur = QHBoxLayout(units_row)
        ur.setContentsMargins(0, 0, 0, 0)
        ur.addWidget(self.units_combo)
        self.nozzle_in_cb = QCheckBox(tr("Nozzle width in inches too"))
        self.nozzle_in_cb.setToolTip(tr("Nozzles are sold by their diameter in millimetres (0.4 mm), so the "
                                        "Check section shows the nozzle width in millimetres unless this is "
                                        "ticked."))
        self.nozzle_in_cb.setChecked(bool(settings.get("nozzle_in_inches", False)))
        ur.addWidget(self.nozzle_in_cb)
        ur.addStretch(1)
        self.units_combo.currentIndexChanged.connect(lambda _=0: self._nozzle_box_state())
        self._nozzle_box_state()
        lu.addRow(ku, units_row)
        units_hint = QLabel(tr("Used for sizes, measurements, the grid and the plate size. Files are not "
                               "changed: 3D files are always in millimetres."))
        units_hint.setObjectName("muted")
        units_hint.setWordWrap(True)
        lu.addRow(units_hint)
        self._add_page("language", tr("Language and units"), [g0, gu])

        # ---------------- Appearance ----------------
        # A mode (Light / Dark / System) and four style cards, each a small picture of PrintView3D
        # in that style and mode. Clicking switches every window right away; Cancel puts back the
        # theme from when Settings opened.
        gt = QGroupBox(tr("Theme"))
        lt = QVBoxLayout(gt)
        lt.setSpacing(10)
        self._theme_at_open = settings.get("theme", "auto")
        if not theme.is_valid_choice(self._theme_at_open):
            self._theme_at_open = "auto"
        self._theme_choice = self._theme_at_open
        self._style, self._mode = theme.split_choice(self._theme_at_open)
        mode_row = QHBoxLayout()
        self.mode_selector = Segmented([(m, tr(theme.MODE_NAMES[m]), m) for m in theme.MODES])
        self.mode_selector.set_value(self._mode)
        self.mode_selector.changed.connect(self._choose_mode)
        mode_row.addWidget(self.mode_selector)
        mode_hint = QLabel(tr("System follows the light or dark setting of your computer."))
        mode_hint.setObjectName("muted")
        mode_hint.setWordWrap(True)
        mode_row.addSpacing(8)
        mode_row.addWidget(mode_hint, 1)
        lt.addLayout(mode_row)
        cards = QHBoxLayout()
        cards.setSpacing(10)
        self.theme_group = QButtonGroup(self)
        self.theme_group.setExclusive(True)
        self.theme_cards: dict[str, QToolButton] = {}
        for style in theme.STYLES:
            card = QToolButton()
            card.setObjectName("themeCard")
            card.setCheckable(True)
            card.setCursor(Qt.PointingHandCursor)
            card.setToolButtonStyle(Qt.ToolButtonTextUnderIcon)
            card.setIconSize(QSize(112, 70))
            card.setText(tr(theme.STYLE_NAMES[style]))
            card.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
            card.setChecked(style == self._style)
            card.clicked.connect(lambda _=False, k=style: self._choose_style(k))
            self.theme_group.addButton(card)
            self.theme_cards[style] = card
            cards.addWidget(card)
        self._draw_theme_cards()
        lt.addLayout(cards)
        theme_note = QLabel(tr("Pick a style and a mode to try it right away. OK keeps it, Cancel goes back."))
        theme_note.setObjectName("muted")
        theme_note.setWordWrap(True)
        lt.addWidget(theme_note)

        ga = QGroupBox(tr("Window transparency"))
        la = QVBoxLayout(ga)
        la.setSpacing(8)
        from .. import win_mica
        self.backdrop_selector = Segmented([("off", tr("Off"), "off"), ("mica", tr("Mica"), "mica"),
                                            ("acrylic", tr("Acrylic"), "acrylic")])
        self.backdrop_selector.set_value(win_mica.choice(settings) if win_mica.supported() else "off")
        self.backdrop_selector.setEnabled(win_mica.supported())
        backdrop_row = QHBoxLayout()
        backdrop_row.addWidget(self.backdrop_selector)
        backdrop_hint = QLabel(tr("Mica: a soft tint of your wallpaper. Acrylic: frosted glass."))
        backdrop_hint.setObjectName("muted")
        backdrop_hint.setWordWrap(True)
        backdrop_row.addSpacing(8)
        backdrop_row.addWidget(backdrop_hint, 1)
        la.addLayout(backdrop_row)
        mica_note = QLabel(tr("Windows 11 only. Takes effect after restarting PrintView3D. Windows shows a "
                              "plain colour while the window is not active.")
                           if win_mica.supported() else tr("Needs Windows 11."))
        mica_note.setObjectName("muted")
        mica_note.setWordWrap(True)
        la.addWidget(mica_note)
        self._add_page("appearance", tr("Appearance"), [gt, ga], keep_titles=True)

        # ---------------- Toolbar ----------------
        self._add_page("toolbar", tr("Toolbar"), self._build_toolbar_page(settings), keep_titles=True)

        # ---------------- Slicer ----------------
        self._paths = dict(settings.get("slicer_paths") or {})
        self._custom = dict(settings.get("custom_slicer") or {})
        self._installed = sl.detect_installed(self._paths)
        g1 = QGroupBox(tr("Slicer"))
        l1 = QVBoxLayout(g1)
        form = QFormLayout()
        self.slicer_combo = QComboBox()
        for s_ in sl.SLICERS:
            tag = tr("installed") if s_.id in self._installed else tr("not found")
            self.slicer_combo.addItem(f"{s_.name}   ({tag})", s_.id)
        self.slicer_combo.addItem(tr("Custom program…"), sl.CUSTOM)
        k = QLabel(tr("Default slicer"))
        k.setObjectName("formKey")
        form.addRow(k, self.slicer_combo)
        self.custom_name = QLineEdit(self._custom.get("name", ""))
        self.custom_name.setPlaceholderText(tr("Name shown on the button, e.g. SuperSlicer"))
        self.custom_name_label = QLabel(tr("Name"))
        self.custom_name_label.setObjectName("formKey")
        form.addRow(self.custom_name_label, self.custom_name)
        l1.addLayout(form)
        row = QHBoxLayout()
        self.slicer_edit = QLineEdit()
        browse = QPushButton(tr("Browse…"))
        browse.clicked.connect(self._browse)
        self.detect_btn = QPushButton(tr("Detect"))
        self.detect_btn.clicked.connect(self._detect)
        row.addWidget(self.slicer_edit, 1)
        row.addWidget(browse)
        row.addWidget(self.detect_btn)
        l1.addLayout(row)
        self.slicer_status = QLabel()
        self.slicer_status.setObjectName("muted")
        self.slicer_status.setWordWrap(True)
        l1.addWidget(self.slicer_status)
        self._add_page("slicer", tr("Slicer"), [g1])

        # ---------------- FreeCAD ----------------
        gf = QGroupBox(tr("FreeCAD"))
        lf = QVBoxLayout(gf)
        fc_help = QLabel(tr("FreeCAD files (.FCStd) are shown in 3D with the help of your installed "
                            "FreeCAD. Without it, PrintView3D shows the preview picture and the object list."))
        fc_help.setObjectName("muted")
        fc_help.setWordWrap(True)
        lf.addWidget(fc_help)
        row_f = QHBoxLayout()
        self.freecad_edit = QLineEdit(settings.get("freecad_path", ""))
        self.freecad_edit.setPlaceholderText(tr("Found automatically"))
        self.freecad_edit.textChanged.connect(self._update_freecad_status)
        row_f.addWidget(self.freecad_edit, 1)
        fb = QPushButton(tr("Browse…"))
        fb.clicked.connect(self._browse_freecad)
        row_f.addWidget(fb)
        lf.addLayout(row_f)
        self.freecad_status = QLabel()
        self.freecad_status.setObjectName("muted")
        self.freecad_status.setWordWrap(True)
        lf.addWidget(self.freecad_status)
        self.cad_ask_cb = QCheckBox(tr("Ask before FreeCAD opens files from the internet"))
        self.cad_ask_cb.setChecked(bool(settings.get("cad_ask", True)))
        lf.addWidget(self.cad_ask_cb)
        ask_help = QLabel(tr("For new FreeCAD and STEP files that were downloaded or came in a ZIP."))
        ask_help.setObjectName("muted")
        ask_help.setWordWrap(True)
        lf.addWidget(ask_help)
        self._add_page("freecad", tr("FreeCAD"), [gf])
        self._update_freecad_status()

        current_id = sl.resolve(settings, installed=self._installed)[0] or sl.SLICERS[0].id
        self._current_id = current_id
        self.slicer_combo.setCurrentIndex(max(0, self.slicer_combo.findData(current_id)))
        self._load_slicer_fields()
        self.slicer_combo.currentIndexChanged.connect(self._slicer_changed)
        self.slicer_edit.textChanged.connect(self._update_slicer_status)

        # ---------------- Opening files ----------------
        go = QGroupBox(tr("Opening files"))
        lo = QVBoxLayout(go)
        self.new_window_cb = QCheckBox(tr("Open each file in a new window"))
        self.new_window_cb.setChecked(bool(settings.get("new_window", False)))
        lo.addWidget(self.new_window_cb)
        nw_note = QLabel(tr("Off: a file you double-click while PrintView3D is open is shown in the window "
                            "that is already open. On: every file gets its own window. Starting "
                            "PrintView3D without a file always opens a new window."))
        nw_note.setObjectName("muted")
        nw_note.setWordWrap(True)
        lo.addWidget(nw_note)

        # ---------------- Export STL ----------------
        ge = QGroupBox(tr("Export STL"))
        self._sections["export"] = ("files", ge)
        le = QFormLayout(ge)
        self.export_combo = QComboBox()
        for label, mode in ((tr("Show the list of objects"), "dialog"),
                            (tr("Save everything as one STL"), "combined"),
                            (tr("Save one STL per object"), "per_object")):
            self.export_combo.addItem(label, mode)
        current = settings.get("export_mode", "dialog")
        self.export_combo.setCurrentIndex(max(0, self.export_combo.findData(current)))
        ke = QLabel(tr("When I click Export STL"))
        ke.setObjectName("formKey")
        le.addRow(ke, self.export_combo)
        export_key = keys.native(keys.current(settings)["export"])
        ex_note = QLabel(((tr("{key} does the same.").format(key=export_key) + " ") if export_key else "")
                         + tr("The arrow next to the button always offers all three ways. A file with only "
                              "one object is always saved straight away."))
        ex_note.setObjectName("muted")
        ex_note.setWordWrap(True)
        le.addRow(ex_note)

        # ---------------- Screenshots ----------------
        # Normally Screenshot asks where to save each picture; ticked, it saves straight into
        # this folder, named after the file and the time.
        gs = QGroupBox(tr("Screenshots"))
        self._sections["screenshots"] = ("files", gs)
        ls = QVBoxLayout(gs)
        self.shot_auto_cb = QCheckBox(tr("Save screenshots straight to this folder, without asking"))
        self.shot_auto_cb.setChecked(bool(settings.get("screenshot_auto", False)))
        ls.addWidget(self.shot_auto_cb)
        self.shot_row = QWidget()
        row_s = QHBoxLayout(self.shot_row)
        row_s.setContentsMargins(0, 0, 0, 0)
        self.shot_edit = QLineEdit(settings.get("screenshot_folder", "") or "")
        self.shot_edit.setPlaceholderText(default_screenshot_folder())
        row_s.addWidget(self.shot_edit, 1)
        sb = QPushButton(tr("Browse…"))
        sb.clicked.connect(self._browse_screenshots)
        row_s.addWidget(sb)
        ls.addWidget(self.shot_row)
        self.shot_row.setEnabled(self.shot_auto_cb.isChecked())
        self.shot_auto_cb.toggled.connect(self.shot_row.setEnabled)
        shot_note = QLabel(tr("Off: Screenshot asks where to save each picture. On: it is saved here at once, "
                              "named after the file and the time."))
        shot_note.setObjectName("muted")
        shot_note.setWordWrap(True)
        ls.addWidget(shot_note)

        # ---------------- File associations ----------------
        g2 = QGroupBox(tr("Default program for 3D files"))
        l2 = QVBoxLayout(g2)
        if file_assoc.needs_confirmation():
            info_text = tr("Register PrintView3D so it can open .stl, .3mf and .gcode files when you "
                           "double-click them. Windows then asks you to confirm it as the default app — "
                           "that last step is done by Windows itself and can be changed back at any time.")
        else:
            info_text = tr("Add PrintView3D to your applications menu and to \"Open with\", and make it "
                           "the default app for .stl, .3mf and .gcode files. Remove registration undoes it.")
        info = QLabel(info_text + " " + tr('OBJ, PLY, OFF, glTF and STEP files are only added to "Open with".'))
        info.setWordWrap(True)
        info.setObjectName("muted")
        l2.addWidget(info)
        self.assoc_form = QFormLayout()
        self.assoc_form.setVerticalSpacing(6)
        l2.addLayout(self.assoc_form)
        self.assoc_labels = {}
        for ext in file_assoc.EXTENSIONS:
            lab = QLabel("-")
            self.assoc_labels[ext] = lab
            key = QLabel(ext)
            key.setObjectName("formKey")
            self.assoc_form.addRow(key, lab)
        btns = QHBoxLayout()
        self.reg_btn = QPushButton(tr("Register && choose as default…") if file_assoc.needs_confirmation()
                                   else tr("Register && make default"))
        self.reg_btn.setObjectName("primary")
        self.reg_btn.clicked.connect(self._register)
        self.unreg_btn = QPushButton(tr("Remove registration"))
        self.unreg_btn.clicked.connect(self._unregister)
        btns.addWidget(self.reg_btn)
        btns.addWidget(self.unreg_btn)
        btns.addStretch(1)
        l2.addLayout(btns)
        self.assoc_note = QLabel()
        self.assoc_note.setWordWrap(True)
        self.assoc_note.setObjectName("muted")
        l2.addWidget(self.assoc_note)
        # macOS gives files to the open PrintView3D by itself, so the choice does not apply there.
        self._add_page("files", tr("Files"), [ge, gs, g2] if sys.platform == "darwin" else [go, ge, gs, g2],
                       keep_titles=True)

        # ---------------- Viewer ----------------
        # Three boxes: Build plate (the grid, its numbers and the plate), Other (the rest of the
        # 3D view: travel moves, view cube, Measure, Clip, Check) and Graphics.
        # Build plate has two columns, so the box stays short and has room for more options:
        #   left: the plate itself (grid on/off, axes, which plate, its size)
        #   right: the grid's numbers and lines (numbers on/off, their spacing, the two line spacings)
        # A window too narrow for both (a small screen, long words in some languages) shows the
        # right column under the left one instead of cutting it off (_TwoColumns).
        g3 = QGroupBox(tr("Build plate"))
        self._sections["plate"] = ("viewer", g3)
        plate_left, plate_right = QWidget(), QWidget()
        ll, lr = QGridLayout(plate_left), QGridLayout(plate_right)
        for lay in (ll, lr):
            lay.setContentsMargins(0, 0, 0, 0)
        ll.setColumnStretch(2, 1)                   # the left column keeps to the left
        lr.setColumnStretch(1, 1)                   # spare width goes before the right dropdowns,
        right = Qt.AlignRight | Qt.AlignVCenter     # which sit at the box's edge (left in Arabic)
        # The settings of the toolbar's Measure, View and Check (named after those buttons).
        g_other = QGroupBox(tr("Measure, View and Check"))
        self._sections["measure"] = ("viewer", g_other)
        l_other = QVBoxLayout(g_other)
        self.travel_cb = QCheckBox(tr("Show travel moves when opening G-code"))
        self.travel_cb.setChecked(bool(settings.get("show_travel")))
        self.bed_cb = QCheckBox(tr("Show build plate grid"))
        self.bed_cb.setChecked(bool(settings.get("show_bed", True)))
        self.cube_cb = QCheckBox(tr("Show the view cube (top-right corner of the 3D view)"))
        self.cube_cb.setChecked(bool(settings.get("show_view_cube", True)))
        l_other.addWidget(self.travel_cb)
        l_other.addWidget(self.cube_cb)
        ll.addWidget(self.bed_cb, 0, 0, 1, 3)
        # X/Y/Z arrows on the plate, beside the model (off by default).
        self.plate_axes_cb = QCheckBox(tr("Also show the X, Y and Z axes on the build plate"))
        self.plate_axes_cb.setChecked(bool(settings.get("show_plate_axes", False)))
        self.plate_axes_cb.setToolTip(tr("Small arrows pointing along X, Y and Z, beside the back-right corner of the "
                                         "model, in addition to the marker in the corner of the view."))
        ll.addWidget(self.plate_axes_cb, 1, 0, 1, 3)
        # Numbers in millimetres along the plate's major grid lines (grid_labels.py); off by default.
        self.grid_labels_cb = QCheckBox(tr("Show scale numbers on the grid"))
        self.grid_labels_cb.setChecked(bool(settings.get("show_grid_labels", False)))
        self.grid_labels_cb.setToolTip(tr("Small numbers along the edges of the build plate, on its major "
                                          "grid lines. Hidden while you look from under the plate."))
        lr.addWidget(self.grid_labels_cb, 0, 0, 1, 2)
        # How far apart the numbers are: automatic (the grid's major lines, 50 mm on a normal plate)
        # or a spacing of your own, for example 10 mm.
        self.grid_step_row = QWidget()
        step_layout = QHBoxLayout(self.grid_step_row)
        step_layout.setContentsMargins(0, 0, 0, 0)
        self.grid_step_label = QLabel(tr("Spacing of the numbers"))
        self.grid_step_label.setObjectName("formKey")
        self.grid_step_combo = QComboBox()
        self.grid_step_combo.setToolTip(tr("Automatic: as many numbers as fit at the zoom you look at, on the grid "
                                           "lines and never closer than the fine lines. Or choose a spacing of "
                                           "your own."))
        # The three spacings (numbers, fine lines, main lines) are kept per unit: in millimetres
        # and in inches the sensible values differ. Switching the unit above shows the other set.
        self._spacing_choice = {u: {key: float(settings.get(key + ("_in" if u == "in" else ""), 0) or 0)
                                    for key in ("grid_labels_step", "grid_minor", "grid_major")}
                                for u in units.UNITS}
        self._spacing_unit = settings.get("units", "mm") if settings.get("units", "mm") in units.UNITS else "mm"
        step_layout.addWidget(self.grid_step_combo)
        lr.addWidget(self.grid_step_label, 1, 0)
        lr.addWidget(self.grid_step_row, 1, 1, right)
        for wdg in (self.grid_step_label, self.grid_step_row):
            wdg.setEnabled(self.grid_labels_cb.isChecked())
            self.grid_labels_cb.toggled.connect(wdg.setEnabled)
        # Grid lines: a fine line every ..., a main line every ... (automatic: as before).
        self.grid_minor_combo = QComboBox()
        self.grid_major_combo = QComboBox()
        kmin = QLabel(tr("Grid lines every"))
        kmin.setObjectName("formKey")
        kmaj = QLabel(tr("Main grid lines every"))
        kmaj.setObjectName("formKey")
        lr.addWidget(kmin, 2, 0)
        lr.addWidget(self.grid_minor_combo, 2, 1, right)
        lr.addWidget(kmaj, 3, 0)
        lr.addWidget(self.grid_major_combo, 3, 1, right)
        self._spacing_combos = {"grid_labels_step": self.grid_step_combo, "grid_minor": self.grid_minor_combo,
                                "grid_major": self.grid_major_combo}
        self._fill_spacing_combos()
        for key, combo in self._spacing_combos.items():
            combo.currentIndexChanged.connect(lambda _=0, k=key: self._remember_spacing(k))
        self.grid_minor_combo.currentIndexChanged.connect(lambda _=0: self._match_major_spacing())
        self.units_combo.currentIndexChanged.connect(lambda _=0: self._units_changed())
        # Which plate (also in the Plate button's menu), issue #61.
        from .scene import PLATE_MODES
        self.plate_combo = QComboBox()
        for mode in PLATE_MODES:
            self.plate_combo.addItem(plate_mode_label(mode).rstrip("…"), mode)
        self.plate_combo.setCurrentIndex(max(0, self.plate_combo.findData(settings.get("plate_mode", "printer"))))
        kp = QLabel(tr("Plate"))                    # in the Build plate box: "Plate" is enough
        kp.setObjectName("formKey")
        ll.addWidget(kp, 2, 0)
        ll.addWidget(self.plate_combo, 2, 1)
        size = settings.get("plate_size", [300, 300])
        self.plate_size_row = QWidget()
        size_layout = QHBoxLayout(self.plate_size_row)
        size_layout.setContentsMargins(0, 0, 0, 0)
        from .length_spin import LengthSpin
        self.plate_w_spin = LengthSpin(10, 5000, unit=self._spacing_unit)
        self.plate_d_spin = LengthSpin(10, 5000, unit=self._spacing_unit)
        for spin, value in ((self.plate_w_spin, size[0]), (self.plate_d_spin, size[1])):
            try:
                spin.set_mm(float(value))
            except (TypeError, ValueError):
                spin.set_mm(300)
        size_layout.addWidget(self.plate_w_spin, 1)     # the two fields share the row's width,
        size_layout.addWidget(QLabel("×"))
        size_layout.addWidget(self.plate_d_spin, 1)     # which is the Plate dropdown's (see below)
        ks = QLabel(tr("Plate size"))
        ks.setObjectName("formKey")
        ll.addWidget(ks, 3, 0)
        ll.addWidget(self.plate_size_row, 3, 1)
        self.plate_combo.currentIndexChanged.connect(
            lambda _=0: self.plate_size_row.setEnabled(self.plate_combo.currentData() == "custom"))
        self.plate_size_row.setEnabled(self.plate_combo.currentData() == "custom")
        other_form = QFormLayout()
        # View -> Clip: how strongly the cut-away part (ghost and outline) and the cutting plane
        # are drawn, each with its own slider (#66). They change the 3D view while you drag;
        # Cancel puts them back. Same columns as Build plate and Plate size.
        # Measure: how thick its lines are (1 .. 10 pixels); also tried live, Cancel puts it back.
        try:
            self._line_at_open = min(10, max(1, int(round(float(settings.get("measure_line_width", 4))))))
        except (TypeError, ValueError):
            self._line_at_open = 4
        self.line_slider = self._strength_row(
            other_form, tr("Measurement lines"), self._line_at_open, self._preview_line_width,
            tr("How thick the lines of Measure are."), lo=1, hi=10, left=tr("Thinner"), right=tr("Thicker"))
        from .scene import Scene
        self._ghost_at_open = Scene._strength(settings.get("ghost_strength"))
        self._plane_at_open = Scene._strength(settings.get("plane_strength"))
        self.ghost_slider = self._strength_row(
            other_form, tr("Cut-away part"), self._ghost_at_open, self._preview_ghost_strength,
            tr("How strongly the cut-away part is drawn when you use Clip in the View menu."))
        self.plane_slider = self._strength_row(
            other_form, tr("Cutting plane"), self._plane_at_open, self._preview_plane_strength,
            tr("How strongly the cutting plane is drawn when you use Clip in the View menu."))
        # Both cuts on (View section): normally each cutting plane stops where the other cut is, so
        # the two meet in a clean corner. This keeps both planes whole instead.
        self.cut_planes_cb = QCheckBox(tr("Don't let the two cutting planes cut each other"))
        self.cut_planes_cb.setChecked(bool(settings.get("cut_planes_whole", False)))
        self.cut_planes_cb.setToolTip(tr("With both cuts on, each cutting plane is drawn whole instead of "
                                         "stopping where the other cut is."))
        l_other.addLayout(other_form)
        l_other.addWidget(self.cut_planes_cb)
        # View -> Clip: a knob on each cutting plane, to move the cut by dragging it in the 3D view
        # (the sliders still work as well).
        self.clip_handles_cb = QCheckBox(tr("Also move the cutting planes by dragging them in the 3D view"))
        self.clip_handles_cb.setChecked(bool(settings.get("clip_handles", False)))
        self.clip_handles_cb.setToolTip(tr("Each cutting plane gets a round handle. Drag it to move the plane; "
                                           "the sliders still work too."))
        l_other.addWidget(self.clip_handles_cb)
        # Check: keep the colours picked for the highlights (otherwise they are the defaults again
        # at every start).
        self.check_colors_cb = QCheckBox(tr("Remember the colours of the Check section on restart"))
        self.check_colors_cb.setChecked(bool(settings.get("check_keep_colors", False)))
        self.check_colors_cb.setToolTip(tr("Off: the Check colours you pick last until PrintView3D closes."))
        l_other.addWidget(self.check_colors_cb)
        # The labels of Build plate's left column and of this box's rows are as wide as the widest,
        # so the Plate dropdown, the plate size and the sliders start in one column.
        if other_form.horizontalSpacing() >= 0:
            ll.setHorizontalSpacing(other_form.horizontalSpacing())
            lr.setHorizontalSpacing(other_form.horizontalSpacing())
        keys_col = [kp, ks]
        keys_col += [other_form.labelForField(other_form.itemAt(i, QFormLayout.FieldRole).widget())
                     for i in range(other_form.rowCount()) if other_form.itemAt(i, QFormLayout.FieldRole)]
        keys_col = [k for k in keys_col if k is not None]
        if keys_col:
            width = max(k.sizeHint().width() for k in keys_col)
            for k in keys_col:
                k.setMinimumWidth(width)
        left_keys_width = kp.minimumWidth()
        right_keys = (self.grid_step_label, kmin, kmaj)
        right_fields = (self.grid_step_row, self.grid_minor_combo, self.grid_major_combo)

        def plate_columns_changed(stacked: bool):
            """One under the other: the right column's rows look like the left one's (their names as
            wide, their dropdowns starting where Plate's does). Side by side: dropdowns at the edge."""
            both = max([left_keys_width] + [k.sizeHint().width() for k in right_keys])
            for k in (kp, ks):
                k.setMinimumWidth(both if stacked else left_keys_width)
            for k in right_keys:
                k.setMinimumWidth(both if stacked else 0)
            for f in right_fields:
                lr.setAlignment(f, (Qt.AlignLeft if stacked else Qt.AlignRight) | Qt.AlignVCenter)

        self.plate_columns = _TwoColumns(plate_left, plate_right, on_change=plate_columns_changed)
        l3 = QVBoxLayout(g3)
        l3.addWidget(self.plate_columns)

        # ---------------- Start page ----------------
        g_start = QGroupBox(tr("Start page"))
        l_start = QVBoxLayout(g_start)
        self.recent_preview_cb = QCheckBox(tr("Show a preview of recent files when the mouse is over them"))
        self.recent_preview_cb.setChecked(bool(settings.get("recent_preview", True)))
        self.recent_preview_cb.setToolTip(
            tr("Off: no preview card, and the files are not read until you open them (handy on a slow "
               "network drive)."))
        l_start.addWidget(self.recent_preview_cb)

        # ---------------- Graphics ----------------
        g4 = QGroupBox(tr("Graphics"))
        l4 = QVBoxLayout(g4)
        gpu_name = (gpu_info or {}).get("GPU") or tr("unknown")
        self.gpu_label = QLabel(tr("Drawing with: {gpu}").format(gpu=f"<b>{gpu_name}</b>"))
        self.gpu_label.setWordWrap(True)
        l4.addWidget(self.gpu_label)
        self.gpu_cb = QCheckBox(tr("Use the high-performance graphics card (recommended on laptops)"))
        self.gpu_cb.setEnabled(gpu.is_supported())
        self.gpu_cb.setChecked(gpu.high_performance_enabled())
        self.gpu_cb.setVisible(sys.platform == "win32")
        l4.addWidget(self.gpu_cb)
        if gpu.is_supported():
            hint = tr("Takes effect after restarting PrintView3D.")
        elif sys.platform == "win32":
            hint = tr("Available in the installed PrintView3D.exe.")
        else:
            hint = tr("On laptops with two graphics chips, start PrintView3D from the applications menu "
                      "(after Register on the Files page) — the menu entry asks for the dedicated GPU — or "
                      "use your desktop's \"Launch using Dedicated Graphics Card\" option.")
        if gpu.looks_integrated(gpu_name):
            hint = tr("This looks like the built-in (slower) graphics. Tick the box and restart "
                      "for smoother rotation.") + " " + hint
        self.gpu_hint = QLabel(hint)
        self.gpu_hint.setWordWrap(True)
        self.gpu_hint.setObjectName("muted")
        l4.addWidget(self.gpu_hint)
        self._add_page("viewer", tr("Viewer"), [g3, g_other, g_start, g4], keep_titles=True)

        self._add_page("keys", tr("Keyboard and mouse"), [self._build_mouse(), self._build_keys()],
                       keep_titles=True)
        self._add_page("updates", tr("Updates"), [self._build_updates()])
        self._add_page("about", tr("About"), [self._build_about(gpu_info)])

        # Apply saves and shows the settings without closing; OK does the same and closes.
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Apply | QDialogButtonBox.Cancel)
        bb.button(QDialogButtonBox.Ok).setObjectName("primary")     # in the theme's primary colour
        self.apply_btn = bb.button(QDialogButtonBox.Apply)
        self.apply_btn.clicked.connect(lambda: self._save(close=False))
        bb.accepted.connect(self._save)
        bb.rejected.connect(self.reject)
        outer.addWidget(bb)

        self._update_assoc_status()
        self._refresh_updates()
        self._even_combo_widths()
        # The page asked for (or the page of the box asked for), or the one open when Settings
        # was last closed.
        if section in self._sections:
            page = self._sections[section][0]
        if page not in self._page_keys:
            page = settings.get("settings_page", "")
        self.nav.setCurrentRow(self._page_keys.index(page) if page in self._page_keys else 0)
        self.nav.currentRowChanged.connect(self._remember_page)
        self._initial_size()
        self._section_at_open = section           # scrolled to once the window is laid out (showEvent)

    def _remember_page(self, row: int):
        if 0 <= row < len(self._page_keys):
            self.settings.set("settings_page", self._page_keys[row])

    def _even_combo_widths(self):
        """The dropdowns of the Build plate box line up in every language and unit: the three of
        the right column are as wide as the widest of them needs to be, and in the left column the
        Plate dropdown and the plate size under it are equally wide."""
        combos = [c for c in (getattr(self, "grid_step_combo", None), getattr(self, "grid_minor_combo", None),
                              getattr(self, "grid_major_combo", None)) if c is not None]
        for c in combos:
            c.setMinimumWidth(0)
            c.setMaximumWidth(16777215)
        if combos:
            width = max([150] + [c.sizeHint().width() for c in combos])
            for c in combos:
                c.setFixedWidth(width)
        plate, size = getattr(self, "plate_combo", None), getattr(self, "plate_size_row", None)
        if plate is not None and size is not None:
            for w in (plate, size):
                w.setMinimumWidth(0)
                w.setMaximumWidth(16777215)
            width = max(plate.sizeHint().width(), size.sizeHint().width())
            plate.setFixedWidth(width)
            size.setFixedWidth(width)

    # ---------------------------------------------------------------- pages
    def _add_page(self, key: str, title: str, widgets: list, keep_titles: bool = False):
        page = QWidget()
        v = QVBoxLayout(page)
        v.setContentsMargins(16, 0, 6, 0)
        head = QLabel(title)
        head.setObjectName("pageTitle")
        v.addWidget(head)
        for w in widgets:
            if isinstance(w, QGroupBox) and not keep_titles:
                w.setTitle("")                          # the page title already says it
            v.addWidget(w)
        v.addStretch(1)
        scroll = QScrollArea()                          # long pages scroll on small screens
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        scroll.setWidget(page)
        self.pages.addWidget(scroll)
        item = QListWidgetItem(theme.nav_icon(key), title)
        item.setData(Qt.UserRole, key)
        # Fixed row height. (Height from style-sheet padding is measured differently by
        # Windows' drawing, which made the highlight bigger than its row.)
        item.setSizeHint(QSize(0, self.nav.fontMetrics().height() + 20))
        self.nav.addItem(item)
        self._page_keys.append(key)

    def _initial_size(self):
        """Wide enough for the pages and tall enough for the longest page of settings, so none of
        them needs a scroll bar - unless the screen is too small for that (then the page scrolls).
        The long list of keys doesn't count: it scrolls instead."""
        screen = (self.parent().screen() if self.parent() is not None else QApplication.primaryScreen())
        avail = screen.availableGeometry() if screen is not None else None
        buttons = self.findChild(QDialogButtonBox).sizeHint().height()
        m = self.layout().contentsMargins()
        # Wide enough for the widest page too (Viewer, with its two columns, in long languages).
        widest = max(self.pages.widget(i).widget().sizeHint().width() for i in range(self.pages.count())
                     if self._page_keys[i] not in ("about", "keys"))
        beside = self.nav.width() + m.left() + m.right() + 32      # the list of pages and the margins
        w = max(860, widest + beside)
        if avail is not None:
            w = min(w, int(avail.width() * 0.9))
        # As tall as the tallest page is at that width: a page whose columns don't fit side by side
        # (Viewer on a narrow screen) puts them under each other and is taller than its size hint.
        page_width = max(200, w - beside)

        def page_height(page) -> int:
            page.layout().activate()
            return max(page.sizeHint().height(), page.layout().totalHeightForWidth(page_width))

        tallest = max(page_height(self.pages.widget(i).widget()) for i in range(self.pages.count())
                      if self._page_keys[i] not in ("about", "keys"))
        h = max(580, tallest + buttons + m.top() + m.bottom() + 24)
        if avail is not None:
            h = min(h, int(avail.height() * 0.9))
        self.resize(w, h)

    def showEvent(self, e):
        super().showEvent(e)
        if not getattr(self, "_fitted", False):
            self._fitted = True
            self._fit_to_pages()
            if self._section_at_open:
                self.show_page("", self._section_at_open)

    def _fit_to_pages(self):
        """Once, when Settings opens: _initial_size works from sizes estimated before the theme's
        fonts and paddings are applied, and can come out a little small. Now that the real sizes are
        known, widen the window until Viewer's two columns fit side by side and make it tall enough
        for the tallest page, as far as the screen allows. Done before the window is drawn.

        Measured with the Viewer page showing, whatever page Settings opens on: Qt only lays out
        the page that is showing, and a hidden Viewer page still has the width it had before the
        window was sized, so its two columns looked as if they fit. Settings then opened narrower
        from Customize toolbar, Updates or About than from the Settings button, and Viewer's
        Build plate box went one under the other there. Now it opens at one size from everywhere."""
        screen = self.screen() or QApplication.primaryScreen()
        if screen is None:
            return
        avail = screen.availableGeometry()
        max_w, max_h = int(avail.width() * 0.9), int(avail.height() * 0.9)
        cols = getattr(self, "plate_columns", None)
        shown = self.pages.currentIndex()
        if "viewer" in self._page_keys:
            self.pages.setCurrentIndex(self._page_keys.index("viewer"))    # not drawn: only measured
        try:
            self._fit_loop(avail, max_w, max_h, cols)
        finally:
            self.pages.setCurrentIndex(shown)

    def _fit_loop(self, avail, max_w: int, max_h: int, cols):
        for _ in range(4):
            QApplication.sendPostedEvents(None, QEvent.LayoutRequest)       # lay the pages out now
            w, h = self.width(), self.height()
            if cols is not None and cols.width() > 0 and cols.width() < cols.needed_width():
                w = min(max_w, w + cols.needed_width() - cols.width() + 2)
            if w == self.width():                    # the width is settled: now the height
                view = self.pages.currentWidget().viewport()
                need = 0
                for i in range(self.pages.count()):
                    if self._page_keys[i] in ("about", "keys"):
                        continue
                    page = self.pages.widget(i).widget()
                    need = max(need, page.layout().totalHeightForWidth(view.width()),
                               page.layout().totalMinimumSize().height())
                if need > view.height():
                    h = min(max_h, h + need - view.height())
            if (w, h) == (self.width(), self.height()):
                break
            dx, dy = (w - self.width()) // 2, (h - self.height()) // 2
            self.resize(w, h)
            self.move(max(avail.left(), self.x() - dx), max(avail.top(), self.y() - dy))    # stays centred

    def show_page(self, key: str, section: str = ""):
        """Show a page; with a section (a toolbar button's right-click), its page with that box
        scrolled into view, for when the screen is too small for the whole page."""
        if section in self._sections:
            key, box = self._sections[section]
        else:
            box = None
        if key in self._page_keys:
            self.nav.setCurrentRow(self._page_keys.index(key))
        if box is not None:
            scroll = self.pages.currentWidget()
            QApplication.sendPostedEvents(None, QEvent.LayoutRequest)
            scroll.verticalScrollBar().setValue(box.mapTo(scroll.widget(), box.rect().topLeft()).y() - 8)

    # -------------------------------------------------------------- toolbar
    def _build_toolbar_page(self, settings) -> list:
        """Which toolbar buttons are shown, and how the view buttons look. Every change shows in the
        window right away (and in the picture on top); OK keeps it, Cancel goes back."""
        self._tb_at_open = (tp.hidden(settings), tp.label_style(settings), tp.joined(settings))
        intro = QLabel(tr("Choose which buttons the toolbar shows. A hidden button keeps its key, and "
                          "everything stays in the ☰ menu. The order never changes."))
        intro.setObjectName("muted")
        intro.setWordWrap(True)
        self.toolbar_preview = QLabel()
        self.toolbar_preview.setObjectName("toolbarPreview")
        self.toolbar_preview.setFrameShape(QFrame.StyledPanel)
        self.toolbar_preview.setAlignment(Qt.AlignLeft | Qt.AlignVCenter)
        top = QWidget()
        tl = QVBoxLayout(top)
        tl.setContentsMargins(0, 0, 0, 0)
        tl.addWidget(intro)
        tl.addWidget(self.toolbar_preview)

        gb = QGroupBox(tr("Buttons, in toolbar order"))
        grid = QGridLayout(gb)
        names = {"menu": tr("Menu"), "home": tr("Home"), "open": tr("Open"), "slicer": tr("Open in slicer"),
                 "export": tr("Export STL"), "plate": tr("Plate"), "check": tr("Check"), "view": tr("View"),
                 "measure": tr("Measure"), "fit": tr("Fit"), "screenshot": tr("Screenshot"),
                 "theme": tr("Theme"), "settings": tr("Settings")}
        self.toolbar_checks: dict[str, QCheckBox] = {}
        hidden = self._tb_at_open[0]
        rows = (len(tp.BUTTONS) + 1) // 2
        for i, (kid, can_hide) in enumerate(tp.BUTTONS):
            if can_hide:
                cb = QCheckBox(names[kid])
                cb.setChecked(kid not in hidden)
                cb.toggled.connect(self._preview_toolbar)
                self.toolbar_checks[kid] = cb
            else:
                cb = QCheckBox(tr("{name} · always shown").format(name=names[kid]))
                cb.setChecked(True)
                cb.setEnabled(False)
            grid.addWidget(cb, i % rows, i // rows)

        gl = QGroupBox(tr("Look"))
        fl = QFormLayout(gl)
        self.toolbar_labels_combo = QComboBox()
        for text, key in ((tr("Icon, name and key"), "full"), (tr("Icon and name"), "name"),
                          (tr("Icon and key"), "key"), (tr("Icon only"), "icon")):
            self.toolbar_labels_combo.addItem(text, key)
        self.toolbar_labels_combo.setCurrentIndex(tp.LABEL_STYLES.index(self._tb_at_open[1]))
        self.toolbar_labels_combo.currentIndexChanged.connect(self._preview_toolbar)
        fl.addRow(tr("View buttons show:"), self.toolbar_labels_combo)
        self.toolbar_joined_cb = QCheckBox(tr("Join the view buttons into one group"))
        self.toolbar_joined_cb.setChecked(self._tb_at_open[2])
        self.toolbar_joined_cb.toggled.connect(self._preview_toolbar)
        fl.addRow(self.toolbar_joined_cb)
        reset = QPushButton(tr("Reset to defaults"))
        reset.clicked.connect(self._reset_toolbar)
        reset_row = QHBoxLayout()
        reset_row.addWidget(reset)
        reset_row.addStretch(1)
        fl.addRow(reset_row)
        QTimer.singleShot(0, self._draw_toolbar_preview)
        return [top, gb, gl]

    def _toolbar_choice(self) -> tuple[set, str, bool]:
        hide = {kid for kid, cb in self.toolbar_checks.items() if not cb.isChecked()}
        return hide, self.toolbar_labels_combo.currentData(), self.toolbar_joined_cb.isChecked()

    def _preview_toolbar(self, *_):
        """Show the choice in the window now (OK keeps it, Cancel goes back)."""
        parent = self.parent()
        if hasattr(parent, "apply_toolbar_layout"):
            parent.apply_toolbar_layout(*self._toolbar_choice())
        QTimer.singleShot(0, self._draw_toolbar_preview)

    def _draw_toolbar_preview(self):
        """A picture of the window's toolbar as it is now, as wide as the page allows."""
        bar = getattr(self.parent(), "toolbar", None)
        if bar is None:
            self.toolbar_preview.hide()
            return
        pm = bar.grab()
        gap = getattr(self.parent(), "toolbar_spacer", None)
        if gap is not None and gap.width() > 40:
            # The empty stretch in the middle left out (a short gap instead), so the buttons show
            # larger in the picture.
            g = gap.geometry()
            ratio = pm.devicePixelRatio()
            keep = 24
            left = pm.copy(0, 0, round(g.x() * ratio), pm.height())
            right = pm.copy(round((g.right() + 1) * ratio), 0, pm.width() - round((g.right() + 1) * ratio),
                            pm.height())
            joined = QPixmap(left.width() + round(keep * ratio) + right.width(), pm.height())
            joined.fill(Qt.transparent)
            p = QPainter(joined)
            p.drawPixmap(0, 0, left)
            p.drawPixmap(left.width(), 0, pm.copy(round(g.x() * ratio), 0, round(keep * ratio), pm.height()))
            p.drawPixmap(left.width() + round(keep * ratio), 0, right)
            p.end()
            joined.setDevicePixelRatio(ratio)
            pm = joined
        width = max(320, self.pages.width() - 40)
        if pm.deviceIndependentSize().width() > width:
            pm = pm.scaledToWidth(round(width * pm.devicePixelRatio()), Qt.SmoothTransformation)
        self.toolbar_preview.setPixmap(pm)

    def _reset_toolbar(self):
        """Every button shown, labels with name and key, not joined."""
        for cb in self.toolbar_checks.values():
            cb.blockSignals(True)
            cb.setChecked(True)
            cb.blockSignals(False)
        self.toolbar_labels_combo.blockSignals(True)
        self.toolbar_labels_combo.setCurrentIndex(0)
        self.toolbar_labels_combo.blockSignals(False)
        self.toolbar_joined_cb.blockSignals(True)
        self.toolbar_joined_cb.setChecked(False)
        self.toolbar_joined_cb.blockSignals(False)
        self._preview_toolbar()

    # -------------------------------------------------------------- updates
    def _build_updates(self) -> QGroupBox:
        g = QGroupBox()
        v = QVBoxLayout(g)
        self.upd_version = QLabel()
        v.addWidget(self.upd_version)
        self.upd_status = QLabel()
        self.upd_status.setObjectName("muted")
        self.upd_status.setWordWrap(True)
        v.addWidget(self.upd_status)
        row = QHBoxLayout()
        self.upd_install = QPushButton(update_ui.install_button_text())
        self.upd_install.setObjectName("primary")
        self.upd_install.clicked.connect(self._install_update)
        self.upd_notes = QPushButton(tr("What's new"))
        self.upd_notes.clicked.connect(lambda: self._available and update_ui.show_whats_new(self, self._available))
        self.upd_skip = QPushButton(tr("Skip this version"))
        self.upd_skip.clicked.connect(self._skip_update)
        self.upd_check = QPushButton(tr("Check for updates now"))
        self.upd_check.clicked.connect(self._check_now)
        for b in (self.upd_install, self.upd_notes, self.upd_skip, self.upd_check):
            row.addWidget(b)
        row.addStretch(1)
        v.addLayout(row)
        v.addSpacing(6)
        self.upd_auto = QCheckBox(tr("Check for updates automatically (once a day)"))
        self.upd_auto.setChecked(up.auto_check_enabled(self.settings))
        v.addWidget(self.upd_auto)
        note = QLabel(tr("Only asks GitHub for the newest version number. No personal data or files "
                         "are sent.") + f' <a href="{up.PRIVACY_URL}">' + tr("Read more") + "</a>")
        note.setObjectName("muted")
        note.setWordWrap(True)
        note.setOpenExternalLinks(True)
        v.addWidget(note)
        if up.install_kind() != "installer":
            how = QLabel(tr("This copy of PrintView3D is not the installed Windows version, so updates "
                            "open the download page."))
            how.setObjectName("muted")
            how.setWordWrap(True)
            v.addWidget(how)
        self._checker = update_ui.make_checker(self.settings, self)
        self._checker.finished.connect(self._check_done)
        return g

    def _refresh_updates(self, checking: bool = False):
        self._available = up.available(self.settings)
        rel = self._available
        last = float(self.settings.get("update_last_check") or 0)
        when = self._when(last) if last else tr("never")
        ok = float(self.settings.get("update_last_ok") or 0)
        if rel:
            self.upd_version.setText(f'<span style="color:{theme.UPDATE_DOT}">●</span>&nbsp; '
                                     + tr("<b>Version {new} is available</b> (you have {current})").format(
                                         new=rel.version, current=__version__))
        elif up.up_to_date(self.settings):
            self.upd_version.setText(f'<span style="color:{theme.UP_TO_DATE_DOT}">●</span>&nbsp; '
                                     + tr("You have version {version}").format(version=f"<b>{__version__}</b>"))
        else:
            self.upd_version.setText(tr("You have version {version}").format(version=f"<b>{__version__}</b>"))
        if checking:
            self.upd_status.setText(tr("Checking…"))
        elif rel:
            self.upd_status.setText(tr("Last checked: {when}").format(when=when))
        elif ok and ok >= last:
            self.upd_status.setText("✔ " + tr("You are up to date · last checked {when}").format(when=when))
        elif last:                          # the last check could not reach GitHub
            self.upd_status.setText(tr("Could not check for updates · last tried {when}").format(when=when))
        else:
            self.upd_status.setText(tr("Not checked yet."))
        for b in (self.upd_install, self.upd_notes, self.upd_skip):
            b.setVisible(bool(rel))
        self.upd_check.setEnabled(not checking)
        row = self._page_keys.index("updates") if "updates" in self._page_keys else -1
        if row >= 0:
            self.nav.item(row).setIcon(theme.nav_icon("updates", dot=bool(rel)))

    # ---------------------------------------------------------------- theme
    def _apply_theme_now(self, choice: str):
        """Switch every window (and the 3D view) to the theme, as the toolbar button does."""
        parent = self.parent()
        if hasattr(parent, "apply_theme"):
            parent.apply_theme(choice)
        else:
            theme.apply_theme(QApplication.instance(), choice)
        for row in range(self.nav.count()):                 # sidebar icons take the new text colour
            key = self.nav.item(row).data(Qt.UserRole)
            dot = key == "updates" and bool(getattr(self, "_available", None))
            self.nav.item(row).setIcon(theme.nav_icon(key, dot=dot))

    def _choose_theme(self, choice: str):
        """Show the theme now (OK keeps it, Cancel goes back)."""
        self._style, self._mode = theme.split_choice(choice)
        self.theme_cards[self._style].setChecked(True)
        self.mode_selector.set_value(self._mode)
        if choice != self._theme_choice:
            self._theme_choice = choice
            self._apply_theme_now(choice)
        self._draw_theme_cards()

    def _choose_style(self, style: str):
        """A style card was clicked."""
        self._choose_theme(theme.make_choice(style, self._mode))

    def _choose_mode(self, mode: str):
        """Light, Dark or System was clicked: the same style in that mode."""
        self._choose_theme(theme.make_choice(self._style, mode))

    def _draw_theme_cards(self):
        """Each card shows its style in the chosen mode (System: as the computer is set now)."""
        for style, card in self.theme_cards.items():
            name = theme.theme_for(style, self._mode)
            card.setIcon(QIcon(theme.theme_preview(name, 112, 70)))
            card.setToolTip(theme.display_name(name))
        for selector in (self.mode_selector, getattr(self, "backdrop_selector", None)):
            if selector is not None:
                selector.refresh_icons()                    # their symbols use the text colour

    # ---------------------------------------------------------------- units and grid spacing
    SPACINGS = {
        "mm": {"grid_labels_step": (5, 10, 20, 25, 50, 100), "grid_minor": (1, 2, 5, 10, 20, 50),
               "grid_major": (10, 20, 25, 50, 100, 200, 250)},
        "in": {"grid_labels_step": (0.25, 0.5, 1, 2, 5), "grid_minor": (0.1, 0.125, 0.25, 0.5, 1),
               "grid_major": (0.5, 1, 2, 5, 10)},
    }

    def _fill_spacing_combos(self):
        """The choices of the three spacing dropdowns, in the unit chosen above."""
        u = self._spacing_unit
        name = tr("in") if u == "in" else tr("mm")
        for key, combo in self._spacing_combos.items():
            combo.blockSignals(True)
            combo.clear()
            combo.addItem(tr("Automatic"), 0.0)
            for v in self.SPACINGS[u][key]:
                combo.addItem(tr("{d} {unit}").format(d=units.short(v), unit=name), float(v))
            at = combo.findData(float(self._spacing_choice[u][key]))
            combo.setCurrentIndex(max(0, at))
            combo.blockSignals(False)
        self._match_major_spacing()

    def _match_major_spacing(self):
        """Main grid lines fall on fine lines: only multiples of the fine spacing can be chosen
        (20 mm fine lines: 20, 100, 200 mm main lines, not 25 or 50). A main spacing that no
        longer fits goes back to Automatic."""
        from .scene import is_multiple
        minor = float(self.grid_minor_combo.currentData() or 0)
        combo = self.grid_major_combo
        model = combo.model()
        for i in range(1, combo.count()):
            ok = not minor or is_multiple(float(combo.itemData(i)), minor)
            model.item(i).setEnabled(ok)
        if not model.item(combo.currentIndex()).isEnabled():
            combo.setCurrentIndex(0)

    def _remember_spacing(self, key: str):
        self._spacing_choice[self._spacing_unit][key] = float(self._spacing_combos[key].currentData() or 0)

    def _nozzle_box_state(self):
        """Nozzle width in inches too: only a choice while lengths are in inches."""
        self.nozzle_in_cb.setEnabled(self.units_combo.currentData() == "in")

    def _units_changed(self):
        """Another unit chosen: the plate size and the spacings show in it at once."""
        self._spacing_unit = self.units_combo.currentData()
        for spin in (self.plate_w_spin, self.plate_d_spin):
            spin.set_unit(self._spacing_unit)
        self._fill_spacing_combos()
        self._even_combo_widths()

    def theme_choice(self) -> str:
        """The theme chosen on the Appearance page."""
        return self._theme_choice

    def _strength_row(self, form, label: str, value: int, on_change, tooltip: str,
                      lo: int = 0, hi: int = 100, left: str = "", right: str = "") -> QSlider:
        """A "label  Fainter ━━●━━ Stronger" row (or other end names); returns its slider."""
        row = QWidget()
        rl = QHBoxLayout(row)
        rl.setContentsMargins(0, 0, 0, 0)
        faint, strong = QLabel(left or tr("Fainter")), QLabel(right or tr("Stronger"))
        for lab in (faint, strong):
            lab.setObjectName("muted")
        slider = QSlider(Qt.Horizontal)
        slider.setLayoutDirection(Qt.LeftToRight)       # fainter on the left, also in Arabic
        slider.setRange(lo, hi)
        slider.setValue(value)
        slider.setToolTip(tooltip)
        slider.valueChanged.connect(on_change)
        rl.addWidget(faint)
        rl.addWidget(slider, 1)
        rl.addWidget(strong)
        # The end names of all these rows get the same width, so the sliders line up.
        ends = self.__dict__.setdefault("_slider_ends", [])
        ends.append((faint, strong))
        for i in (0, 1):
            width = max(pair[i].sizeHint().width() for pair in ends)
            for pair in ends:
                pair[i].setMinimumWidth(width)
        key = QLabel(label)
        key.setObjectName("formKey")
        form.addRow(key, row)
        return slider

    def _preview_ghost_strength(self, value: int):
        parent = self.parent()
        if hasattr(parent, "set_ghost_strength"):
            parent.set_ghost_strength(value)

    def _preview_line_width(self, value: int):
        parent = self.parent()
        if hasattr(parent, "set_measure_line_width"):
            parent.set_measure_line_width(value)

    def _preview_plane_strength(self, value: int):
        parent = self.parent()
        if hasattr(parent, "set_plane_strength"):
            parent.set_plane_strength(value)

    def reject(self):
        """Cancel, Esc or the window's cross: back to the theme and the strengths of the cut-away
        part and the cutting plane from when Settings opened."""
        if self._theme_choice != self._theme_at_open:
            self._choose_theme(self._theme_at_open)
        if self.ghost_slider.value() != self._ghost_at_open:
            self._preview_ghost_strength(self._ghost_at_open)
        if self.plane_slider.value() != self._plane_at_open:
            self._preview_plane_strength(self._plane_at_open)
        if self.line_slider.value() != self._line_at_open:
            self._preview_line_width(self._line_at_open)
        if self._toolbar_choice() != self._tb_at_open and hasattr(self.parent(), "apply_toolbar_layout"):
            self.parent().apply_toolbar_layout(*self._tb_at_open)
        super().reject()

    @staticmethod
    def _when(ts: float) -> str:
        """'today 14:02' or '14 Nov 2026, 14:02' in the user's language."""
        dt = QDateTime.fromSecsSinceEpoch(int(ts))
        loc = QLocale()
        hm = loc.toString(dt.time(), "HH:mm")
        if dt.date() == QDateTime.currentDateTime().date():
            return tr("today {time}").format(time=hm)
        return loc.toString(dt.date(), "d MMM yyyy") + ", " + hm

    def _check_now(self):
        self._refresh_updates(checking=True)
        self._checker.start()

    def _check_done(self, rel, err):
        self._refresh_updates()
        if err:
            self.upd_status.setText(tr("Could not check for updates: {error}").format(error=err))
        parent = self.parent()
        if hasattr(parent, "refresh_update_badge"):
            parent.refresh_update_badge()

    def _skip_update(self):
        if self._available:
            self.settings.set("update_skip", self._available.version)
        self._refresh_updates()
        parent = self.parent()
        if hasattr(parent, "refresh_update_badge"):
            parent.refresh_update_badge()

    def _install_update(self):
        if self._available:
            self._save_update_choice()
            update_ui.install(self, self._available)

    def _save_update_choice(self):
        self.settings.set("update_check", self.upd_auto.isChecked())

    # ---------------------------------------------------------------- about
    def _build_about(self, gpu_info) -> QGroupBox:
        g = QGroupBox()
        v = QVBoxLayout(g)
        v.addWidget(QLabel(f"<b>{APP_NAME} {__version__}</b>"))
        about = QLabel(tr("A lightweight viewer for STL, 3MF and G-code files, with one-click "
                          "hand-off to your slicer (Creality Print, OrcaSlicer, Bambu Studio, "
                          "PrusaSlicer, Cura and others).") + "<br><br>"
                       + tr("Open source under the MIT License.") + "<br>"
                       + f'<a href="{up.PROJECT_URL}">github.com/{up.REPO}</a>' + "<br><br>"
                       + tr("Like PrintView3D? {star} It helps other people find it.").format(
                           star=f'<a href="{up.PROJECT_URL}">{tr("Give it a star on GitHub.")}</a>'))
        about.setWordWrap(True)
        about.setOpenExternalLinks(True)
        v.addWidget(about)
        built = QLabel(tr("Built with Python, Qt (PySide6) and PyVista / VTK.") + "<br>"
                       + "<br>".join(f"{k}: {val}" for k, val in (gpu_info or {}).items()))
        built.setObjectName("muted")
        built.setWordWrap(True)
        v.addWidget(built)
        return g

    # ---------------------------------------------------- keyboard and mouse
    def _build_keys(self) -> QGroupBox:
        """Every key of the main window, each in a field that records a new one. A key the
        system uses (Windows, macOS, Linux) or that another row already has is not taken; the
        row says why. Saved with OK / Apply (keys.save); Reset to defaults puts all back."""
        g = QGroupBox(tr("Keyboard"))
        grid = QGridLayout(g)
        grid.setHorizontalSpacing(14)
        grid.setVerticalSpacing(4)
        grid.setColumnStretch(0, 1)
        hint = QLabel(tr("Click a field and press the new key. The clear button removes the key."))
        hint.setObjectName("muted")
        hint.setWordWrap(True)
        grid.addWidget(hint, 0, 0, 1, 2)
        names = keys.descriptions()
        self._key_values = keys.current(self.settings)
        self.key_edits: dict[str, QKeySequenceEdit] = {}
        self.key_notes: dict[str, QLabel] = {}
        row = 1
        for kid in keys.IDS:
            text = QLabel(names[kid])
            text.setWordWrap(True)
            text.setStyleSheet("font-weight: 400;")     # not the box title's bold
            grid.addWidget(text, row, 0)
            edit = QKeySequenceEdit(QKeySequence(self._key_values[kid]))
            edit.setMaximumSequenceLength(1)            # one key (with Ctrl, Shift, Alt), no sequences
            edit.setClearButtonEnabled(True)
            edit.setFixedWidth(150)
            edit.setToolTip(tr("Default: {key}").format(key=keys.native(keys.DEFAULT[kid])))
            edit.keySequenceChanged.connect(lambda _seq, k=kid: self._key_edited(k))
            grid.addWidget(edit, row, 1)
            note = QLabel()
            note.setObjectName("keyProblem")
            note.setWordWrap(True)
            note.hide()
            grid.addWidget(note, row + 1, 0, 1, 2)
            self.key_edits[kid] = edit
            self.key_notes[kid] = note
            row += 2
        self.keys_reset_btn = QPushButton(tr("Reset to defaults"))
        self.keys_reset_btn.setToolTip(tr("Puts every key back to the one PrintView3D comes with."))
        self.keys_reset_btn.clicked.connect(self._reset_keys)
        bottom = QHBoxLayout()
        bottom.addStretch(1)
        bottom.addWidget(self.keys_reset_btn)
        grid.addLayout(bottom, row, 0, 1, 2)
        return g

    def _key_edited(self, kid: str):
        """A key was recorded: take it, or say why not and keep the one before."""
        edit = self.key_edits[kid]
        seq = keys.normalize(edit.keySequence().toString(QKeySequence.PortableText))
        why = keys.problem(seq)
        if not why and seq:
            other = next((k for k, v in self._key_values.items() if k != kid and v == seq), None)
            if other:
                why = tr("{key} is already used for: {what}").format(
                    key=keys.native(seq), what=keys.descriptions()[other])
        note = self.key_notes[kid]
        if why:
            note.setText(why)
            note.setStyleSheet("color: %s;" % ("#ff5c5c" if theme.is_dark() else "#e02424"))
            note.show()
            edit.blockSignals(True)
            edit.setKeySequence(QKeySequence(self._key_values[kid]))
            edit.blockSignals(False)
            return
        note.hide()
        self._key_values[kid] = seq

    def _reset_keys(self):
        self._key_values = dict(keys.DEFAULT)
        for kid, edit in self.key_edits.items():
            edit.blockSignals(True)
            edit.setKeySequence(QKeySequence(keys.DEFAULT[kid]))
            edit.blockSignals(False)
            self.key_notes[kid].hide()

    def _build_mouse(self) -> QGroupBox:
        """The mouse controls of the 3D view. They are fixed: the list only shows them."""
        g = QGroupBox(tr("Mouse"))
        grid = QGridLayout(g)
        grid.setHorizontalSpacing(14)
        grid.setVerticalSpacing(6)
        grid.setColumnStretch(1, 1)
        note = QLabel(tr("The mouse controls are fixed."))
        note.setObjectName("muted")
        grid.addWidget(note, 0, 0, 1, 2)
        for row, (buttons, action) in enumerate(mouse_rows(), start=1):
            caps = QWidget()
            h = QHBoxLayout(caps)
            h.setContentsMargins(0, 0, 0, 0)
            h.setSpacing(4)
            for i, k in enumerate(buttons):
                if i:
                    sep = QLabel("/")
                    sep.setObjectName("muted")
                    h.addWidget(sep)
                cap = QLabel(i18n.ltr(k))
                cap.setObjectName("keyCap")
                h.addWidget(cap)
            h.addStretch(1)
            grid.addWidget(caps, row, 0)
            text = QLabel(action)
            text.setWordWrap(True)
            text.setStyleSheet("font-weight: 400;")
            grid.addWidget(text, row, 1)
        return g

    # ---------------------------------------------------------------- slicer
    def _store_slicer_fields(self):
        """Remember what was typed for the slicer that is currently selected."""
        sid, txt = self._current_id, self.slicer_edit.text().strip()
        if sid == sl.CUSTOM:
            self._custom = {"name": self.custom_name.text().strip(), "path": txt}
        elif txt and txt != self._installed.get(sid, ""):
            self._paths[sid] = txt                       # manual choice
        else:
            self._paths.pop(sid, None)                   # auto-detected

    def _load_slicer_fields(self):
        sid = self._current_id
        is_custom = sid == sl.CUSTOM
        self.custom_name.setVisible(is_custom)
        self.custom_name_label.setVisible(is_custom)
        self.detect_btn.setEnabled(not is_custom)
        self.slicer_edit.blockSignals(True)
        if is_custom:
            self.slicer_edit.setText(self._custom.get("path", ""))
            self.slicer_edit.setPlaceholderText(tr("Path to the slicer program"))
        else:
            self.slicer_edit.setText(self._paths.get(sid) or self._installed.get(sid, ""))
            self.slicer_edit.setPlaceholderText(tr("Not found automatically — use Browse… to select it"))
        self.slicer_edit.blockSignals(False)
        self._update_slicer_status()

    def _slicer_changed(self, _index):
        self._store_slicer_fields()
        self._current_id = self.slicer_combo.currentData()
        self._load_slicer_fields()

    def _display_name(self, sid: str) -> str:
        if sid == sl.CUSTOM:
            return self.custom_name.text().strip() or tr("custom slicer")
        return sl.slicer_name(sid)

    def _browse(self):
        start = (os.path.dirname(self.slicer_edit.text()) or os.environ.get("ProgramFiles", "")
                 or os.path.expanduser("~"))
        path, _ = QFileDialog.getOpenFileName(
            self, tr("Locate {slicer}").format(slicer=self._display_name(self._current_id)),
            start, sl.program_file_filter())
        if path:
            self.slicer_edit.setText(os.path.normpath(path))

    def _browse_screenshots(self):
        start = self.shot_edit.text().strip() or default_screenshot_folder()
        folder = QFileDialog.getExistingDirectory(self, tr("Folder for screenshots"), start)
        if folder:
            self.shot_edit.setText(os.path.normpath(folder))

    def _browse_freecad(self):
        start = (os.path.dirname(self.freecad_edit.text()) or os.environ.get("ProgramFiles", "")
                 or os.path.expanduser("~"))
        path, _ = QFileDialog.getOpenFileName(self, tr("Locate FreeCAD"), start, sl.program_file_filter())
        if path:
            self.freecad_edit.setText(os.path.normpath(path))

    def _update_freecad_status(self, *_):
        found = fc.find_freecad(self.freecad_edit.text().strip())
        if found:
            self.freecad_status.setText("✔ " + tr("FreeCAD found: {where}").format(where=found.where))
        else:
            self.freecad_status.setText(tr("FreeCAD was not found. Install it from freecad.org "
                                           "(free), or choose its program file with Browse."))

    def _detect(self):
        sid = self._current_id
        found = sl.find_slicer(sid, "")
        if found:
            self._installed[sid] = found
            self.slicer_edit.setText(found)
        else:
            QMessageBox.information(
                self, tr("Not found"),
                tr("{slicer} could not be found automatically.").format(slicer=self._display_name(sid))
                + "\n" + tr("Use Browse… to select its program file."))

    def _update_slicer_status(self):
        txt = self.slicer_edit.text().strip()
        if not txt:
            self.slicer_status.setText(tr("No program selected."))
        elif not sl.is_slicer_program(txt):
            self.slicer_status.setText("✖ " + tr("This file does not exist"))
        elif self._current_id != sl.CUSTOM and txt == self._installed.get(self._current_id):
            self.slicer_status.setText("✔ " + tr("Detected automatically"))
        else:
            self.slicer_status.setText("✔ " + tr("Found"))

    # --------------------------------------------------------- associations
    def _update_assoc_status(self):
        supported = file_assoc.is_supported()
        self.reg_btn.setEnabled(supported)
        self.unreg_btn.setEnabled(supported and file_assoc.is_registered())
        if not supported:
            for lab in self.assoc_labels.values():
                lab.setText(tr("Not available"))
            self.assoc_note.setText(tr("File associations are available on Windows and Linux."))
            return
        for ext, st in file_assoc.status().items():
            self.assoc_labels[ext].setText(assoc_status(st))
        notes = []
        if not file_assoc.is_frozen():
            notes.append(tr("You are running from source: registration will point to this Python "
                            "installation. For everyday use, register from the built PrintView3D program."))
        else:
            reg_cmd = file_assoc.registered_command()
            if reg_cmd and file_assoc.this_program().lower() not in reg_cmd.lower():
                notes.append(tr("The registration points to a different copy of PrintView3D. "
                                "Click Register again to point it to this one."))
        self.assoc_note.setText("\n".join(notes))

    def _register(self):
        if file_assoc.needs_confirmation():
            QMessageBox.information(
                self, tr("Almost done"),
                tr("PrintView3D will be added to \"Open with\".") + "\n\n"
                + tr("Windows Settings opens next. Set PrintView3D as the default for "
                     ".stl, .3mf and .gcode there (click each file type and choose PrintView3D)."))
        try:
            file_assoc.make_default()
        except OSError as e:
            QMessageBox.warning(self, tr("Registration failed"), str(e))
            return
        self._update_assoc_status()
        if not file_assoc.needs_confirmation():
            QMessageBox.information(
                self, tr("Done"),
                tr("PrintView3D is now in your applications menu and opens .stl, .3mf and .gcode "
                   "files when you double-click them."))

    def _unregister(self):
        if QMessageBox.question(self, tr("Remove registration"),
                                tr("Remove PrintView3D from \"Open with\" and default apps?")) != QMessageBox.Yes:
            return
        file_assoc.unregister()
        self._update_assoc_status()

    # ------------------------------------------------------------------ save
    def _save(self, close: bool = True):
        """OK (close=True) or Apply (close=False): store everything. After Apply, Cancel keeps
        what was applied: it only takes back changes made since."""
        self._store_slicer_fields()
        sid = self._current_id
        if sid == sl.CUSTOM and not sl.is_slicer_program(self._custom.get("path", "")):
            QMessageBox.warning(self, tr("Custom slicer"), tr("Select the program file of your slicer first."))
            return
        self.settings.set("slicer_id", sid)
        self.settings.set("slicer_paths", self._paths)
        self.settings.set("custom_slicer", self._custom)
        self.settings.set("freecad_path", self.freecad_edit.text().strip())
        self.settings.set("cad_ask", self.cad_ask_cb.isChecked())
        self.settings.set("show_travel", self.travel_cb.isChecked())
        self.settings.set("show_bed", self.bed_cb.isChecked())
        self.settings.set("show_plate_axes", self.plate_axes_cb.isChecked())
        self.settings.set("show_grid_labels", self.grid_labels_cb.isChecked())
        for u, choice in self._spacing_choice.items():
            for key, value in choice.items():
                self.settings.set(key + ("_in" if u == "in" else ""), value)
        self.settings.set("units", self.units_combo.currentData())
        self.settings.set("nozzle_in_inches", self.nozzle_in_cb.isChecked())
        self.settings.set("cut_planes_whole", self.cut_planes_cb.isChecked())
        self.settings.set("clip_handles", self.clip_handles_cb.isChecked())
        keys.save(self.settings, self._key_values)
        self.settings.set("check_keep_colors", self.check_colors_cb.isChecked())
        self.settings.set("recent_preview", self.recent_preview_cb.isChecked())
        self.settings.set("plate_mode", self.plate_combo.currentData())
        self.settings.set("plate_size", [round(self.plate_w_spin.mm(), 3), round(self.plate_d_spin.mm(), 3)])
        self.settings.set("show_view_cube", self.cube_cb.isChecked())
        tp.save(self.settings, *self._toolbar_choice())
        self.settings.set("ghost_strength", self.ghost_slider.value())
        self.settings.set("plane_strength", self.plane_slider.value())
        self.settings.set("measure_line_width", self.line_slider.value())
        if sys.platform != "darwin":        # not on the Mac's Files page (its box is never shown)
            self.settings.set("new_window", self.new_window_cb.isChecked())
        self.settings.set("export_mode", self.export_combo.currentData())
        self.settings.set("screenshot_auto", self.shot_auto_cb.isChecked())
        self.settings.set("screenshot_folder", self.shot_edit.text().strip())
        self._save_update_choice()
        parent = self.parent()
        restart_for = []                    # settings changed now that only apply after a restart
        if gpu.is_supported() and self.gpu_cb.isChecked() != gpu.high_performance_enabled():
            try:
                gpu.set_high_performance(self.gpu_cb.isChecked())
                if self.gpu_cb.isChecked() != getattr(parent, "gpu_at_start", not self.gpu_cb.isChecked()):
                    restart_for.append("gpu")
            except OSError as e:
                QMessageBox.warning(self, tr("Could not change graphics setting"), str(e))
        lang = self.lang_combo.currentData()
        if lang != self.settings.get("language", "en"):
            self.settings.set("language", lang)
            # Takes effect immediately: every window re-sets its texts.
            i18n.apply_language(QApplication.instance(), lang)
        if self.backdrop_selector.isEnabled():
            from .. import win_mica
            backdrop = self.backdrop_selector.value()
            before = win_mica.choice(self.settings)
            self.settings.set("backdrop", backdrop)
            if backdrop != before and backdrop != getattr(parent, "backdrop_at_start", before):
                restart_for.append("backdrop")
        choice = self._theme_choice
        if choice != self.settings.get("theme", "auto"):
            self.settings.set("theme", choice)      # already shown live (see _preview_theme)
        if restart_for and not self._restart_asked:
            self._restart_asked = not close
            self.restart_now = self._ask_restart(restart_for)
        if close or self.restart_now:
            self.accept()
            return
        # Apply: what is applied now is what Cancel goes back to.
        self._theme_at_open = self._theme_choice
        self._ghost_at_open = self.ghost_slider.value()
        self._plane_at_open = self.plane_slider.value()
        self._line_at_open = self.line_slider.value()
        self._tb_at_open = self._toolbar_choice()
        self.applied.emit()

    def _ask_restart(self, what: list[str]) -> bool:
        """Restart now / Later. True for Restart now."""
        if what == ["backdrop"]:
            text = tr("The new window transparency is used after PrintView3D restarts.")
        elif what == ["gpu"]:
            text = tr("The new graphics card setting is used after PrintView3D restarts.")
        else:
            text = tr("The new window transparency and graphics card setting are used after "
                      "PrintView3D restarts.")
        box = QMessageBox(self)
        box.setIcon(QMessageBox.Question)
        box.setWindowTitle(tr("Restart needed"))
        box.setText(text)
        if getattr(self.parent(), "current_path", None):
            box.setInformativeText(tr("The open file opens again after the restart."))
        now = box.addButton(tr("Restart now"), QMessageBox.AcceptRole)
        later = box.addButton(tr("Later"), QMessageBox.RejectRole)
        box.setDefaultButton(now)
        box.setEscapeButton(later)
        box.exec()
        return box.clickedButton() is now


def default_screenshot_folder() -> str:
    """Where screenshots go when no folder was chosen: the user's Pictures folder."""
    from PySide6.QtCore import QStandardPaths
    return os.path.normpath(QStandardPaths.writableLocation(QStandardPaths.PicturesLocation)
                            or os.path.expanduser("~"))


def mouse_rows() -> list[tuple[list[str], str]]:
    return [
        ([tr("Left-drag")], tr("Rotate (around the point you press on the model)")),
        ([tr("Right-drag"), tr("Middle-drag")], tr("Move (pan)")),
        ([tr("Shift + left-drag")], tr("Move (pan)")),
        ([tr("Mouse wheel")], tr("Zoom towards the mouse pointer")),
        ([tr("Click the view cube")], tr("Jump to the view of that face")),
        ([tr("Drag the view cube")], tr("Rotate (its ring: turn without tilting)")),
    ]


class _TwoColumns(QWidget):
    """Two groups of settings side by side while the page is wide enough for both, otherwise one
    under the other, so nothing is ever cut off at the window's edge. on_change(stacked) is told
    which of the two it is.

    It places the two itself and tells the page how tall it is at a given width (heightForWidth),
    so Settings can open tall enough for the arrangement it will really have: on a screen too
    narrow for two columns that is the taller one."""

    def __init__(self, left: QWidget, right: QWidget, gap: int = 24, on_change=None, parent=None):
        super().__init__(parent)
        self._left, self._right, self._gap, self._on_change = left, right, gap, on_change
        left.setParent(self)
        right.setParent(self)
        self._stacked = None
        policy = QSizePolicy(QSizePolicy.Preferred, QSizePolicy.Minimum)
        policy.setHeightForWidth(True)
        self.setSizePolicy(policy)
        self._set_stacked(False)

    @property
    def stacked(self) -> bool:
        return bool(self._stacked)

    def needed_width(self) -> int:
        """The width both columns need side by side."""
        return self._left.sizeHint().width() + self._gap + self._right.sizeHint().width()

    def _row_gap(self) -> int:
        lay = self._left.layout()
        gap = lay.verticalSpacing() if lay is not None else -1
        return gap if gap >= 0 else 6

    def _set_stacked(self, stacked: bool):
        if stacked == self._stacked:
            return
        self._stacked = stacked
        if self._on_change is not None:
            self._on_change(stacked)
        self._align_rows()
        self.updateGeometry()

    def _align_rows(self):
        """Side by side, row n of the left column is as tall as row n of the right one, so the rows
        line up across the box. Without it a short row on one side (a tick box) beside a taller one
        (a dropdown) moved every row under it up by the difference: 3 px here, 4 px on Windows with
        its own fonts, which was visible and failed the test there. Under each other: own heights."""
        ll, lr = self._left.layout(), self._right.layout()
        if not isinstance(ll, QGridLayout) or not isinstance(lr, QGridLayout):
            return

        def row_height(lay, row: int) -> int:
            h = 0
            for col in range(lay.columnCount()):
                item = lay.itemAtPosition(row, col)
                if item is not None and not item.isEmpty():
                    h = max(h, item.sizeHint().height())
            return h

        rows = min(ll.rowCount(), lr.rowCount())
        for row in range(rows):
            h = 0 if self._stacked else max(row_height(ll, row), row_height(lr, row))
            ll.setRowMinimumHeight(row, h)
            lr.setRowMinimumHeight(row, h)

    def hasHeightForWidth(self) -> bool:
        return True

    def heightForWidth(self, width: int) -> int:
        hl, hr = self._left.sizeHint().height(), self._right.sizeHint().height()
        return hl + self._row_gap() + hr if width < self.needed_width() else max(hl, hr)

    def sizeHint(self):
        return QSize(self.needed_width(), max(self._left.sizeHint().height(), self._right.sizeHint().height()))

    def minimumSizeHint(self):
        # as narrow as the wider of the two: then they are one under the other
        width = max(self._left.minimumSizeHint().width(), self._right.minimumSizeHint().width())
        return QSize(width, self.heightForWidth(max(width, self.width())))

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self._place()

    def _place(self):
        w, h = self.width(), self.height()
        self._set_stacked(w < self.needed_width())
        self._align_rows()                  # again: fonts and paddings may have changed since
        hl, hr = self._left.sizeHint().height(), self._right.sizeHint().height()
        if self._stacked:
            self._left.setGeometry(0, 0, w, hl)
            self._right.setGeometry(0, hl + self._row_gap(), w, hr)
            return
        wl = self._left.sizeHint().width()
        wr = max(0, w - wl - self._gap)
        if self.layoutDirection() == Qt.RightToLeft:      # mirrored: the first column on the right
            self._left.setGeometry(w - wl, 0, wl, h)
            self._right.setGeometry(0, 0, wr, h)
        else:
            self._left.setGeometry(0, 0, wl, h)
            self._right.setGeometry(wl + self._gap, 0, wr, h)


class Segmented(QFrame):
    """A row of choices where exactly one is chosen (Light | Dark | System), each with a small
    symbol. Looks like one control; the chosen part is filled (see theme: QFrame#segmented)."""

    changed = Signal(str)

    def __init__(self, options: list[tuple[str, str, str]], parent=None):
        super().__init__(parent)
        self.setObjectName("segmented")
        self.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Fixed)
        row = QHBoxLayout(self)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(0)
        self._group = QButtonGroup(self)
        self._group.setExclusive(True)
        self.buttons: dict[str, QToolButton] = {}
        self._kinds: dict[str, str] = {}
        for key, text, kind in options:
            b = QToolButton()
            b.setObjectName("segment")
            b.setCheckable(True)
            b.setCursor(Qt.PointingHandCursor)
            b.setToolButtonStyle(Qt.ToolButtonTextBesideIcon)
            b.setIconSize(QSize(16, 16))
            b.setText(text)
            b.clicked.connect(lambda _=False, k=key: self.changed.emit(k))
            self._group.addButton(b)
            row.addWidget(b)
            self.buttons[key] = b
            self._kinds[key] = kind
        self.refresh_icons()

    def value(self) -> str:
        for key, b in self.buttons.items():
            if b.isChecked():
                return key
        return next(iter(self.buttons))

    def set_value(self, key: str):
        if key in self.buttons:
            self.buttons[key].setChecked(True)

    def refresh_icons(self):
        for key, b in self.buttons.items():
            b.setIcon(theme.segment_icon(self._kinds[key]))
