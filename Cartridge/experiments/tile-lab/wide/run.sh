#!/bin/sh
# Run from any directory. All artifacts stay in the project's local build tree.
set -eu
cd "$(dirname "$0")/../../.."
E=experiments/tile-lab
W=$E/wide
P="${PYTHON:-python3}"
export PYTHONPATH="$W:$E/finish:$E/lanes:$E/stability:$E/sections:$E/four:$E/mapping:$E:experiments/pixel-audit:tests:tools"
export PYTHONDONTWRITEBYTECODE=1 OPENBLAS_NUM_THREADS=1 VECLIB_MAXIMUM_THREADS=2
export PYTHONOPTIMIZE=0
for file in build/shared-v90/finish/finish.gbc build/shared-v90/finish/finish.gbc.debug/symbols.noi "${GBC_GEOMETRY_WAD:-build/optimization-lab/round4/geometry-fixture.wad}"; do
    if [ ! -s "$file" ]; then
        echo "Missing $file. See $W/README.md for the build inputs." >&2
        exit 1
    fi
done
action="${1:-build}"
if [ "$#" -gt 0 ]; then shift; fi
case "$action" in
    build)
        "$P" "$W/check_projection.py"
        "$P" "$W/widths.py" build 160
        "$P" "$W/live40/hybrid.py" build
        ;;
    all)
        "$P" "$W/check_projection.py"
        "$P" "$W/widths.py" build
        "$P" "$W/live40/hybrid.py" build
        "$P" "$W/widths.py" check
        "$P" "$W/widths.py" time
        "$P" "$W/widths.py" compare
        "$P" "$W/widths.py" motion
        for task in check time compare live; do "$P" "$W/live40/hybrid.py" "$task"; done
        "$P" "$W/holdout.py"
        if command -v ffmpeg >/dev/null 2>&1; then
            "$P" "$W/video.py"
            "$P" "$W/freeplay.py"
        fi
        ;;
    compare|time|motion|pack|check) "$P" "$W/widths.py" "$action" "$@" ;;
    widths) "$P" "$W/widths.py" build "$@" ;;
    hybrid) "$P" "$W/live40/hybrid.py" "$@" ;;
    video|holdout|freeplay) "$P" "$W/$action.py" "$@" ;;
    *) echo "Use build, widths, pack, check, time, compare, motion, hybrid, holdout, video, freeplay or all." >&2; exit 2 ;;
esac
