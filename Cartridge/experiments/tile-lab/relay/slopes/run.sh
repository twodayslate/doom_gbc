#!/bin/sh
# Compare the projection trials against the linked v109 cartridge.
set -eu
cd "$(dirname "$0")/../../../.."
E=experiments/tile-lab
H=$E/relay
B=$H/slopes
P="${PYTHON:-python3}"
export PYTHONPATH="$B:$H/flight:$H/shore:$H/endpoints:$H/blank:$H/steps:$H/facets:$H/project:$H/reuse:$H/objects:$H/walls:$H/crossings:$H/frames:$H/rays:$H/spans:$H/writer:$H/raster:$H/posts:$H/edges:$H/surfaces:$H/columns:$H/grid:$H/single:$H:$E/wide:$E/finish:$E/lanes:$E/stability:$E/sections:$E/four:$E/mapping:${E}:experiments/pixel-audit:tests:tools"
export PYTHONDONTWRITEBYTECODE=1 PYTHONOPTIMIZE=0 OPENBLAS_NUM_THREADS=1 VECLIB_MAXIMUM_THREADS=2

build_slopes() {
    if [ ! -f build/shared-v90/flight/both.gbc ]; then
        "$H/flight/run.sh" build
    fi
    "$P" "$B/build110.py"
}

old=build/shared-v90/flight/both.gbc
out=build/shared-v90/slopes
extra() {
    case "$1" in
        simulation) "$P" "$H/facets/costflight104.py" "$old" "$out/both.gbc" ;;
        slack) "$P" "$H/blank/slack106.py" "$old" "$out/both.gbc" "$out/slack.csv" ;;
        edges) "$P" "$B/verify110.py" ;;
        trials) "$P" "$B/trials110.py" ;;
        *) "$P" "$H/steps/verify${1}105.py" "$old" "$out/both.gbc" "$out/$1-checks.csv" ;;
    esac
}
case "${1:-build}" in
    build) build_slopes ;;
    simulation|slack|edges|trials|walk|window|foot|actor|tree) extra "$1" ;;
    report) "$P" "$B/bench110.py" summary ;;
    all)
        build_slopes
        for t in walk foot actor tree window slack simulation edges trials; do
            extra "$t"
        done
        for task in shorecheck resume flightcheck wallcheck writercheck crossings thinkcheck objectcheck frames queuecheck inputscheck starts records verify check live stages profile components headings compare; do
            "$P" "$B/bench110.py" "$task"
        done
        if command -v ffmpeg >/dev/null 2>&1; then
            "$P" "$B/bench110.py" video
        fi
        ;;
    *) "$P" "$B/bench110.py" "$@" ;;
esac
