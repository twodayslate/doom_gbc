#!/bin/sh
# Compare the renderer changes against the linked v102 cartridge.
set -eu
cd "$(dirname "$0")/../../../.."
E=experiments/tile-lab
H=$E/relay
B=$H/project
P="${PYTHON:-python3}"
export PYTHONPATH="$B:$H/reuse:$H/objects:$H/walls:$H/crossings:$H/frames:$H/rays:$H/spans:$H/writer:$H/raster:$H/posts:$H/edges:$H/surfaces:$H/columns:$H/grid:$H/single:$H:$E/wide:$E/finish:$E/lanes:$E/stability:$E/sections:$E/four:$E/mapping:${E}:experiments/pixel-audit:tests:tools"
export PYTHONDONTWRITEBYTECODE=1 PYTHONOPTIMIZE=0 OPENBLAS_NUM_THREADS=1 VECLIB_MAXIMUM_THREADS=2

build_projection() {
    if [ ! -f build/shared-v90/reuse/both.gbc ]; then
        "$H/reuse/run.sh" build
    fi
    "$P" "$B/build103.py"
}

case "${1:-build}" in
    build) build_projection ;;
    trials) "$P" "$B/trials103.py" ;;
    uppercheck) "$P" "$B/verifyupper103.py" ;;
    repeat) "$P" "$B/repeat103.py" ;;
    report) "$P" "$B/bench103.py" summary ;;
    all)
        build_projection
        "$P" "$B/repeat103.py"
        "$P" "$B/verifyupper103.py"
        "$P" "$B/trials103.py"
        for task in wallcheck writercheck crossings thinkcheck objectcheck frames queuecheck inputscheck starts records verify check live stages profile components headings compare; do
            "$P" "$B/bench103.py" "$task"
        done
        if command -v ffmpeg >/dev/null 2>&1; then
            "$P" "$B/bench103.py" video
        fi
        ;;
    *) "$P" "$B/bench103.py" "$@" ;;
esac
