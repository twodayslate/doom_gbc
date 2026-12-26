#!/bin/sh
# All outputs are local, based on the user's already linked raster cartridge.
set -eu
cd "$(dirname "$0")/../../../.."
E=experiments/tile-lab
H=$E/relay
T=$H/writer
N=$H/raster
P="${PYTHON:-python3}"
export PYTHONPATH="$T:$N:$H/posts:$H/edges:$H/surfaces:$H/columns:$H/grid:$H/single:$H:$E/wide:$E/finish:$E/lanes:$E/stability:$E/sections:$E/four:$E/mapping:$E:experiments/pixel-audit:tests:tools"
export PYTHONDONTWRITEBYTECODE=1 PYTHONOPTIMIZE=0 OPENBLAS_NUM_THREADS=1 VECLIB_MAXIMUM_THREADS=2

build_writer() {
    if [ ! -f build/shared-v90/raster/both.gbc ]; then
        "$N/run.sh" build
    fi
    "$P" "$T/build95.py"
}

verify_writer() {
    for tag in dispatch lookup both; do
        "$P" "$T/verify95.py" "build/shared-v90/writer/$tag.gbc"
    done
}

case "${1:-build}" in
    build) build_writer ;;
    verify) verify_writer ;;
    tags) "$P" "$T/tags95.py" ;;
    report) "$P" "$T/bench95.py" summary ;;
    components|headings|stages|profile|compare|time|controls|scores|replay|video|check|live)
        "$P" "$T/bench95.py" "$1" ;;
    all)
        build_writer
        verify_writer
        "$P" "$T/tags95.py"
        for task in check live stages profile components headings compare; do
            "$P" "$T/bench95.py" "$task"
        done
        if command -v ffmpeg >/dev/null 2>&1; then
            "$P" "$T/bench95.py" video
        fi
        ;;
    *) echo "Use build, verify, tags, check, live, stages, profile, components, headings, compare, report, video or all." >&2; exit 2 ;;
esac
