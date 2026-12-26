#!/bin/sh
# Requires locally saved PC captures and all three previously built ROMs.
set -eu
cd "$(dirname "$0")/../.."
P="${PYTHON:-$HOME/Library/Application Support/modretro-chromatic/toolchain/.local/pyboy-venv/bin/python}"
A=experiments/pixel-audit
export PYTHONDONTWRITEBYTECODE=1 PYTHONPATH="tests:tools${PYTHONPATH:+:$PYTHONPATH}"
for step in test_score frames score report; do
    "$P" "$A/$step.py"
done
