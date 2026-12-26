#!/bin/sh
# Compile and verify six independent lab cartridges. Leave the project alone.
set -eu
cd "$(dirname "$0")/../.."
P="${PYTHON:-$HOME/Library/Application Support/modretro-chromatic/toolchain/.local/pyboy-venv/bin/python}"
export PYTHONPATH="experiments/panorama:experiments/scene-tiles:tests:tools${PYTHONPATH:+:$PYTHONPATH}"
export PYTHONDONTWRITEBYTECODE=1
Q=experiments/split-view
O=build/split-view
mkdir -p "$O"
set -- view20 view40 view80 dense20 dense40 dense80
for DENSE in 0 1; do
    export DENSE
    "$P" "$Q/project.py" > "$O/trace-$DENSE.log"
    "$P" "$Q/dictionary.py" 20 40 80 > "$O/dictionary-$DENSE.log"
    "$P" "$Q/cart.py" > "$O/link-$DENSE.log"
done
unset DENSE
"$P" "$Q/check.py" "$@" > "$O/checked.log"
"$P" "$Q/routes.py" v89 v84 "$@" > "$O/routes.log"
"$P" "$Q/motion.py"
"$P" "$Q/inspect_views.py"
"$P" "$Q/record.py"
ffmpeg -v error -xerror -i "$O/comparison.mp4" -f null -
(cd "$O" && shasum -a 256 view[248]0.gbc dense[248]0.gbc > SHA256SUMS)
