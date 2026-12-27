#!/bin/sh
# Run against the linked v98 frame timing build.
set -eu
cd "$(dirname "$0")/../../../.."
E=experiments/tile-lab
H=$E/relay
V=$H/crossings
P="${PYTHON:-python3}"
export PYTHONPATH="$V:$H/frames:$H/rays:$H/spans:$H/writer:$H/raster:$H/posts:$H/edges:$H/surfaces:$H/columns:$H/grid:$H/single:$H:$E/wide:$E/finish:$E/lanes:$E/stability:$E/sections:$E/four:$E/mapping:$E:experiments/pixel-audit:tests:tools"
export PYTHONDONTWRITEBYTECODE=1 PYTHONOPTIMIZE=0 OPENBLAS_NUM_THREADS=1 VECLIB_MAXIMUM_THREADS=2

build_crossings() {
    if [ ! -f build/shared-v90/frames/both.gbc ]; then
        "$H/frames/run.sh" build
    fi
    "$P" "$V/build99.py"
}

case "${1:-build}" in
    build) build_crossings ;;
    thinkcheck) shift; "$P" "$V/verifythink99.py" "$@" ;;
    crossings) "$P" "$V/crossings99.py" ;;
    records) "$P" "$V/bench99.py" "$@" ;;
    report) "$P" "$V/bench99.py" summary ;;
    frames|inputscheck|queuecheck|verify|components|speed|headings|stages|profile|compare|time|controls|scores|replay|video|check|live)
        "$P" "$V/bench99.py" "$1" ;;
    all)
        build_crossings
        "$P" "$V/crossings99.py"
        "$P" "$V/verifythink99.py"
        for task in frames queuecheck inputscheck records verify check live stages profile components headings compare; do
            "$P" "$V/bench99.py" "$task"
        done
        if command -v ffmpeg >/dev/null 2>&1; then
            "$P" "$V/bench99.py" video
        fi
        ;;
    *) echo "Use build, crossings, frames, thinkcheck, queuecheck, inputscheck, records, verify, check, live, stages, profile, components, headings, compare, report, video or all." >&2; exit 2 ;;
esac
