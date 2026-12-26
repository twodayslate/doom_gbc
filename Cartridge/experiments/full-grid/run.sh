#!/bin/sh
# Requires the existing local, pinned Fast Play harness and camera fixtures.
set -eu
cd "$(dirname "$0")/../.."
P="${PYTHON:-$HOME/Library/Application Support/modretro-chromatic/toolchain/.local/pyboy-venv/bin/python}"
T=experiments/pattern-bank
Q=experiments/split-view
Z=experiments/full-grid
O=build/split-view
export DENSE=1 PYTHONDONTWRITEBYTECODE=1
unset ALWAYS_COPY
for fixture in Packed.gbc dense.npz densePaint.npz dense80.npz; do
    if [ ! -f "$O/$fixture" ]; then
        "$T/run.sh"
        break
    fi
done
export PYTHONPATH="$T:$Q:experiments/panorama:experiments/scene-tiles:tests:tools${PYTHONPATH:+:$PYTHONPATH}"
if [ "${REUSE_TRACES:-0}" != 1 ]; then
    "$P" "$Z/grid.py" 3 > "$O/full-trace.log"
    "$P" "$Z/columns.py" > "$O/full-columns.log"
fi
for step in build finishes soft relief; do
    "$P" "$Z/$step.py" > "$O/full-$step.log"
done
(cd "$O" && shasum -a 256 Packed.gbc World.gbc Finish.gbc Soft.gbc Relief.gbc > full-hashes.txt)
"$P" "$Z/verify_world.py" Relief > "$O/verified-world.log"
"$P" "$T/benchmarks.py" Packed World Relief > "$O/full-benchmarks.log"
"$P" "$Z/sample_walks.py"
"$P" "$Z/coverage_plot.py"
"$P" "$Z/compare_grid.py" > "$O/full-compare.log"
ffmpeg -v error -xerror -i "$O/full-grid.mp4" -f null -
