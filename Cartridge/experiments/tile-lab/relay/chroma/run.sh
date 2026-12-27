#!/bin/sh
# Native geometry and lighting experiments.
set -eu
cd "$(dirname "$0")/../../../.."
E=experiments/tile-lab
H=$E/relay
B=$H/chroma
P="${PYTHON:-python3}"
export PYTHONPATH="$B:$H/panels:$H/scanout:$H/jambs:$H/terraces:$H/overlap:$H/slopes:$H/flight:$H/shore:$H/endpoints:$H/blank:$H/steps:$H/facets:$H/project:$H/reuse:$H/objects:$H/walls:$H/crossings:$H/frames:$H/rays:$H/spans:$H/writer:$H/raster:$H/posts:$H/edges:$H/surfaces:$H/columns:$H/grid:$H/single:$H:$E/wide:$E/finish:$E/lanes:$E/stability:$E/sections:$E/four:$E/mapping:${E}:experiments/pixel-audit:tests:tools"
export PYTHONDONTWRITEBYTECODE=1 PYTHONOPTIMIZE=0 OPENBLAS_NUM_THREADS=1 VECLIB_MAXIMUM_THREADS=2
old=build/shared-v90/panels/both.gbc
out=build/shared-v90/chroma
case "${1:-build}" in
    build)
        if [ ! -f "$old" ]; then "$H/panels/run.sh" build; fi
        "$P" "$B/build116.py" ;;
    schedules) "$P" "$B/trials116.py" ;;
    isolate) "$P" "$B/isolate116.py" ;;
    pack) "$P" "$B/pack116.py" "$old" "$out/pack.gbc" ;;
    report) "$P" "$B/bench116.py" summary ;;
    all)
        "$B/run.sh" build
        for task in schedules isolate pack verify check parity scores replay time controls frames queuecheck headings inputscheck starts profile records stages live flightcheck resume wallcheck writercheck components crossings thinkcheck objectcheck shorecheck report; do
            "$B/run.sh" "$task"
        done
        if command -v ffmpeg >/dev/null 2>&1; then "$B/run.sh" video; fi ;;
    *) "$P" "$B/bench116.py" "$@" ;;
esac
