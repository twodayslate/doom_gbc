#!/bin/sh
# Cartridge inputs, references and generated media stay local.
set -eu
cd "$(dirname "$0")/../../../.."
E=experiments/tile-lab
H=$E/relay
M=$H/surfaces
P="${PYTHON:-python3}"
export PYTHONPATH="$M:$H/columns:$H/grid:$H/single:$H:$E/wide:$E/finish:$E/lanes:$E/stability:$E/sections:$E/four:$E/mapping:$E:experiments/pixel-audit:tests:tools"
export PYTHONDONTWRITEBYTECODE=1 PYTHONOPTIMIZE=0 OPENBLAS_NUM_THREADS=1 VECLIB_MAXIMUM_THREADS=2

build_surfaces() {
    if [ ! -f build/shared-v90/columns/w20.gbc ]; then
        "$H/columns/run.sh" build
    fi
    "$P" "$M/build91.py"
}
check_surfaces() {
    "$P" "$M/check91.py"
    "$P" "$M/check91.py" build/shared-v90/surfaces/stream4.gbc
}
case "${1:-build}" in
    build) build_surfaces ;;
    check) check_surfaces ;;
    compare) "$P" "$M/bench91.py" ;;
    pool) "$P" "$M/pool91.py" && "$P" "$M/ablate91.py" ;;
    report) "$P" "$M/bench91.py" summary ;;
    video) "$P" "$M/bench91.py" motion video ;;
    all)
        build_surfaces
        check_surfaces
        "$P" "$M/bench91.py"
        "$P" "$M/pool91.py"
        "$P" "$M/ablate91.py"
        if command -v ffmpeg >/dev/null 2>&1; then
            "$P" "$M/bench91.py" motion video
        fi
        ;;
    *) echo "Use build, check, compare, pool, report, video or all." >&2; exit 2 ;;
esac
