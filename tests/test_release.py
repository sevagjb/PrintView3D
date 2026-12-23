"""The automatic release: when a version is ready, and the text it gets (tools/release.py)."""

import os
import sys

import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "tools"))

import release  # noqa: E402

from printview3d import __version__  # noqa: E402

LOG = "# Changelog\n\n## 0.33.0\n- New.\n\n## 0.32.0\n- Old.\n"


def test_new_version_is_released():
    assert release.to_release(LOG, "0.33.0") == "0.33.0"


@pytest.mark.parametrize("version", ["0.32.0", "0.33.0"])
def test_unreleased_entry_waits(version):
    assert release.to_release(LOG.replace("0.33.0", "0.33.0 (unreleased)"), version) == ""


def test_changelog_and_program_must_agree():
    with pytest.raises(release.ReleaseError, match="0.33.0.*0.32.0"):
        release.to_release(LOG, "0.32.0")


@pytest.mark.parametrize("text", ["# Changelog\n", "## 0.33.0 (unreleasd)\n- New.\n", "## Next\n- New.\n"])
def test_unclear_heading_stops(text):
    with pytest.raises(release.ReleaseError):
        release.to_release(text, "0.33.0")


def test_notes_have_the_downloads_and_only_that_version():
    text = release.notes(LOG, "0.33.0")
    assert "`PrintView3D-Setup.exe`" in text and text.endswith("## What's new\n\n- New.\n")


@pytest.mark.parametrize("version", ["0.31.0", "0.3"])
def test_no_entry_means_no_release(version):
    with pytest.raises(release.ReleaseError):
        release.notes(LOG, version)


def test_this_version_is_ready_or_waiting():
    log = release._read("CHANGELOG.md")
    assert release.to_release(log, __version__) in ("", __version__)
