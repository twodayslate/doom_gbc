#!/bin/sh
# Requires the local pinned build and fixtures described in README.md.
set -eu
cd "$(dirname "$0")/../../.."
P="${PYTHON:-python3}"
DIR=experiments/tile-lab/four
export PYTHONDONTWRITEBYTECODE=1 OPENBLAS_NUM_THREADS=1 VECLIB_MAXIMUM_THREADS=2
export PYTHONPATH="$DIR:experiments/tile-lab/mapping:experiments/tile-lab:experiments/pixel-audit:tests:tools"
for name in matrix joint_test offset depth_checks delta delta_checks paired_checks compare; do
    "$P" "$DIR/$name.py"
done
if command -v ffmpeg >/dev/null 2>&1; then
    "$P" "$DIR/movie.py"
fi
