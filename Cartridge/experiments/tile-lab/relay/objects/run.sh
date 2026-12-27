#!/bin/sh
# Use the linked v100 cartridge as the baseline.
set -eu
cd "$(dirname "$0")/../../../.."
E=experiments/tile-lab
H=$E/relay
B=$H/objects
P="${PYTHON:-python3}"
export PYTHONPATH="$B:$H/walls:$H/crossings:$H/frames:$H/rays:$H/spans:$H/writer:$H/raster:$H/posts:$H/edges:$H/surfaces:$H/columns:$H/grid:$H/single:$H:$E/wide:$E/finish:$E/lanes:$E/stability:$E/sections:$E/four:$E/mapping:$E:experiments/pixel-audit:tests:tools"
export PYTHONDONTWRITEBYTECODE=1 PYTHONOPTIMIZE=0 OPENBLAS_NUM_THREADS=1 VECLIB_MAXIMUM_THREADS=2

build_objects() {
    if [ ! -f build/shared-v90/walls/both.gbc ]; then
        "$H/walls/run.sh" build
    fi
    "$P" "$B/build101.py"
}

case "${1:-build}" in
    build) build_objects ;;
    costs) shift; "$P" "$B/cost101.py" "$@" ;;
    scancheck) shift; "$P" "$B/verify_scan101.py" "$@" ;;
    heightcheck) shift; "$P" "$B/verify_height101.py" "$@" ;;
    picturecheck) shift; "$P" "$B/verify_picture101.py" "$@" ;;
    alertcheck) shift; "$P" "$B/verify_alert101.py" "$@" ;;
    objectcheck) shift; "$P" "$B/verify_objects101.py" "$@" ;;
    trials) "$P" "$B/trials101.py" ;;
    starts) "$P" "$B/starts101.py" ;;
    guncheck) shift; "$P" "$B/verify_gun101.py" "$@" ;;
    records|thinkcheck|wallcheck|writercheck) "$P" "$B/bench101.py" "$@" ;;
    report) "$P" "$B/bench101.py" summary ;;
    frames|inputscheck|queuecheck|crossings|verify|components|speed|headings|stages|profile|compare|time|controls|scores|replay|video|check|live)
        "$P" "$B/bench101.py" "$1" ;;
    all)
        build_objects
        "$P" "$B/cost101.py"
        "$P" "$B/verify_scan101.py"
        "$P" "$B/verify_height101.py"
        "$P" "$B/verify_picture101.py"
        "$P" "$B/verify_alert101.py"
        "$P" "$B/verify_objects101.py"
        "$P" "$B/trials101.py"
        "$P" "$B/starts101.py"
        "$P" "$B/verify_gun101.py"
        for task in wallcheck writercheck crossings thinkcheck frames queuecheck inputscheck records verify check live stages profile components headings compare; do
            "$P" "$B/bench101.py" "$task"
        done
        if command -v ffmpeg >/dev/null 2>&1; then
            "$P" "$B/bench101.py" video
        fi
        ;;
    *) echo "Use build, costs, scancheck, heightcheck, picturecheck, guncheck, alertcheck, objectcheck, trials, starts, wallcheck, writercheck, crossings, frames, thinkcheck, queuecheck, inputscheck, records, verify, check, live, stages, profile, components, headings, compare, report, video or all." >&2; exit 2 ;;
esac
