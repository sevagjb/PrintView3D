"""What the releases are built with is fixed (M6 of SECURITY_HARDENING.md), and install_linux.sh only
installs what it should (L4)."""

import hashlib
import os
import re
import shutil
import subprocess
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _read(name):
    with open(os.path.join(ROOT, name), encoding="utf-8") as f:
        return f.read()


def _pins():
    """name -> (version, number of hashes) in requirements-build-lock.txt"""
    text = "\n".join(line for line in _read("requirements-build-lock.txt").splitlines() if not line.startswith("#"))
    pins = {}
    for entry in re.split(r"\n(?=\S)", text.strip()):
        name, version = re.match(r"([a-z0-9-]+)==([^\s;]+)", entry).groups()
        pins[name] = (version, len(re.findall(r"--hash=sha256:[0-9a-f]{64}\b", entry)))
    return pins


def test_every_library_has_a_version_and_its_hashes():
    pins = _pins()
    assert len(pins) > 40 and all(n > 0 for _, n in pins.values())


def test_every_library_we_ask_for_is_in_the_list():
    pins = _pins()
    for file in ("requirements.txt", "requirements-build.txt"):
        for line in _read(file).splitlines():
            m = re.match(r"[A-Za-z0-9-]+", line)
            assert not m or m.group().lower() in pins, line


@pytest.mark.parametrize("name", ["build_linux.sh", "build_windows.bat", ".github/workflows/build.yml"])
def test_builds_install_only_what_is_in_the_list(name):
    installs = [line for line in _read(name).splitlines() if re.search(r"\bpip(\.exe)? install\b", line)]
    assert installs
    for line in installs:
        assert "--require-hashes --only-binary :all: -r requirements-build-lock.txt" in line, line


def test_no_download_of_whatever_is_newest():
    for name in ("build_linux.sh", ".github/workflows/build.yml"):
        assert not re.search(r"releases/(download/continuous|latest)", _read(name)), name


def test_the_cache_is_for_the_versions_in_the_build_script():
    sh, yml = _read("build_linux.sh"), _read(".github/workflows/build.yml")
    tool, runtime = (re.search(rf"^{n}_VERSION=(\S+)$", sh, re.M).group(1) for n in ("APPIMAGETOOL", "RUNTIME"))
    assert f"key: appimagetool-{tool}-runtime-{runtime}-x86_64" in yml
    inno = re.search(r'INNO: "([\d.]+)"', yml).group(1)
    assert f"path: innosetup-{inno}.exe" in yml and f"key: innosetup-{inno}\n" in yml


# ---------------------------------------------------------------- install_linux.sh
linux = pytest.mark.skipif(not sys.platform.startswith("linux"), reason="for Linux")


@pytest.fixture
def install(tmp_path):
    """Runs a copy of the script in an own folder and home, with a curl that answers from a file."""
    here, home, bin_ = tmp_path / "here", tmp_path / "home", tmp_path / "bin"
    for d in (here / "dist", home, bin_):
        d.mkdir(parents=True)
    shutil.copy(os.path.join(ROOT, "install_linux.sh"), here)
    (bin_ / "curl").write_text(f'#!/bin/sh\ncat "{tmp_path}/releases" 2>/dev/null\n')
    (bin_ / "curl").chmod(0o755)

    def run(*args):
        env = dict(os.environ, HOME=str(home), PATH=f"{bin_}:{os.environ['PATH']}")
        r = subprocess.run(["bash", str(here / "install_linux.sh"), *args], env=env, capture_output=True, text=True, timeout=30)
        dest = home / "Applications" / "PrintView3D.AppImage"
        assert not (home / "Applications" / "PrintView3D.AppImage.new").exists()
        return r.returncode, r.stdout, dest.read_bytes() if dest.exists() else None
    run.here, run.releases = here, tmp_path / "releases"
    return run


def _appimage(path, text, age=0):
    """The start of a real AppImage. (It can't run, so the last step, --register, fails.)"""
    data = b"\x7fELF\x02\x01\x01\x00AI\x02" + text
    path.write_bytes(data)
    os.utime(path, (1_700_000_000 - age, 1_700_000_000 - age))
    return data


@linux
def test_the_newest_complete_appimage_is_installed(install):
    _appimage(install.here / "dist" / "PrintView3D-a.AppImage", b"old", age=100)
    new = _appimage(install.here / "dist" / "PrintView3D-b.AppImage", b"new", age=50)
    (install.here / "dist" / "PrintView3D-c.AppImage").write_bytes(b"<html>not found")
    _, out, installed = install()
    assert installed == new and "Skipped" in out and hashlib.sha256(new).hexdigest() in out


@linux
def test_a_download_must_be_a_release(install):
    data = _appimage(install.here / "PrintView3D-x86_64.AppImage", b"download")
    install.releases.write_text('[{"assets": [{"digest": "sha256:' + "0" * 64 + '"}]}]')
    code, out, installed = install()
    assert code == 1 and installed is None and "not one of the PrintView3D releases" in out
    assert install("--no-check")[2] == data


@linux
def test_a_release_is_recognised(install):
    data = _appimage(install.here / "PrintView3D-x86_64.AppImage", b"download")
    install.releases.write_text('[{"assets": [{"digest": "sha256:' + hashlib.sha256(data).hexdigest() + '"}]}]')
    _, out, installed = install("PrintView3D-x86_64.AppImage")
    assert installed == data and "Checked: this file was released" in out


@linux
def test_without_internet_it_says_so(install):
    data = _appimage(install.here / "PrintView3D-x86_64.AppImage", b"download")
    _, out, installed = install()
    assert installed == data and "Not checked" in out


@linux
@pytest.mark.parametrize("args", [(), ("missing.AppImage",), ("install_linux.sh",)])
def test_nothing_to_install(install, args):
    code, out, installed = install(*args)
    assert code == 1 and "[ERROR]" in out and installed is None
