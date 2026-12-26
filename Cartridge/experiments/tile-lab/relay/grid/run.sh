#!/bin/sh
# Use the linked project and local first-level inputs. No network access required.
set -eu
cd "$(dirname "$0")/../../../.."
E=experiments/tile-lab
H=$E/relay
J=$H/grid
P="${PYTHON:-python3}"
export PYTHONPATH="$J:$H/single:$H:$E/wide:$E/finish:$E/lanes:$E/stability:$E/sections:$E/four:$E/mapping:$E:experiments/pixel-audit:tests:tools"
export PYTHONDONTWRITEBYTECODE=1 PYTHONOPTIMIZE=0 OPENBLAS_NUM_THREADS=1 VECLIB_MAXIMUM_THREADS=2

build_grid() {
    if [ ! -f build/shared-v90/single/single.gbc ]; then
        "$P" "$H/single/build_single.py"
    fi
    "$P" "$J/build_grid90.py"
}
check_grid() {
    "$P" "$J/banks90.py"
    "$P" "$J/check_cells90.py"
    "$P" "$J/check_grid90.py"
    "$P" "$J/check_local90.py"
}
compare_grid() {
    "$P" "$J/compare_grid90.py"
    "$P" "$J/coverage90.py"
}
case "${1:-build}" in
    build) build_grid ;;
    check) check_grid ;;
    compare) compare_grid ;;
    sweep) "$P" "$J/sweep90.py" ;;
    video) "$P" "$J/film_grid90.py" ;;
    all)
        build_grid
        check_grid
        compare_grid
        if command -v ffmpeg >/dev/null 2>&1; then "$P" "$J/film_grid90.py"; fi
        "$P" "$J/sweep90.py"
        ;;
    *) echo "Use build, check, compare, sweep, video or all." >&2; exit 2 ;;
esac
