#!/bin/sh
set -eu
cd "$(dirname "$0")/../.."
P="${PYTHON:-$HOME/Library/Application Support/modretro-chromatic/toolchain/.local/pyboy-venv/bin/python}"
E=experiments/tile-lab
D=build/tile-lab
mkdir -p "$D"
export DENSE=1 PYTHONDONTWRITEBYTECODE=1 OPENBLAS_NUM_THREADS=1 VECLIB_MAXIMUM_THREADS=2
export PYTHONPATH="$E:experiments/column-width:experiments/pixel-audit:experiments/continuous:experiments/full-grid:experiments/pattern-bank:experiments/split-view:experiments/panorama:experiments/scene-tiles:tests:tools${PYTHONPATH:+:$PYTHONPATH}"
"$P" "$E/studio.py"
"$P" "$E/encode.py" plain 240 5 0 --live
"$P" "$E/encode.py" mixed 240 5 0.34 --live
"$P" "$E/encode.py" bold 240 5 0.91 --live
"$P" "$E/encode.py" fine 480 8 0.34 --extra
"$P" "$E/motion.py" joint calm lit
"$P" "$E/contrast.py"
"$P" "$E/detail.py"
"$P" "$E/rails.py"
"$P" "$E/route.py"
for tag in plain mixed bold fine joint calm lit contrast stream trim detail rails rails-move mixed-move joint-move calm-move trim-move stream-move detail-move; do
    "$P" "$E/transport/bench.py" "$D/$tag.npz" "$D/transport/$tag"
done
"$P" "$E/panorama.py"
for area in entry computer stairs zigzag; do
    for storage in shared local; do
        "$P" "$E/pan/bench.py" "$D/$area-$storage.npz" "$D/pan/$area-$storage"
    done
done
for tag in mixed joint calm lit contrast trim rails; do
    "$P" "$E/live/bench.py" "$D/$tag-live.npz" "$D/live/$tag"
done
"$P" "$E/report.py"
"$P" "$E/show.py"
"$P" "$E/gameplay.py"
