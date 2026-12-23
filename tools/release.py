"""What to release, from the version number and CHANGELOG.md. Used by .github/workflows/build.yml.

    python tools/release.py version         the version to release; nothing while the newest
                                            entry in CHANGELOG.md is marked "(unreleased)"
    python tools/release.py notes 0.32.0    the text of that release (Markdown)

A new version is released by itself after a merge into main. To collect changes first, put
"## 0.33.0 (unreleased)" on top of CHANGELOG.md; taking "(unreleased)" away releases it.
"""

from __future__ import annotations

import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
REPO_URL = "https://github.com/sevagjb/PrintView3D"
HEADING = re.compile(r"^## +(.+?)[ \t]*$", re.M)

DOWNLOADS = f"""## Download

| System | File | How to install |
|---|---|---|
| **Windows 10/11** | `PrintView3D-Setup.exe` | Double-click and follow the steps (no admin rights needed) |
| Windows, portable | `PrintView3D-windows.zip` | Extract and run `PrintView3D.exe`, nothing is installed |
| **Linux** (x86-64) | `PrintView3D-x86_64.AppImage` | Make it executable and run it ([details]({REPO_URL}#linux)) |
| **macOS 14.4+ (Apple silicon: M1 and newer), beta** | `PrintView3D-macOS-AppleSilicon.dmg` | Open, drag to Applications, first start: System Settings → Privacy & Security → **Open Anyway** ([details]({REPO_URL}#macos)) |
| **macOS 14.4+ (Intel), beta** | `PrintView3D-macOS-Intel.dmg` | The same as for Apple silicon ([details]({REPO_URL}#macos)) |

No Python needed. See the [README]({REPO_URL}#install) for details.

## What's new

"""


class ReleaseError(ValueError):
    pass


def to_release(changelog: str, version: str) -> str:
    """`version` (the program's own) if it is ready, "" while the newest entry is "(unreleased)"."""
    first = HEADING.search(changelog)
    name = first.group(1) if first else "no heading"
    m = re.fullmatch(r"(\d+\.\d+\.\d+)( \(unreleased\))?", name)
    if not m:
        raise ReleaseError('The first heading of CHANGELOG.md must be "## 1.2.3" or '
                           f'"## 1.2.3 (unreleased)", not: {name}')
    if m.group(2):
        return ""
    if m.group(1) != version:
        raise ReleaseError(f"CHANGELOG.md starts with {m.group(1)}, but the program is version {version} "
                           "(src/printview3d/__init__.py). Make them the same, or mark the entry (unreleased).")
    return version


def notes(changelog: str, version: str) -> str:
    """The release text: the download table and that version's changelog entry."""
    headings = list(HEADING.finditer(changelog))
    for i, h in enumerate(headings):
        if h.group(1) == version:
            end = headings[i + 1].start() if i + 1 < len(headings) else len(changelog)
            text = changelog[h.end():end].strip()
            if text:
                return DOWNLOADS + text + "\n"
    raise ReleaseError(f'CHANGELOG.md has no text under "## {version}"')


def _read(*path: str) -> str:
    with open(os.path.join(ROOT, *path), encoding="utf-8") as f:
        return f.read()


def main(argv: list[str]) -> int:
    changelog = _read("CHANGELOG.md")
    try:
        if argv == ["version"]:
            own = re.search(r'__version__ = "(.+?)"', _read("src", "printview3d", "__init__.py")).group(1)
            print(to_release(changelog, own))
        elif len(argv) == 2 and argv[0] == "notes":
            sys.stdout.reconfigure(encoding="utf-8")
            print(notes(changelog, argv[1]), end="")
        else:
            print(__doc__, file=sys.stderr)
            return 2
    except ReleaseError as e:
        print(e, file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
