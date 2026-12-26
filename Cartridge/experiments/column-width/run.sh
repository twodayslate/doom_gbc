#!/bin/sh
set -eu
cd "$(dirname "$0")/../.."
P="${PYTHON:-$HOME/Library/Application Support/modretro-chromatic/toolchain/.local/pyboy-venv/bin/python}"
W=experiments/column-width
D=build/column-width
V=experiments/continuous
mkdir -p "$D"
unset ALWAYS_COPY
for input in Glide.npz Glide.gbc world-rays.npz; do
    if [ ! -f "build/split-view/$input" ]; then
        "$V/run.sh"
        break
    fi
done
export PYTHONDONTWRITEBYTECODE=1 DENSE=1
export PYTHONPATH="$V:experiments/full-grid:experiments/pattern-bank:experiments/split-view:experiments/panorama:experiments/scene-tiles:tests:tools${PYTHONPATH:+:$PYTHONPATH}"
"$P" "$W/widths.py" > "$D/build.log"
for n in 40 80 160; do
    "$P" "$W/validate.py" "$n" > "$D/verify-$n.log"
done
for n in 40 80 160; do
    echo "Width$n"
    sed '/^UserWarning:/d' "$D/verify-$n.log"
done > "$D/verification.txt"
"$P" "$W/comparison.py" --capture
"$P" "$W/timing.py"
"$P" "$W/dense_source.py"
for n in 20 40 80 160; do
    "$P" "$W/still.py" "$n"
done
"$P" "$W/still.py" --report
