#!/bin/sh
# Build the dense material variant after the original six controls.
set -eu
cd "$(dirname "$0")/../.."
P="${PYTHON:-$HOME/Library/Application Support/modretro-chromatic/toolchain/.local/pyboy-venv/bin/python}"
export PYTHONPATH="experiments/panorama:experiments/scene-tiles:tests:tools${PYTHONPATH:+:$PYTHONPATH}"
export PYTHONDONTWRITEBYTECODE=1
Q=experiments/split-view
O=build/split-view
if [ ! -f "$O/dense80.npz" ] || [ ! -f "$O/dense.npz" ]; then
    "$Q/run.sh"
fi
DENSE=1 "$P" "$Q/surfaces.py" > "$O/material-build.log"
"$P" "$Q/check.py" densePaint > "$O/material-check.log"
"$P" "$Q/routes.py" dense80 densePaint > "$O/material-time.log"
"$P" "$Q/inspect_views.py" --surfaces
"$P" "$Q/record.py" --surfaces
ffmpeg -v error -xerror -i "$O/materials.mp4" -f null -
(cd "$O" && shasum -a 256 densePaint.gbc > material-hash.txt)
