#!/bin/sh
set -eu
cd "$(dirname "$0")/../../.."
T=experiments/tile-lab/sections
D=build/shared-v90/sections
P="${PYTHON:-python3}"
export PYTHONPATH="$T:experiments/tile-lab/four:experiments/tile-lab/mapping:experiments/tile-lab:experiments/pixel-audit:tests:tools"
export OPENBLAS_NUM_THREADS=1 VECLIB_MAXIMUM_THREADS=2 PYTHONDONTWRITEBYTECODE=1
for step in samples route_keys trial validate walkway plates reuse; do
    "$P" "$T/$step.py"
done
if [ -f "$D/live.gbc" ]; then
    "$P" "$T/live.py"
fi
if command -v ffmpeg >/dev/null 2>&1; then
    "$P" "$T/replay.py"
fi
