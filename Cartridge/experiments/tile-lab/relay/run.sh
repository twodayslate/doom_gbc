#!/bin/sh
# Keep postlinked cartridges and locally licensed reference material out of Git.
set -eu
cd "$(dirname "$0")/../../.."
E=experiments/tile-lab
H=$E/relay
P="${PYTHON:-python3}"
export PYTHONPATH="$H:$E/wide:$E/finish:$E/lanes:$E/stability:$E/sections:$E/four:$E/mapping:$E:experiments/pixel-audit:tests:tools"
export PYTHONDONTWRITEBYTECODE=1 PYTHONOPTIMIZE=0 OPENBLAS_NUM_THREADS=1 VECLIB_MAXIMUM_THREADS=2

check_relay_builds() {
    "$P" "$H/check_relay.py"
    "$P" "$H/pair40.py"
    "$P" "$H/check_play.py"
}
compare_relay_builds() {
    "$P" "$H/bench_relay.py"
    "$P" "$H/variants.py"
    "$P" "$H/replay_relay.py"
}
case "${1:-build}" in
    build) "$P" "$H/compile_relay.py" ;;
    check) check_relay_builds ;;
    compare) compare_relay_builds ;;
    video) "$P" "$H/film_relay.py" ;;
    all)
        "$P" "$H/compile_relay.py"
        check_relay_builds
        compare_relay_builds
        if command -v ffmpeg >/dev/null 2>&1; then "$P" "$H/film_relay.py"; fi
        ;;
    *) echo "Use build, check, compare, video or all." >&2; exit 2 ;;
esac
