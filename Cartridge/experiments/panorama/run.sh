#!/bin/sh
# Requires the existing v84 ROM, its symbols and the matching local map fixture.
set -eu
cd "$(dirname "$0")/../.."
L=experiments/panorama
R=build/panorama
P="${PYTHON:-$HOME/Library/Application Support/modretro-chromatic/toolchain/.local/pyboy-venv/bin/python}"
mkdir -p "$R"
if [ ! -f build/scene-tiles/atlas.gbc ]; then
    sh experiments/scene-tiles/run.sh
fi
export PYTHONPATH="$L:experiments/scene-tiles:tests:tools${PYTHONPATH:+:$PYTHONPATH}"
"$P" "$L/geometry.py" > "$R/bake.log"
"$P" "$L/paint.py" >> "$R/bake.log"
"$P" "$L/build.py" > "$R/compile.log"
"$P" "$L/fine_grid.py" >> "$R/bake.log"
"$P" "$L/full.py" >> "$R/compile.log"
"$P" "$L/check.py" room lit trim > "$R/grid-check.log"
"$P" "$L/transition_test.py" > "$R/boundaries.log"
"$P" tests/test_ledge_crossing.py "$R/trim.gbc" > "$R/trim-cross.log"
"$P" "$L/measure.py" trim v84 atlas p32 p64 fine slide room lit > "$R/all-measure.log"
"$P" "$L/evidence.py" > "$R/shots.log"
(cd "$R" && shasum -a 256 p32.gbc p64.gbc fine.gbc slide.gbc room.gbc lit.gbc trim.gbc > SHA256SUMS)
cp "$L/README.md" "$R/README.md"
