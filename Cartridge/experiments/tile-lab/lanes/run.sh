#!/bin/sh
set -eu
cd "$(dirname "$0")/../../.."
E=experiments/tile-lab
L=$E/lanes
D=build/shared-v90/lanes
P="${PYTHON:-python3}"
export PYTHONPATH="$L:$E/stability:$E/sections:$E/four:$E/mapping:$E:experiments/pixel-audit:tests:tools"
export OPENBLAS_NUM_THREADS=1 VECLIB_MAXIMUM_THREADS=2 PYTHONDONTWRITEBYTECODE=1
test -f "$D/lanes.gbc.debug/symbols.noi"
"$P" tests/test_shared_tiles.py --rom "$D/lanes.gbc"
"$P" tests/test_fast_colors.py --rom "$D/lanes.gbc" \
    --wad build/optimization-lab/round4/geometry-fixture.wad --output "$D/fast.json"
"$P" tests/test_shared_play.py --rom "$D/lanes.gbc" --wad build/optimization-lab/round4/geometry-fixture.wad
"$P" "$L/grid_trial.py"
"$P" "$L/verify_motion.py" "$D/gridABC.gbc" build/shared-v90/flash/fixed.gbc build/shared-v90/flash/fixed.gbc
cp "$D/verify-gridABC.csv" "$D/grid_motion.csv"
"$P" "$L/reuse_rays.py"
"$P" "$L/shade.py"
"$P" "$L/verify_motion.py" "$D/lanes.gbc" "$D/shade_steps.gbc"
"$P" "$L/check_writer.py"
"$P" "$L/replay.py"
"$P" "$L/phases.py"
"$P" "$L/measure_lanes.py" bench visual
if command -v ffmpeg >/dev/null 2>&1; then
    "$P" "$L/measure_lanes.py" video
fi
