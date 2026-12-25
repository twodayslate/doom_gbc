#!/bin/sh
# Run this in the local project with the existing v84 ROM and debug symbols.
set -eu
cd "$(dirname "$0")/../.."
X=experiments/scene-tiles
D=build/scene-tiles
P="${PYTHON:-$HOME/Library/Application Support/modretro-chromatic/toolchain/.local/pyboy-venv/bin/python}"
mkdir -p "$D"
"$P" "$X/scene.py" > "$D/bake.log"
"$P" "$X/compile_views.py" > "$D/build.log"
"$P" "$X/art.py" >> "$D/build.log"
"$P" "$X/atlas.py" >> "$D/build.log"
for tag in direct pilot atlas; do
    "$P" "$X/check.py" "$tag" > "$D/$tag.check"
done
"$P" "$X/transitions.py" > "$D/transitions.log"
for tag in direct atlas; do
    "$P" tests/test_ledge_crossing.py "$D/$tag.gbc" > "$D/$tag-crossing.txt"
    "$P" tests/test_ledge_visibility.py --rom "$D/$tag.gbc" \
        --wad build/optimization-lab/round4/geometry-fixture.wad \
        --symbols build/doom-fast-v84.gbc.debug/symbols.noi > "$D/$tag-visibility.txt"
done
"$P" "$X/bench.py" v84 direct atlas pilot > "$D/measure.log"
"$P" "$X/views.py" v84 pilot atlas
"$P" "$X/show.py" > "$D/shots.log"
shasum -a 256 "$D/atlas.gbc" "$D/direct.gbc" "$D/pilot.gbc" > "$D/SHA256SUMS"
cp "$X/README.md" "$D/README.md"
