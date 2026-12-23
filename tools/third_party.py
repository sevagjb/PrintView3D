"""Collects the licence texts of everything that goes into the program, while it is being built.

printview3d.spec calls license_entries() with the files PyInstaller picked, so the folder "licenses"
in every download always matches what is really inside it. What each part is and where its source
code is: THIRD_PARTY_NOTICES.md.
"""

from __future__ import annotations

import glob
import importlib.metadata
import os
import re
import shutil
import subprocess
import sys
import sysconfig

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_NAME = re.compile(r"(licen[cs]e|copying|notice)", re.I)


def _key(path: str) -> str:
    return os.path.normcase(os.path.realpath(path))


def _python_packages(sources: set[str]) -> dict[str, str]:
    """{name in the licenses folder: file} for the Python packages these files come from."""
    out = {}
    for dist in importlib.metadata.distributions():
        files = [(f, _key(str(dist.locate_file(f)))) for f in dist.files or []]
        if not any(path in sources for _, path in files):
            continue
        for f, path in files:
            if _NAME.search(f.name) and not f.name.endswith((".py", ".pyc")) and os.path.isfile(path):
                inner = "/".join(p for p in f.parts if p != ".." and not p.endswith(".dist-info"))
                out[f"{dist.name}/{inner}"] = path
    return out


def _debian_packages(sources: set[str]) -> dict[str, str]:
    """The same for system libraries in the AppImage, which is built on Ubuntu."""
    if not shutil.which("dpkg-query"):
        return {}
    names = set()
    for s in sources:
        # dpkg knows a library as /lib/... or /usr/lib/..., depending on the package.
        for path in {s, s.removeprefix("/usr"), "/usr" + s} if s.startswith(("/usr/lib/", "/lib/")) else ():
            r = subprocess.run(["dpkg-query", "-S", path], capture_output=True, text=True)
            names.update(line.split(":", 1)[0] for line in r.stdout.splitlines())
    return {f"system/{n}.txt": p for n in names if os.path.isfile(p := f"/usr/share/doc/{n}/copyright")}


def _python_itself() -> dict[str, str]:
    places = [sysconfig.get_path("stdlib"), sys.base_prefix, os.path.join(sys.base_prefix, "Resources")]
    for p in places:
        for name in ("LICENSE.txt", "LICENSE"):
            if os.path.isfile(f := os.path.join(p, name)):
                return {"Python/LICENSE.txt": f}
    return {}


def license_entries(sources) -> list[tuple[str, str, str]]:
    """PyInstaller data entries (name in the program, file, "DATA") for the files it bundles."""
    src = {_key(s) for s in sources if s}
    found = {**_python_packages(src), **_debian_packages(src), **_python_itself()}
    found["PrintView3D.txt"] = os.path.join(ROOT, "LICENSE")
    found["THIRD_PARTY_NOTICES.md"] = os.path.join(ROOT, "THIRD_PARTY_NOTICES.md")
    found["tinf.txt"] = os.path.join(ROOT, "packaging", "windows", "thumbnails", "tinf", "LICENSE")
    for f in glob.glob(os.path.join(ROOT, "licenses", "*.txt")):
        found[os.path.basename(f)] = f
    return [(os.path.join("licenses", *name.split("/")), path, "DATA") for name, path in sorted(found.items())]
