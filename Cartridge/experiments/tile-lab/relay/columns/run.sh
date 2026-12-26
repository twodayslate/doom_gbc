#!/bin/sh
# Use only already imported game data and the project's local references.
set -eu
cd "$(dirname "$0")/../../../.."
E=experiments/tile-lab
H=$E/relay
U=$H/columns
P="${PYTHON:-python3}"
export PYTHONPATH="$U:$H/grid:$H/single:$H:$E/wide:$E/finish:$E/lanes:$E/stability:$E/sections:$E/four:$E/mapping:$E:experiments/pixel-audit:tests:tools"
export PYTHONDONTWRITEBYTECODE=1 PYTHONOPTIMIZE=0 OPENBLAS_NUM_THREADS=1 VECLIB_MAXIMUM_THREADS=2

build_columns() {
    if [ ! -f build/shared-v90/grid/grid.gbc ]; then
        "$H/grid/run.sh" build
    fi
    "$P" "$U/build_columns90.py"
}
check_columns() {
    "$P" "$U/tilemix90.py"
    "$P" "$U/check_columns90.py"
    "$P" "$U/check_rays90.py"
    "$P" "$U/check_fold90.py"
}
compare_columns() {
    "$P" "$U/components90.py"
    "$P" "$U/compare_columns90.py"
    "$P" "$U/report90.py"
}
case "${1:-build}" in
    build) build_columns ;;
    check) check_columns ;;
    compare) compare_columns ;;
    report) "$P" "$U/report90.py" ;;
    video) "$P" "$U/film_columns90.py" ;;
    all)
        build_columns
        check_columns
        compare_columns
        if command -v ffmpeg >/dev/null 2>&1; then "$P" "$U/film_columns90.py"; fi
        ;;
    *) echo "Use build, check, compare, report, video or all." >&2; exit 2 ;;
esac
