#!/bin/sh
# All outputs are local, based on the user's already linked posts cartridge.
set -eu
cd "$(dirname "$0")/../../../.."
E=experiments/tile-lab
H=$E/relay
N=$H/raster
P="${PYTHON:-python3}"
export PYTHONPATH="$N:$H/posts:$H/edges:$H/surfaces:$H/columns:$H/grid:$H/single:$H:$E/wide:$E/finish:$E/lanes:$E/stability:$E/sections:$E/four:$E/mapping:$E:experiments/pixel-audit:tests:tools"
export PYTHONDONTWRITEBYTECODE=1 PYTHONOPTIMIZE=0 OPENBLAS_NUM_THREADS=1 VECLIB_MAXIMUM_THREADS=2

build_raster() {
    if [ ! -f build/shared-v90/posts/both.gbc ]; then
        "$H/posts/run.sh" build
    fi
    "$P" "$N/build94.py"
}

check_raster() {
    "$P" "$N/check94.py" --all
    "$P" "$N/live94.py"
    for tag in stream walls; do
        "$P" "$N/check94.py" "build/shared-v90/raster/$tag.gbc"
    done
}

case "${1:-build}" in
    build) build_raster ;;
    check) check_raster ;;
    live) "$P" "$N/live94.py" ;;
    stages) "$P" "$N/stages94.py" ;;
    report) "$P" "$N/bench94.py" summary ;;
    components|headings|profile|compare|time|controls|scores|replay|video)
        "$P" "$N/bench94.py" "$1" ;;
    all)
        build_raster
        check_raster
        "$P" "$N/stages94.py"
        for task in profile components headings compare; do
            "$P" "$N/bench94.py" "$task"
        done
        if command -v ffmpeg >/dev/null 2>&1; then
            "$P" "$N/bench94.py" video
        fi
        ;;
    *) echo "Use build, check, live, stages, profile, components, headings, compare, report, video or all." >&2; exit 2 ;;
esac
