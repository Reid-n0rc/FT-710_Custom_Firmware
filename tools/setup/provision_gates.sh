#!/usr/bin/env bash
# provision_gates.sh - set up the FT-710 custom-firmware "gates" environment.
#
# Builds, on any Linux x86_64 host, the environment the compile + emulation
# verification gates need:
#   * a clean clone of the upstream FT-710_Firmware repo (the analysis tools),
#   * a Python venv with the offline emulators' dependencies,
#   * the exact pinned bare-metal toolchain the upstream verdicts are tied to.
#
# It installs NOTHING system-wide: everything lands under $GATES_DIR, and the
# whole environment is removed by deleting that directory. It is idempotent -
# re-running skips work already done.
#
# This script never talks to a radio and never needs one. The stock firmware
# images are NOT downloaded (they are Yaesu's, not in any repo): point
# FT710_BUILD at a directory that already holds them, e.g.
#   export FT710_BUILD=/path/to/FT-710_Firmware/build
#
# Usage:
#   tools/setup/provision_gates.sh [GATES_DIR] [UPSTREAM_REF]
# Defaults:
#   GATES_DIR    = ./ft710-gates
#   UPSTREAM_REF = main
#
# After it finishes it prints the XPACK path and how to activate the venv.
set -euo pipefail

GATES_DIR="${1:-$PWD/ft710-gates}"
UPSTREAM_REF="${2:-main}"
UPSTREAM_URL="https://github.com/Reid-n0rc/FT-710_Firmware.git"

# Pinned toolchain: xPack GNU Arm Embedded GCC. Upstream's build system hard-
# requires exactly this version, because the per-function equivalence verdicts
# are tied to the code this compiler emits. Do not float it.
TC_VER="10.2.1-1.1"
TC_ASSET="xpack-arm-none-eabi-gcc-${TC_VER}-linux-x64.tar.gz"
TC_URL="https://github.com/xpack-dev-tools/arm-none-eabi-gcc-xpack/releases/download/v${TC_VER}/${TC_ASSET}"
TC_SHA256="840e90b527d30143b8d8e5eb894218858ed14226bdc8664686f0848592b6e474"

say() { printf '\n== %s\n' "$*"; }

command -v git    >/dev/null || { echo "git not found"    >&2; exit 1; }
command -v python3>/dev/null || { echo "python3 not found">&2; exit 1; }
command -v curl   >/dev/null || { echo "curl not found"   >&2; exit 1; }
command -v tar    >/dev/null || { echo "tar not found"    >&2; exit 1; }
if [ "$(uname -m)" != "x86_64" ]; then
  echo "WARNING: this host is $(uname -m); the pinned toolchain tarball is linux-x64." >&2
  echo "         Run the gates on an x86_64 host (or x86_64 emulation) for matching verdicts." >&2
fi

mkdir -p "$GATES_DIR"
GATES_DIR="$(cd "$GATES_DIR" && pwd)"
REPO="$GATES_DIR/FT-710_Firmware"

say "upstream clone -> $REPO (@ $UPSTREAM_REF)"
if [ -d "$REPO/.git" ]; then
  git -C "$REPO" fetch -q origin
else
  git clone -q "$UPSTREAM_URL" "$REPO"
fi
git -C "$REPO" checkout -q "$UPSTREAM_REF"
git -C "$REPO" pull -q --ff-only origin "$UPSTREAM_REF" 2>/dev/null || true
echo "upstream HEAD: $(git -C "$REPO" rev-parse --short HEAD)"

say "python venv + emulation deps"
VENV="$REPO/.venv"
[ -d "$VENV" ] || python3 -m venv "$VENV"
# shellcheck disable=SC1091
. "$VENV/bin/activate"
python3 -m pip -q install --upgrade pip >/dev/null
python3 -m pip -q install unicorn capstone pyelftools
python3 -c 'import unicorn,capstone,elftools;print("deps OK: unicorn",unicorn.__version__,"capstone",capstone.__version__)'

say "pinned toolchain ($TC_VER)"
TCDIR="$GATES_DIR/toolchain"
XPACK="$TCDIR/xpack-arm-none-eabi-gcc-${TC_VER}"
if [ ! -x "$XPACK/bin/arm-none-eabi-gcc" ]; then
  mkdir -p "$TCDIR/dl"
  DL="$TCDIR/dl/$TC_ASSET"
  [ -f "$DL" ] || { echo "downloading $TC_ASSET ..."; curl -fsSL -o "$DL" "$TC_URL"; }
  echo "${TC_SHA256}  ${DL}" | sha256sum -c - || { echo "toolchain checksum MISMATCH - refusing" >&2; exit 1; }
  rm -rf "$XPACK"
  tar -xzf "$DL" -C "$TCDIR"
fi
"$XPACK/bin/arm-none-eabi-gcc" --version | head -1

cat <<EOF

== gates environment ready
  repo   : $REPO
  venv   : source "$VENV/bin/activate"
  XPACK  : $XPACK
  stock  : set FT710_BUILD to a dir holding FT-710_*_V####.bin (not provided here)

Smoke test (emulation tier, needs FT710_BUILD):
  source "$VENV/bin/activate"
  FT710_BUILD=/path/to/build python3 "$REPO/tools/display_boot_emu.py" --insns 30000000
EOF
