#!/bin/sh
set -eu
cd "$(dirname "$0")/../../.."
E=experiments/tile-lab
V=$E/finish
D=build/shared-v90/finish
P="${PYTHON:-python3}"
export PYTHONPATH="$V:$E/lanes:$E/stability:$E/sections:$E/four:$E/mapping:$E:experiments/pixel-audit:tests:tools"
export OPENBLAS_NUM_THREADS=1 VECLIB_MAXIMUM_THREADS=2 PYTHONDONTWRITEBYTECODE=1
for rom in build/shared-v90/lanes/lanes.gbc "$D/finish.gbc"; do
    test -s "$rom.debug/symbols.noi"
done
"$P" tests/test_shared_tiles.py --rom "$D/finish.gbc"
"$P" tests/test_fast_colors.py --rom "$D/finish.gbc" \
    --wad build/optimization-lab/round4/geometry-fixture.wad --output "$D/fast.json"
"$P" tests/test_shared_play.py --rom "$D/finish.gbc" --wad build/optimization-lab/round4/geometry-fixture.wad
"$P" "$V/audit.py" bench visual validate
"$P" "$V/strips.py" "$D/finish.gbc"
"$P" "$V/moving.py"
"$P" "$V/history.py"
if command -v ffmpeg >/dev/null 2>&1; then
    "$P" "$V/audit.py" video
fi
