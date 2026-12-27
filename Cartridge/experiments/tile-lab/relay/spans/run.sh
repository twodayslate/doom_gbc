#!/bin/sh
# All outputs are local, based on the user's already linked tile writer cartridge.
set -eu
cd "$(dirname "$0")/../../../.."
E=experiments/tile-lab
H=$E/relay
T=$H/writer
N=$H/raster
F=$H/spans
P="${PYTHON:-python3}"
export PYTHONPATH="$F:$T:$N:$H/posts:$H/edges:$H/surfaces:$H/columns:$H/grid:$H/single:$H:$E/wide:$E/finish:$E/lanes:$E/stability:$E/sections:$E/four:$E/mapping:$E:experiments/pixel-audit:tests:tools"
export PYTHONDONTWRITEBYTECODE=1 PYTHONOPTIMIZE=0 OPENBLAS_NUM_THREADS=1 VECLIB_MAXIMUM_THREADS=2

build_spans() {
    if [ ! -f build/shared-v90/writer/both.gbc ]; then
        "$T/run.sh" build
    fi
    "$P" "$F/build96.py"
}

verify_spans() {
    for tag in floor wall both; do
        "$P" "$F/verify96.py" "build/shared-v90/spans/$tag.gbc"
    done
    "$P" "$F/paint96.py"
}

case "${1:-build}" in
    build) build_spans ;;
    cost) "$P" "$F/cost96.py" ;;
    verify) verify_spans ;;
    report) "$P" "$F/bench96.py" summary ;;
    components|headings|stages|profile|compare|time|controls|scores|replay|video|check|live)
        "$P" "$F/bench96.py" "$1" ;;
    all)
        build_spans
        verify_spans
        "$P" "$F/cost96.py"
        for task in check live stages profile components headings compare; do
            "$P" "$F/bench96.py" "$task"
        done
        if command -v ffmpeg >/dev/null 2>&1; then
            "$P" "$F/bench96.py" video
        fi
        ;;
    *) echo "Use build, cost, verify, check, live, stages, profile, components, headings, compare, report, video or all." >&2; exit 2 ;;
esac
