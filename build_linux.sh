#!/usr/bin/env bash
# ============================================================
#  PrintView3D - build the Linux program (AppImage)
#  Requires Python 3.12-3.14 (3.12 recommended) with the venv module.
#  Result: dist/PrintView3D-x86_64.AppImage
#  Options: --no-appimage   only build the folder dist/PrintView3D/
# ============================================================
set -euo pipefail
cd "$(dirname "$(readlink -f "$0")")"

MAKE_APPIMAGE=1
[[ "${1:-}" == "--no-appimage" ]] && MAKE_APPIMAGE=0

# Pick a supported Python explicitly instead of whatever "python3" happens to be.
# 3.12 is the oldest: the exact library versions the releases are built with
# (requirements-build-lock.txt, e.g. NumPy 2.5) need it. 3.14 is the newest:
# the 3D engine (VTK) has no version for 3.15 yet.
SUPPORTED='import sys; sys.exit(0 if (3,12) <= sys.version_info[:2] <= (3,14) else 1)'
PY=""
for v in 3.12 3.13 3.14; do
    if command -v "python$v" >/dev/null 2>&1; then PY="python$v"; break; fi
done
if [[ -z "$PY" ]] && command -v python3 >/dev/null 2>&1; then
    if python3 -c "$SUPPORTED"; then
        PY=python3
    fi
fi
if [[ -z "$PY" ]]; then
    echo "[ERROR] No supported Python version was found."
    echo "        Building PrintView3D needs Python 3.12 to 3.14 (3.12 recommended)."
    echo "        Older versions such as 3.11 are too old for the libraries it is built with,"
    echo "        newer versions such as 3.15 are not supported yet by the VTK 3D engine."
    echo "        Ubuntu/Debian: sudo apt install python3.12 python3.12-venv"
    echo "        Fedora:        sudo dnf install python3.12"
    echo "        Arch:          use pyenv or the python312 AUR package"
    exit 1
fi
echo "Using Python: $PY ($($PY --version))"

echo "[1/5] Creating virtual environment (.venv) ..."
# A .venv made earlier by an unsupported Python (or one that was removed since)
# would make step 2 fail, so make a new one.
if [[ -e .venv ]] && ! .venv/bin/python -c "$SUPPORTED" >/dev/null 2>&1; then
    echo "      The existing .venv uses an unsupported Python - making a new one."
    rm -rf .venv
fi
if [[ ! -x .venv/bin/python ]]; then
    "$PY" -m venv .venv || {
        echo "[ERROR] Could not create a virtual environment."
        echo "        Ubuntu/Debian: sudo apt install ${PY}-venv"
        exit 1
    }
fi

echo "[2/5] Installing dependencies (first time takes a few minutes) ..."
# Only the files whose SHA-256 is in the list.
.venv/bin/python -m pip install --require-hashes --only-binary :all: -r requirements-build-lock.txt

echo "[3/5] Building translations and running tests ..."
.venv/bin/python tools/i18n.py compile
.venv/bin/python tests/make_samples.py >/dev/null
QT_QPA_PLATFORM=offscreen .venv/bin/python -m pytest -q tests

echo "[4/5] Building the program ..."
.venv/bin/pyinstaller --noconfirm --clean printview3d.spec

if [[ "$MAKE_APPIMAGE" == 0 ]]; then
    echo "Done: dist/PrintView3D/PrintView3D"
    exit 0
fi

echo "[5/5] Packing the AppImage ..."
ARCH="$(uname -m)"
TOOL="build/appimagetool-$ARCH.AppImage"
# appimagetool (packs the AppImage) and the AppImage runtime (the small program at the start of every
# AppImage) come from GitHub's release downloads, which sometimes answer "504 Gateway Timeout" for
# a long time (November 2026: the 0.30.0 release). So they are tried for a few minutes; the runtime is
# fetched here too (appimagetool would fetch it itself, with no retries), and if GitHub can't deliver
# it, the runtime inside appimagetool (itself an AppImage) is used. In CI both are kept in GitHub's
# cache (build.yml), so most builds download neither.
# Both are fixed versions, and must be exactly the files with these SHA-256 numbers, also when they
# come from the cache: they end up in the program that everybody downloads. To use newer ones, change
# the version and both numbers here, and the key of the cache in build.yml.
APPIMAGETOOL_VERSION=1.9.0
RUNTIME_VERSION=20251108
case "$ARCH" in
    x86_64)
        TOOL_SHA256=46fdd785094c7f6e545b61afcfb0f3d98d8eab243f644b4b17698c01d06083d1
        RUNTIME_SHA256=2fca8b443c92510f1483a883f60061ad09b46b978b2631c807cd873a47ec260d ;;
    aarch64)
        TOOL_SHA256=04f45ea45b5aa07bb2b071aed9dbf7a5185d3953b11b47358c1311f11ea94a96
        RUNTIME_SHA256=00cbdfcf917cc6c0ff6d3347d59e0ca1f7f45a6df1a428a0d6d8a78664d87444 ;;
    *)
        echo "[ERROR] No AppImage can be made on this kind of processor ($ARCH)." >&2
        echo "        The program itself is ready in dist/PrintView3D/." >&2
        exit 1 ;;
esac
RUNTIME="build/runtime-$ARCH"
BASE="https://github.com/AppImage"
mkdir -p build

is_file() { [[ -f "$1" ]] && echo "$2  $1" | sha256sum --check --status; }   # is_file FILE SHA256

fetch() {   # fetch FILE SHA256 ROUNDS URL : exactly this file, or nothing
    local out="$1" sha="$2" rounds="$3" url="$4" round
    is_file "$out" "$sha" && return 0
    rm -f "$out"
    for ((round = 1; round <= rounds; round++)); do
        if curl -fsSL --retry 2 --retry-delay 10 --retry-all-errors -o "$out.part" "$url"; then
            if ! is_file "$out.part" "$sha"; then
                echo "[ERROR] ${url##*/download/} is not the file it should be:" >&2
                echo "        its SHA-256 is $(sha256sum "$out.part" | cut -d' ' -f1), not $sha" >&2
                rm -f "$out.part"
                exit 1
            fi
            mv "$out.part" "$out"
            echo "  downloaded ${url##*/download/}"
            return 0
        fi
        echo "  not available right now: ${url##*/download/} (round $round of $rounds)"
        ((round < rounds)) && sleep 20
    done
    rm -f "$out.part"
    return 1
}

fetch "$TOOL" "$TOOL_SHA256" 4 "$BASE/appimagetool/releases/download/$APPIMAGETOOL_VERSION/appimagetool-$ARCH.AppImage" || {
    echo "Could not download appimagetool from GitHub. Try again later." >&2
    exit 1
}
chmod +x "$TOOL"
if ! fetch "$RUNTIME" "$RUNTIME_SHA256" 2 "$BASE/type2-runtime/releases/download/$RUNTIME_VERSION/runtime-$ARCH"; then
    echo "  using the runtime inside appimagetool instead"
    RUNTIME="build/runtime-in-appimagetool-$ARCH"
    head -c "$("$TOOL" --appimage-offset)" "$TOOL" > "$RUNTIME"
fi

APPDIR=build/AppDir
rm -rf "$APPDIR"
mkdir -p "$APPDIR/usr/lib"
cp -a dist/PrintView3D "$APPDIR/usr/lib/printview3d"
cp packaging/linux/AppRun "$APPDIR/AppRun"
cp packaging/linux/printview3d.desktop "$APPDIR/printview3d.desktop"
cp src/printview3d/resources/icon.png "$APPDIR/printview3d.png"
cp src/printview3d/resources/icon.png "$APPDIR/.DirIcon"
OUT="dist/PrintView3D-$ARCH.AppImage"
# Update information, so AppImageUpdate and similar tools can update the AppImage from the newest
# GitHub release. appimagetool also writes PrintView3D-$ARCH.AppImage.zsync (into the current
# folder); it is published next to the AppImage. A fork can point it elsewhere:
# UPDATE_INFO="gh-releases-zsync|user|repo|latest|PrintView3D-*$ARCH.AppImage.zsync" ./build_linux.sh
UPDATE_INFO="${UPDATE_INFO:-gh-releases-zsync|sevagjb|PrintView3D|latest|PrintView3D-$ARCH.AppImage.zsync}"
ZSYNC="PrintView3D-$ARCH.AppImage.zsync"
rm -f "$ZSYNC" "dist/$ZSYNC"
# APPIMAGE_EXTRACT_AND_RUN: works on machines without FUSE (containers, CI)
APPIMAGE_EXTRACT_AND_RUN=1 ARCH="$ARCH" "$TOOL" --no-appstream --runtime-file "$RUNTIME" \
    -u "$UPDATE_INFO" "$APPDIR" "$OUT"
chmod +x "$OUT"
if [[ -f "$ZSYNC" ]]; then
    mv "$ZSYNC" "dist/$ZSYNC"
else
    echo "[WARNING] No $ZSYNC was made; the AppImage still works, but cannot update itself."
fi

echo
echo "============================================================"
echo " Done!  $OUT"
echo " Run ./install_linux.sh to add it to your applications menu."
echo "============================================================"
