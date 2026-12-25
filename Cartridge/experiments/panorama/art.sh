#!/bin/sh
# Run the matched visual comparison using the existing v84 build and local fixtures.
set -eu
cd "$(dirname "$0")/../.."
L=experiments/panorama
R=build/panorama
P="${PYTHON:-$HOME/Library/Application Support/modretro-chromatic/toolchain/.local/pyboy-venv/bin/python}"
mkdir -p "$R"
export PYTHONPATH="$L:experiments/scene-tiles:tests:tools${PYTHONPATH:+:$PYTHONPATH}"
if [ ! -f "$R/trim.gbc" ]; then
    "$P" "$L/fine_grid.py" > "$R/art-base.log"
    "$P" "$L/full.py" >> "$R/art-base.log"
fi
"$P" "$L/framing.py" > "$R/framing.log"
"$P" "$L/room_art.py" --bake > "$R/polish.log"
"$P" "$L/check.py" framing shaded > "$R/shaded-check.log"
"$P" "$L/transition_test.py" framing shaded > "$R/shaded-boundary.log"
"$P" tests/test_ledge_crossing.py "$R/shaded.gbc" > "$R/shaded-ledge.log"
"$P" "$L/measure.py" trim framing shaded > "$R/shaded-benchmark.log"
"$P" "$L/art_review.py" --movie > "$R/art-review.log"
(cd "$R" && shasum -a 256 trim.gbc framing.gbc shaded.gbc > ART-SHA256SUMS)
cp "$L/GRAPHICS.md" "$R/GRAPHICS.md"
