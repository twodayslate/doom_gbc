#!/bin/sh
set -eu
cd "$(dirname "$0")/../.."
P="${PYTHON:-$HOME/Library/Application Support/modretro-chromatic/toolchain/.local/pyboy-venv/bin/python}"
W=experiments/column-width
D=build/column-width
V=experiments/continuous
mkdir -p "$D"
if [ ! -f build/split-view/Glide.npz ]; then
    "$V/run.sh"
fi
export PYTHONDONTWRITEBYTECODE=1 DENSE=1
export PYTHONPATH="$V:experiments/full-grid:experiments/pattern-bank:experiments/split-view:experiments/panorama:experiments/scene-tiles:tests:tools${PYTHONPATH:+:$PYTHONPATH}"
"$P" "$W/widths.py" > "$D/build.log"
for n in 40 80 160; do
    "$P" "$W/validate.py" "$n" > "$D/verify-$n.log"
done
"$P" "$W/comparison.py" --capture
"$P" "$W/timing.py"
