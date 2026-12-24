#!/usr/bin/env bash
# ============================================================
#  PrintView3D - install for the current user (no root needed)
#  Copies the AppImage to ~/Applications and adds PrintView3D to the
#  applications menu and to "Open With" for .stl / .3mf / .gcode.
#  Usage: ./install_linux.sh [--no-check] [path/to/PrintView3D-x86_64.AppImage]
#  Without a path it takes the newest AppImage beside this script or in dist/.
#  An AppImage that was not built here must be one that was released on GitHub:
#  its SHA-256 is looked up there. --no-check skips that.
# ============================================================
set -euo pipefail
cd "$(dirname "$(readlink -f "$0")")"

RELEASES="https://api.github.com/repos/sevagjb/PrintView3D/releases?per_page=100"

CHECK=1
if [[ "${1:-}" == "--no-check" ]]; then CHECK=0; shift; fi
SRC="${1:-}"

is_appimage() {     # a Linux program with the AppImage mark ("AI", type 2) in its first bytes
    [[ -f "$1" && "$(head -c 11 -- "$1" | od -An -tx1 | tr -d ' \n')" == 7f454c46????????414902 ]]
}

if [[ -n "$SRC" ]]; then
    if [[ ! -f "$SRC" ]]; then
        echo "[ERROR] There is no file $SRC"
        exit 1
    fi
    if ! is_appimage "$SRC"; then
        echo "[ERROR] This is not an AppImage, or its download was not complete: $SRC"
        exit 1
    fi
else
    for f in dist/PrintView3D-*.AppImage PrintView3D-*.AppImage; do
        [[ -e "$f" ]] || continue
        if ! is_appimage "$f"; then
            echo "Skipped, not a complete AppImage: $f"
        elif [[ -z "$SRC" || "$f" -nt "$SRC" ]]; then
            SRC="$f"
        fi
    done
    if [[ -z "$SRC" ]]; then
        echo "[ERROR] PrintView3D AppImage not found."
        echo "        Download it from the releases page, or run ./build_linux.sh first."
        exit 1
    fi
fi
SHA="$(sha256sum -- "$SRC" | cut -d' ' -f1)"
echo "Installing $SRC"
echo "  SHA-256: $SHA"

if [[ "$CHECK" == 1 && "$(dirname "$(readlink -f -- "$SRC")")" != "$PWD/dist" ]]; then
    if ! known="$(curl -fsSL --proto '=https' --max-time 30 "$RELEASES" 2>/dev/null)"; then
        echo "  Not checked: the list of releases on GitHub could not be read."
    elif grep -q "sha256:$SHA" <<<"$known"; then
        echo "  Checked: this file was released on GitHub."
    else
        echo "[ERROR] This file is not one of the PrintView3D releases on GitHub, so it was not installed."
        echo "        Download it again from https://github.com/sevagjb/PrintView3D/releases"
        echo "        Did you build it yourself? Then use: ./install_linux.sh --no-check \"$SRC\""
        exit 1
    fi
fi

DEST="$HOME/Applications/PrintView3D.AppImage"
mkdir -p "$HOME/Applications"
# First beside it, then in its place: a copy that stops halfway leaves the installed one as it was.
cp -f -- "$SRC" "$DEST.new"
if [[ "$(sha256sum -- "$DEST.new" | cut -d' ' -f1)" != "$SHA" ]]; then
    rm -f "$DEST.new"
    echo "[ERROR] The file changed while it was copied. Nothing was installed."
    exit 1
fi
chmod 755 "$DEST.new"
mv -f "$DEST.new" "$DEST"
echo "Installed to $DEST"

# Adds the menu entry and "Open With" (the AppImage knows its own path).
"$DEST" --register || APPIMAGE_EXTRACT_AND_RUN=1 "$DEST" --register
echo
echo "PrintView3D is now in your applications menu."
echo "To open .stl / .3mf / .gcode files with it by double-click, use"
echo "Settings -> Register & make default inside PrintView3D."
