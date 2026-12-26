#!/bin/sh
# Run from a checkout with the pinned local inputs used by full-grid.
set -eu
cd "$(dirname "$0")/../.."
P="${PYTHON:-$HOME/Library/Application Support/modretro-chromatic/toolchain/.local/pyboy-venv/bin/python}"
T=experiments/pattern-bank
Q=experiments/split-view
Z=experiments/full-grid
V=experiments/continuous
O=build/split-view
export DENSE=1 PYTHONDONTWRITEBYTECODE=1
unset ALWAYS_COPY
for fixture in Relief.npz Relief.gbc Relief.csv world-rays.npz; do
    if [ ! -f "$O/$fixture" ]; then
        "$Z/run.sh"
        break
    fi
done
export PYTHONPATH="$V:$Z:$T:$Q:experiments/panorama:experiments/scene-tiles:tests:tools${PYTHONPATH:+:$PYTHONPATH}"
set -- Relief Arc120 Arc176 Arc224 Center176 Center224 Center272 Center320 Center384 \
    Even176 Even224 Even272 Even320 Even384 EdgesOnly Glide
"$P" "$V/glide.py" --all > "$O/continuous-build.log"
(cd "$O" && for i do shasum -a 256 "$i.gbc"; done > continuous-hashes.txt)
"$P" "$V/geometry_check.py" > "$O/continuous-geom.log"
"$P" "$V/verify.py" Glide > "$O/glide-verify.log"
"$P" "$T/benchmarks.py" Relief Center272 EdgesOnly Glide > "$O/continuous-bench.log"
"$P" "$V/changes.py" "$@" > "$O/continuous-steps.log"
"$P" "$V/changes.py" --reversals "$@"
"$P" "$V/summarize.py" continuous-changes.csv continuous-reversals.csv
"$P" "$V/evidence.py" > "$O/continuous-evidence.log"
ffmpeg -v error -xerror -i "$O/continuous.mp4" -f null -
