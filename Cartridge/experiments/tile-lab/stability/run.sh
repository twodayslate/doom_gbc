#!/bin/sh
set -eu
cd "$(dirname "$0")/../../.."
E=experiments/tile-lab
F=$E/stability
P="${PYTHON:-python3}"
export PYTHONPATH="$F:$E/sections:$E/four:$E/mapping:$E:experiments/pixel-audit:tests:tools"
export OPENBLAS_NUM_THREADS=1 VECLIB_MAXIMUM_THREADS=2 PYTHONDONTWRITEBYTECODE=1
"$P" "$F/native_maps.py"
"$P" "$F/steady.py" steady rings palette
"$P" "$F/moving.py"
"$P" "$F/evaluate.py" live fixed expanded palette rings steady moving
"$P" "$F/profile_walk.py"
"$P" "$F/coverage_walk.py"
if command -v ffmpeg >/dev/null 2>&1; then
    "$P" "$F/motion_video.py"
fi
