#!/bin/sh
# Rebuild the native comparisons from the existing local renderer fixtures.
set -eu
cd "$(dirname "$0")/../.."
P="${PYTHON:-$HOME/Library/Application Support/modretro-chromatic/toolchain/.local/pyboy-venv/bin/python}"
T=experiments/pattern-bank
Q=experiments/split-view
O=build/split-view
mkdir -p "$O"
export DENSE=1 PYTHONDONTWRITEBYTECODE=1
export PYTHONPATH="$Q:experiments/panorama:experiments/scene-tiles:tests:tools${PYTHONPATH:+:$PYTHONPATH}"
unset ALWAYS_COPY
if [ ! -f "$O/dense.npz" ] || [ ! -f "$O/dense80.npz" ]; then
    "$P" "$Q/project.py"
    "$P" "$Q/dictionary.py" 80
fi
"$P" "$Q/surfaces.py" > "$O/patterns-base.log"
"$P" "$T/extend_grid.py" > "$O/patterns-grid.log"
"$P" "$T/library.py" > "$O/patterns-build.log"
set -- densePaint Library Reuse Edges Coverage Packed
(cd "$O" && shasum -a 256 densePaint.gbc Library.gbc Reuse.gbc Edges.gbc Coverage.gbc Packed.gbc > patterns-hashes.txt)
"$P" "$T/verify.py" > "$O/patterns-verification.log"
"$P" "$T/benchmarks.py" "$@" combine > "$O/patterns-trials.log"
"$P" "$T/report.py"
ffmpeg -v error -xerror -i "$O/patterns.mp4" -f null -
