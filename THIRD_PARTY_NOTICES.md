# Third-party software in PrintView3D

PrintView3D itself is [MIT licensed](LICENSE). The downloads also contain the software below, each
under its own licence. The full licence texts are in the folder `licenses` inside every download
(Windows: `_internal\licenses`; macOS: inside the app, in `Contents/Resources/licenses`; Linux:
`usr/lib/printview3d/_internal/licenses` inside the AppImage, which `--appimage-extract` unpacks).
They are collected while the program is built, so they always match what is in it.

## Qt and Qt for Python (LGPL)

PrintView3D uses **Qt 6**, **PySide6** and **Shiboken6**, copyright The Qt Company Ltd. and other
contributors, under the [GNU Lesser General Public License version 3](licenses/LGPL-3.0.txt), which
builds on the [GNU General Public License version 3](licenses/GPL-3.0.txt). They are not changed.

- **Source code:** [Qt](https://download.qt.io/official_releases/qt/) and
  [Qt for Python](https://download.qt.io/official_releases/QtForPython/pyside6/). The exact version
  used is in [`requirements-build-lock.txt`](requirements-build-lock.txt) of each release.
- **Using your own version:** Qt is included as separate library files, which you may replace with a
  compatible version. You can also build PrintView3D with another version: see
  [Build it yourself](README.md#build-it-yourself). You may change PrintView3D for your own use and
  take it apart to find mistakes in such changes.

## Main parts

| Software | Used for | Licence |
|---|---|---|
| [Python](https://www.python.org) | runs the program | PSF License |
| [VTK](https://vtk.org) | 3D drawing | BSD 3-Clause |
| [PyVista](https://pyvista.org), [pyvista-validation](https://pypi.org/project/pyvista-validation/), [pyvistaqt](https://qtdocs.pyvista.org) | 3D drawing | MIT |
| [NumPy](https://numpy.org) (with OpenBLAS and the GCC runtime libraries) | calculations | BSD 3-Clause; its parts: see its licence file |
| [Matplotlib](https://matplotlib.org), with ContourPy, cycler, fontTools, Kiwi and pyparsing | needed by PyVista | Matplotlib License, BSD, MIT |
| [Pillow](https://python-pillow.org) | pictures | MIT-CMU |
| [certifi](https://github.com/certifi/python-certifi) | certificates for the update check | MPL 2.0 |
| [QtPy](https://github.com/spyder-ide/qtpy), Pooch, scooby, platformdirs, packaging, Requests, urllib3, idna, charset-normalizer, python-dateutil, six, typing_extensions, PyYAML, setuptools | needed by the libraries above | MIT, BSD, Apache 2.0, PSF |
| [PyInstaller](https://pyinstaller.org) start program | starts the packaged program | GPL 2.0 or later, with an exception that allows this use |
| [tinf](https://github.com/jibsen/tinf) | thumbnails on Windows and macOS | [zlib License](packaging/windows/thumbnails/tinf/LICENSE) |
| DejaVu, STIX and Computer Modern fonts | come with Matplotlib | their own licences, in `licenses/matplotlib` |

## Linux: system libraries

The AppImage also contains libraries of Ubuntu 22.04, such as GTK, GLib, Pango, Cairo and the X11
libraries, many of them under the LGPL. The licence of each is in `licenses/system`; Ubuntu publishes
their source code on [packages.ubuntu.com](https://packages.ubuntu.com). They are not changed, and as
separate files they can be replaced too.

## Not included

FreeCAD and the slicers are not part of PrintView3D. It only starts the copies you installed yourself.
