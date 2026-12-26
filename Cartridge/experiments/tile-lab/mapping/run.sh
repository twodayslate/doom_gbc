#!/bin/sh
# Use the same local ROM and camera fixtures as v90 and the pixel audit.
set -eu
cd "$(dirname "$0")/../../.."
P="${PYTHON:-python3}"
export PYTHONDONTWRITEBYTECODE=1
export OPENBLAS_NUM_THREADS=1 VECLIB_MAXIMUM_THREADS=2
export PYTHONPATH=experiments/tile-lab:experiments/pixel-audit:tests:tools
for name in capture90 probe measure90 train90 general plates; do
    "$P" "experiments/tile-lab/mapping/$name.py"
done
