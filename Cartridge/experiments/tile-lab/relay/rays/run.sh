#!/bin/sh
# All outputs are local, based on the user's already linked span cartridge.
set -eu
cd "$(dirname "$0")/../../../.."
E=experiments/tile-lab
H=$E/relay
T=$H/writer
N=$H/raster
F=$H/spans
K=$H/rays
P="${PYTHON:-python3}"
export PYTHONPATH="$K:$F:$T:$N:$H/posts:$H/edges:$H/surfaces:$H/columns:$H/grid:$H/single:$H:$E/wide:$E/finish:$E/lanes:$E/stability:$E/sections:$E/four:$E/mapping:$E:experiments/pixel-audit:tests:tools"
export PYTHONDONTWRITEBYTECODE=1 PYTHONOPTIMIZE=0 OPENBLAS_NUM_THREADS=1 VECLIB_MAXIMUM_THREADS=2

build_rays() {
    if [ ! -f build/shared-v90/spans/both.gbc ]; then
        "$F/run.sh" build
    fi
    "$P" "$K/build97.py"
}

case "${1:-build}" in
    build) build_rays ;;
    cost) "$P" "$K/cost97.py" ;;
    turns) "$P" "$K/turns97.py" ;;
    records) shift; "$P" "$K/verify97.py" "$@" ;;
    report) "$P" "$K/bench97.py" summary ;;
    verify|components|headings|stages|profile|compare|time|controls|scores|replay|video|check|live)
        "$P" "$K/bench97.py" "$1" ;;
    all)
        build_rays
        "$P" "$K/cost97.py"
        "$P" "$K/turns97.py"
        "$P" "$K/verify97.py"
        for task in verify check live stages profile components headings compare; do
            "$P" "$K/bench97.py" "$task"
        done
        if command -v ffmpeg >/dev/null 2>&1; then
            "$P" "$K/bench97.py" video
        fi
        ;;
    *) echo "Use build, cost, turns, records, verify, check, live, stages, profile, components, headings, compare, report, video or all." >&2; exit 2 ;;
esac
