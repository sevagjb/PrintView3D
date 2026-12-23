"""The licences of the libraries in the program are found while it is being built."""

import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "tools"))

import third_party  # noqa: E402


def test_licences_of_bundled_packages_are_collected():
    import certifi
    import numpy
    entries = third_party.license_entries([certifi.__file__, numpy.__file__, None])
    names = [name.replace(os.sep, "/") for name, _path, _kind in entries]
    assert all(os.path.isfile(path) and kind == "DATA" for _name, path, kind in entries)
    for start in ("licenses/certifi/", "licenses/numpy/", "licenses/LGPL-3.0.txt", "licenses/GPL-3.0.txt",
                  "licenses/PrintView3D.txt", "licenses/THIRD_PARTY_NOTICES.md", "licenses/tinf.txt"):
        assert any(n.startswith(start) for n in names), start
    assert not any(n.startswith("licenses/pytest/") for n in names)      # installed, but not in the program
    assert len(set(names)) == len(names)


def test_notices_name_every_library_the_program_needs():
    with open(os.path.join(HERE, "..", "THIRD_PARTY_NOTICES.md"), encoding="utf-8") as f:
        text = f.read().lower()
    for name in ("pyside6", "shiboken6", "vtk", "pyvista", "pyvistaqt", "numpy", "matplotlib", "pillow", "certifi",
                 "python", "tinf"):
        assert name in text, name
