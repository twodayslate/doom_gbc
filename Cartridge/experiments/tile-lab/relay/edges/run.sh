#!/bin/sh
# Requires the locally generated surface cartridge and local map assets.
set -eu
cd "$(dirname "$0")/../../../.."
E=experiments/tile-lab
H=$E/relay
X=$H/edges
P="${PYTHON:-python3}"
export PYTHONPATH="$X:$H/surfaces:$H/columns:$H/grid:$H/single:$H:$E/wide:$E/finish:$E/lanes:$E/stability:$E/sections:$E/four:$E/mapping:$E:experiments/pixel-audit:tests:tools"
export PYTHONDONTWRITEBYTECODE=1 PYTHONOPTIMIZE=0 OPENBLAS_NUM_THREADS=1 VECLIB_MAXIMUM_THREADS=2

build_edges() {
    if [ ! -f build/shared-v90/surfaces/both.gbc ]; then
        "$H/surfaces/run.sh" build
    fi
    "$P" "$X/build92.py"
}
check_edges() {
    "$P" "$X/verify_rises92.py"
    "$P" "$X/verify_relief92.py"
    "$P" "$X/check92.py"
    for variant in risers contours; do
        "$P" "$X/check92.py" "build/shared-v90/edges/$variant.gbc"
    done
}
case "${1:-build}" in
    build) build_edges ;;
    check) check_edges ;;
    compare) "$P" "$X/bench92.py" ;;
    components) "$P" "$X/speed92.py" ;;
    report) "$P" "$X/bench92.py" summary ;;
    video) "$P" "$X/bench92.py" motion video ;;
    all)
        build_edges
        check_edges
        "$P" "$X/bench92.py"
        "$P" "$X/speed92.py"
        if command -v ffmpeg >/dev/null 2>&1; then
            "$P" "$X/bench92.py" motion video
        fi
        ;;
    *) echo "Use build, check, compare, components, report, video or all." >&2; exit 2 ;;
esac
