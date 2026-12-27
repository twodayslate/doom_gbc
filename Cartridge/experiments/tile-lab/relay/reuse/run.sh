#!/bin/sh
# Compare the renderer changes against the linked v101 cartridge.
set -eu
cd "$(dirname "$0")/../../../.."
E=experiments/tile-lab
H=$E/relay
B=$H/reuse
P="${PYTHON:-python3}"
export PYTHONPATH="$B:$H/objects:$H/walls:$H/crossings:$H/frames:$H/rays:$H/spans:$H/writer:$H/raster:$H/posts:$H/edges:$H/surfaces:$H/columns:$H/grid:$H/single:$H:$E/wide:$E/finish:$E/lanes:$E/stability:$E/sections:$E/four:$E/mapping:$E:experiments/pixel-audit:tests:tools"
export PYTHONDONTWRITEBYTECODE=1 PYTHONOPTIMIZE=0 OPENBLAS_NUM_THREADS=1 VECLIB_MAXIMUM_THREADS=2

build_reuse() {
    if [ ! -f build/shared-v90/objects/both.gbc ]; then
        "$H/objects/run.sh" build
    fi
    "$P" "$B/build102.py"
}

case "${1:-build}" in
    build) build_reuse ;;
    report) "$P" "$B/bench102.py" summary ;;
    packcheck) "$P" "$B/pack102.py" build/shared-v90/reuse/both.gbc ;;
    shorecheck) "$P" "$B/verifyshore102.py" ;;
    columns) "$P" "$B/columns102.py" ;;
    all)
        build_reuse
        for task in packcheck shorecheck columns; do
            "$B/run.sh" "$task"
        done
        for task in wallcheck writercheck crossings thinkcheck objectcheck frames queuecheck inputscheck starts records verify check live stages profile components headings compare; do
            "$P" "$B/bench102.py" "$task"
        done
        if command -v ffmpeg >/dev/null 2>&1; then
            "$P" "$B/bench102.py" video
        fi
        ;;
    *) "$P" "$B/bench102.py" "$@" ;;
esac
