#!/bin/sh
set -eu
cd "$(dirname "$0")/../../.."
O=experiments/panorama/optics
T=build/panorama/optics
P="${PYTHON:-$HOME/Library/Application Support/modretro-chromatic/toolchain/.local/pyboy-venv/bin/python}"
LC="${LCC:-$HOME/Library/Application Support/modretro-chromatic/toolchain/.local/gbdk/bin/lcc}"
"$P" "$O/calibrate.py"
"$LC" -Wm-yC -Wm-yt0 -Wm-ynOPTICS -I"$T" -I"$O" -o "$T/optics.gbc" "$O/probe.c"
"$P" "$O/verify.py"
