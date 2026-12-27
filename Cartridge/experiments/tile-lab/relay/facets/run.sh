#!/bin/sh
# Compare the renderer changes against the linked v103 cartridge.
set -eu
cd "$(dirname "$0")/../../../.."
E=experiments/tile-lab
H=$E/relay
B=$H/facets
P="${PYTHON:-python3}"
export PYTHONPATH="$B:$H/project:$H/reuse:$H/objects:$H/walls:$H/crossings:$H/frames:$H/rays:$H/spans:$H/writer:$H/raster:$H/posts:$H/edges:$H/surfaces:$H/columns:$H/grid:$H/single:$H:$E/wide:$E/finish:$E/lanes:$E/stability:$E/sections:$E/four:$E/mapping:${E}:experiments/pixel-audit:tests:tools"
export PYTHONDONTWRITEBYTECODE=1 PYTHONOPTIMIZE=0 OPENBLAS_NUM_THREADS=1 VECLIB_MAXIMUM_THREADS=2

build_facets() {
    if [ ! -f build/shared-v90/project/both.gbc ]; then
        "$H/project/run.sh" build
    fi
    "$P" "$B/build104.py"
}

case "${1:-build}" in
    build) build_facets ;;
    simulation) "$P" "$B/costflight104.py" build/shared-v90/project/both.gbc build/shared-v90/facets/both.gbc ;;
    walls) "$P" "$B/cost104.py" ;;
    trials) "$P" "$B/trials104.py" ;;
    paintcheck) "$P" "$B/paint104.py" ;;
    report) "$P" "$B/bench104.py" summary ;;
    all)
        build_facets
        "$P" "$B/cost104.py"
        "$P" "$B/trials104.py"
        "$P" "$B/paint104.py"
        "$P" "$B/costflight104.py" build/shared-v90/project/both.gbc build/shared-v90/facets/both.gbc
        for task in flightcheck wallcheck writercheck crossings thinkcheck objectcheck frames queuecheck inputscheck starts records verify check live stages profile components headings compare; do
            "$P" "$B/bench104.py" "$task"
        done
        if command -v ffmpeg >/dev/null 2>&1; then
            "$P" "$B/bench104.py" video
        fi
        ;;
    *) "$P" "$B/bench104.py" "$@" ;;
esac
