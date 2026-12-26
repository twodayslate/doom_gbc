#!/bin/sh
# Use the same local assets, toolchain and source cartridge as relay/edges.
set -eu
cd "$(dirname "$0")/../../../.."
E=experiments/tile-lab
H=$E/relay
X=$H/edges
Z=$H/posts
B=build/shared-v90/posts
P="${PYTHON:-python3}"
export PYTHONPATH="$Z:$X:$H/surfaces:$H/columns:$H/grid:$H/single:$H:$E/wide:$E/finish:$E/lanes:$E/stability:$E/sections:$E/four:$E/mapping:$E:experiments/pixel-audit:tests:tools"
export PYTHONDONTWRITEBYTECODE=1 PYTHONOPTIMIZE=0 OPENBLAS_NUM_THREADS=1 VECLIB_MAXIMUM_THREADS=2

build_posts() {
    if [ ! -f build/shared-v90/edges/both.gbc ]; then
        "$X/run.sh" build
    fi
    "$P" "$Z/build93.py"
}

check_posts() {
    "$P" "$X/check92.py" "$B/both.gbc"
    "$P" "$Z/check93.py"
    "$P" "$Z/check93.py" --sweep
}

case "${1:-build}" in
    build) build_posts ;;
    check) check_posts ;;
    profile) "$P" "$Z/profile93.py" ;;
    compare) "$P" "$Z/bench93.py" ;;
    components) "$P" "$Z/components93.py" ;;
    headings) "$P" "$Z/headings93.py" ;;
    report) "$P" "$Z/bench93.py" summary ;;
    video) "$P" "$Z/bench93.py" motion video ;;
    all)
        build_posts
        check_posts
        "$P" "$Z/profile93.py"
        "$P" "$Z/components93.py"
        "$P" "$Z/headings93.py"
        "$P" "$Z/bench93.py"
        if command -v ffmpeg >/dev/null 2>&1; then
            "$P" "$Z/bench93.py" motion video
        fi
        ;;
    *) echo "Use build, check, profile, compare, components, headings, report, video or all." >&2; exit 2 ;;
esac
