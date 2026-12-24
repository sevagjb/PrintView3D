# Security hardening checklist

Hardening steps from a read-only static review of v0.32.0 (commit `ee0ae0a`), each with the release
that fixed it.

**Status (0.34.0): everything is fixed except M5, signing the app.**

Tick a box when a change is merged and add the release it shipped in. See [SECURITY.md](SECURITY.md) for how to report a problem
and what the program already does to protect you.

Scope of the review: the Python application, the Windows/macOS thumbnail helpers, release
workflows, installers, dependency locks and tests. It was a static review plus a test run and
small in-memory checks, not a penetration test, a fuzzing run or a native sanitizer run.
Overall result: no standalone remote code execution, credential leak, telemetry or native
memory-corruption path was found in PrintView3D's own code.

Severity means practical impact after considering what an attacker needs first.

## How to use this file

1. Work top to bottom. Items are ordered by value for effort, not by ID.
2. One pull request per item (or per small group), with a test where the "Done when" line says so.
3. Tick the box, add the release number, and mention the fix in `CHANGELOG.md`.
4. New findings: add a row here, or report privately as described in `SECURITY.md`.

## Priority 1: do first

- [x] **H2: OBJ `mtllib` can point outside the model folder** (High)
  - Where: `src/printview3d/loaders/formats.py` (OBJ material loading).
  - Steps: reuse the glTF external-resource check (reject absolute, drive, UNC and parent
    segments, resolve symlinks); accept only one relative path inside the model folder; cap the
    number of bytes read from the `.mtl`.
  - Done when: tests cover absolute, `..`, UNC, drive-letter and symlink `mtllib` values.
  - Fixed in 0.32.1: `file_in_folder()` for both formats, and a size limit. Tests: `tests/test_trust.py`.
- [x] **H1: FreeCAD conversion runs without a safety gate** (High, depends on installed FreeCAD)
  - Where: `src/printview3d/freecad.py`, `src/printview3d/resources/freecad_export.py`.
  - Steps: check the advisories for the minimum safe FreeCAD version and refuse older builds for
    automatic conversion; ask for confirmation before converting a CAD file from an untrusted
    location; run the conversion child with a minimal environment and no extra privileges.
  - Done when: an old FreeCAD shows a clear message instead of converting, and the confirmation
    can be turned off in Settings for files the user trusts.
  - Note: verify the CVE numbers and the minimum version against FreeCAD's own advisories before
    hard-coding anything.
  - Fixed in 0.32.1: FreeCAD documents need FreeCAD 1.1.2 (CVE-2026-34789, CVE-2026-73234,
    CVE-2026-73235, all fixed there). STEP files don't use that code, so older versions may still
    convert them. Files from the internet wait for **Show in 3D**, and FreeCAD gets only the
    environment variables it needs. It still runs with the user's own rights, not in a sandbox.
- [x] **M8: slicer and FreeCAD auto-detection searches risky places** (Medium)
  - Where: `src/printview3d/slicer.py`, `src/printview3d/freecad.py`.
  - Steps: never search the current working directory; leave Downloads and Desktop out of the
    implicit candidates; prefer registry and vendor install locations; confirm before launching
    an executable from a user-writable folder.
  - Fixed in 0.32.1: programs in Downloads, on the Desktop or in the current folder are never picked
    automatically; choosing one in Settings is the confirmation. Other per-user folders, such as
    `~/Applications` and `%LOCALAPPDATA%\Programs`, are normal install places and still searched.

## Priority 2: cheap hardening

- [x] **M7: predictable `.part` files follow symlinks** (Medium)
  - Where: `loaders/mesh.py`, `ui/main_window.py`, `archive.py`, `settings.py`, `updates.py`.
  - Steps: create temporary files exclusively in the target folder (`tempfile.mkstemp` or
    `O_EXCL`, no symlink following), then replace the destination; keep caches in private folders.
  - Fixed in 0.32.2: `safefile.py` makes a new file with a random name and never follows a
    link; the cache and update folders are private to the user. Tests: `tests/test_limits.py`.
- [x] **M1: ZIP size and ratio limits have gaps** (Medium)
  - Where: `loaders/zipsafe.py`, `archive.py`, `loaders/mesh.py`, `loaders/freecad.py`.
  - Steps: make the ratio check apply at the boundary and to small members; lower the per-entry
    and total uncompressed budgets; enforce one budget across a whole open.
  - Done when: tests cover a member exactly at each limit.
  - Fixed in 0.32.2: 1 GB per part, 2 GB per open file, 4 GB per ZIP package, and the growth
    check starts at 1 MB. Also found and fixed: the declared size of a part can be a lie, and
    Python's `zipfile` then unpacked all of it (600 MB from a ZIP of 566 bytes). Parts are now
    unpacked in small steps. Tests: `tests/test_limits.py`.
- [x] **M2: small files can cause large work in the parsers** (Medium)
  - Where: `loaders/formats.py` (glTF), `loaders/mesh.py` (3MF), `loaders/gcode.py`.
  - Steps: check glTF accessors against real buffer bytes; cap total instances, vertices,
    triangles and arc segments; check file size before reading it all into memory.
  - Fixed in 0.32.2: limits on file size, placed objects, vertices, triangles and lines for
    arcs (`loaders/limits.py`). Also found and fixed: a PLY header could keep the program busy for
    ever. Tests: `tests/test_limits.py`.
- [x] **M3: Explorer and Quick Look thumbnail helpers can be tied up** (Medium)
  - Where: `packaging/windows/thumbnails/thumbcore.cpp`, `packaging/macos/quicklook/Shared/`.
  - Steps: add a total-work budget and a candidate-count cap; reject duplicate entries that share
    the same data; cache failed part lookups; cap retained vertices and components.
  - Fixed in 0.32.2: limits on the pictures tried, on everything unpacked together, on picture
    size (64 megapixels), and on the points, triangles and objects kept. Model files that can't be
    read are remembered. Tests: `tests/test_thumbcore.py`, and files made to harm
    (`tests/harmful_previews.py`) in the Windows and macOS builds. From L2: the lookup table is made
    once and picture sizes in G-code are read safely.

## Priority 3: trust and release integrity

- [ ] **M5: update trust has no independent publisher anchor** (Medium)
  - Where: `src/printview3d/updates.py`, `.github/workflows/build.yml`, `README.md`.
  - Steps: sign the Windows files, sign and notarise the macOS app, verify the signer right
    before launching an update, publish immutable releases.
  - Route: free signing for open-source projects by the SignPath Foundation, for the Windows files.
    A new application is planned for January 2027. Signing for macOS costs money every year and is not
    planned. Until then, updates are checked by the SHA-256 that GitHub publishes.
- [x] **M6: the release build is not fully reproducible** (Medium)
  - Where: `build_linux.sh`, `.github/workflows/build.yml`, `requirements-build-lock.txt`.
  - Steps: pin AppImage tooling by SHA-256 with no "latest" fallback; verify cached copies; use
    complete per-platform hash locks with `--require-hashes`.
  - Fixed in 0.34.0: `requirements-build-lock.txt` has the SHA-256 of every library for all
    systems, and the builds install nothing else (it also turned out to miss two libraries for the
    Mac). appimagetool, the AppImage runtime and Inno Setup are fixed versions, checked by SHA-256
    also when they come from the cache. The newest FreeCAD, only needed for a test, is installed
    after the release files are uploaded. Still from the system as it is that day: GitHub's build
    machines, their compilers, and Ubuntu's own packages. Tests: `tests/test_build_files.py`.
- [x] **M4: the single-instance endpoint is predictable** (Medium, multi-user machines only)
  - Where: `src/printview3d/single_instance.py`, `src/printview3d/app.py`.
  - Steps: use a private per-user runtime folder plus a secret or verified peer; cap message and
    path sizes; fail closed when the peer is not verified.
  - Fixed in 0.34.0: the socket and a secret key are in a folder that only the user can open. Both
    sides prove that they know the key before a file name is sent or accepted. If that fails, the
    file opens in a window of its own. Tests: `tests/test_single_instance.py`.

## Priority 4: small items

- [x] **L1: settings are untyped and some cleanup is too broad** (`settings.py`, `updates.py`,
  `ui/update_ui.py`, `assoc_windows.py`, `assoc_linux.py`, `packaging/windows/PrintView3D.iss`).
  Validate types and ranges; only open this project's HTTPS release URLs; only remove file
  associations that still belong to PrintView3D.
  - Fixed in 0.33.0: `checked()` in `settings.py`; `trusted_page()` and `trusted_download()` in
    `updates.py`; uninstalling leaves another copy's file types and other programs' lines alone.
    Tests: `tests/test_settings_checks.py`.
- [x] **L2: native and geometry correctness** (`thumbcore.cpp`, `loaders/formats.py`, `archive.py`,
  `loaders/mesh.py`). Reject non-finite geometry; use checked integer parsing; make the lazy
  lookup table thread-safe; cover more reserved Windows file names; consider sanitizer and fuzz
  jobs for the native code.
  - Fixed in 0.34.0: every loader refuses points that are not a number, infinite or absurdly far,
    and vertex numbers that can't be right; the previews leave such triangles out. One list of
    reserved Windows names for all file names. The preview code is tried with 10,000 damaged files
    and the compiler's memory checks on. Tests: `tests/test_geometry.py`, `tests/test_thumbcore.py`.
- [x] **L3: winget workflow puts an input into a shell step** (`.github/workflows/winget.yml`,
  `build.yml`). Validate the version string, pass values through `env`, limit the token's scope,
  pass only the one named secret.
  - Fixed in 0.33.0, also with tests in `tests/test_settings_checks.py`.
- [x] **L4: installer and history checks** (`install_linux.sh`). Pick the newest verified
  AppImage instead of the first match; consider requiring signed commits.
  - Fixed in 0.34.0: the newest complete AppImage is taken, and a downloaded one must be a file
    that was released on GitHub (looked up by SHA-256). Signed commits are not required: that is a
    setting of the repository. Tests: `tests/test_build_files.py`.

## Already in good shape (keep and keep testing)

- ZIP extraction stays inside the cache folder and never uses `extractall`.
- glTF external resources are confined to the model folder.
- File names, metadata and errors are shown as plain text or escaped.
- Slicer, FreeCAD and updater launches use argument lists, never a shell.
- Update downloads use fixed HTTPS endpoints and a required SHA-256.
- CI actions are pinned to commit SHAs and the default token is read-only.
- The Windows installer is per-user and does not overwrite the user's own file-type choices.

## Not covered by the review

- Live penetration testing, fuzzing, native sanitizer runs. (Since 0.34.0 the tests do try the preview
  code with 10,000 damaged files and the compiler's memory checks on.)
- FreeCAD itself (it was not installed for the test run).
- Repository rules and release-environment approvals that are not publicly visible.
