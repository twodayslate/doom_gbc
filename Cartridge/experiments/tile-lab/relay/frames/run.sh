#!/bin/sh
# Use the linked v97 ray cartridge as the before build.
set -eu
cd "$(dirname "$0")/../../../.."
E=experiments/tile-lab
H=$E/relay
L=$H/frames
P="${PYTHON:-python3}"
export PYTHONPATH="$L:$H/rays:$H/spans:$H/writer:$H/raster:$H/posts:$H/edges:$H/surfaces:$H/columns:$H/grid:$H/single:$H:$E/wide:$E/finish:$E/lanes:$E/stability:$E/sections:$E/four:$E/mapping:$E:experiments/pixel-audit:tests:tools"
export PYTHONDONTWRITEBYTECODE=1 PYTHONOPTIMIZE=0 OPENBLAS_NUM_THREADS=1 VECLIB_MAXIMUM_THREADS=2

build_frames() {
    if [ ! -f build/shared-v90/rays/both.gbc ]; then
        "$H/rays/run.sh" build
    fi
    "$P" "$L/build98.py"
}

case "${1:-build}" in
    build) build_frames ;;
    clipcheck|simcheck|queuecheck|inputscheck) "$P" "$L/verify${1%check}98.py" ;;
    budgets) shift; "$P" "$L/budgets98.py" "$@" ;;
    frames) "$P" "$L/frame98.py" ;;
    records) "$P" "$L/bench98.py" "$@" ;;
    report) "$P" "$L/bench98.py" summary ;;
    verify|components|speed|headings|stages|profile|compare|time|controls|scores|replay|video|check|live)
        "$P" "$L/bench98.py" "$1" ;;
    all)
        build_frames
        "$P" "$L/frame98.py"
        for unit in clip sim queue inputs; do "$P" "$L/verify${unit}98.py"; done
        for task in records verify check live stages profile components headings compare; do
            "$P" "$L/bench98.py" "$task"
        done
        if command -v ffmpeg >/dev/null 2>&1; then
            "$P" "$L/bench98.py" video
        fi
        ;;
    *) echo "Use build, budgets, frames, clipcheck, simcheck, queuecheck, inputscheck, records, verify, check, live, stages, profile, components, headings, compare, report, video or all." >&2; exit 2 ;;
esac
