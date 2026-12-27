#!/bin/sh
# Use the linked v99 cartridge as the baseline.
set -eu
cd "$(dirname "$0")/../../../.."
E=experiments/tile-lab
H=$E/relay
B=$H/walls
P="${PYTHON:-python3}"
export PYTHONPATH="$B:$H/crossings:$H/frames:$H/rays:$H/spans:$H/writer:$H/raster:$H/posts:$H/edges:$H/surfaces:$H/columns:$H/grid:$H/single:$H:$E/wide:$E/finish:$E/lanes:$E/stability:$E/sections:$E/four:$E/mapping:$E:experiments/pixel-audit:tests:tools"
export PYTHONDONTWRITEBYTECODE=1 PYTHONOPTIMIZE=0 OPENBLAS_NUM_THREADS=1 VECLIB_MAXIMUM_THREADS=2

build_walls() {
    if [ ! -f build/shared-v90/crossings/both.gbc ]; then
        "$H/crossings/run.sh" build
    fi
    "$P" "$B/build100.py"
}

case "${1:-build}" in
    build) build_walls ;;
    packing) "$P" "$B/packing100.py" ;;
    costs) shift; "$P" "$B/cost100.py" "$@" ;;
    wallcheck) shift; "$P" "$B/verifywall100.py" "$@" ;;
    records|thinkcheck) "$P" "$B/bench100.py" "$@" ;;
    report) "$P" "$B/bench100.py" summary ;;
    frames|inputscheck|queuecheck|crossings|verify|components|speed|headings|stages|profile|compare|time|controls|scores|replay|video|check|live)
        "$P" "$B/bench100.py" "$1" ;;
    all)
        build_walls
        "$P" "$B/cost100.py"
        "$P" "$B/packing100.py"
        "$P" "$B/verifywall100.py"
        for task in crossings thinkcheck frames queuecheck inputscheck records verify check live stages profile components headings compare; do
            "$P" "$B/bench100.py" "$task"
        done
        if command -v ffmpeg >/dev/null 2>&1; then
            "$P" "$B/bench100.py" video
        fi
        ;;
    *) echo "Use build, costs, packing, wallcheck, crossings, frames, thinkcheck, queuecheck, inputscheck, records, verify, check, live, stages, profile, components, headings, compare, report, video or all." >&2; exit 2 ;;
esac
