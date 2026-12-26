#!/bin/sh
# The linked game, reference captures, ROMs and recordings stay local.
set -eu
cd "$(dirname "$0")/../../../.."
E=experiments/tile-lab
H=$E/relay
A=$H/single
P="${PYTHON:-python3}"
export PYTHONPATH="$A:$H:$E/wide:$E/finish:$E/lanes:$E/stability:$E/sections:$E/four:$E/mapping:$E:experiments/pixel-audit:tests:tools"
export PYTHONDONTWRITEBYTECODE=1 PYTHONOPTIMIZE=0 OPENBLAS_NUM_THREADS=1 VECLIB_MAXIMUM_THREADS=2

reference_rom() {
    if [ ! -f build/shared-v90/relay/r20.gbc ]; then
        "$P" "$H/compile_relay.py" 20
    fi
}
check_single() {
    reference_rom
    "$P" "$A/cluster.py"
    "$P" "$A/check_writer.py"
    "$P" "$A/check_single.py"
}
compare_single() {
    reference_rom
    "$P" "$A/compare_single.py"
    "$P" "$A/replay_single.py"
}
case "${1:-build}" in
    build) "$P" "$A/build_single.py" ;;
    check) check_single ;;
    compare) compare_single ;;
    video) "$P" "$A/film_single.py" ;;
    all)
        "$P" "$A/build_single.py"
        check_single
        compare_single
        if command -v ffmpeg >/dev/null 2>&1; then "$P" "$A/film_single.py"; fi
        ;;
    *) echo "Use build, check, compare, video or all." >&2; exit 2 ;;
esac
