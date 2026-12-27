#!/bin/sh
# Compare the display timing trials against the linked v110 cartridge.
set -eu
cd "$(dirname "$0")/../../../.."
E=experiments/tile-lab
H=$E/relay
B=$H/overlap
P="${PYTHON:-python3}"
export PYTHONPATH="$B:$H/slopes:$H/flight:$H/shore:$H/endpoints:$H/blank:$H/steps:$H/facets:$H/project:$H/reuse:$H/objects:$H/walls:$H/crossings:$H/frames:$H/rays:$H/spans:$H/writer:$H/raster:$H/posts:$H/edges:$H/surfaces:$H/columns:$H/grid:$H/single:$H:$E/wide:$E/finish:$E/lanes:$E/stability:$E/sections:$E/four:$E/mapping:${E}:experiments/pixel-audit:tests:tools"
export PYTHONDONTWRITEBYTECODE=1 PYTHONOPTIMIZE=0 OPENBLAS_NUM_THREADS=1 VECLIB_MAXIMUM_THREADS=2

build_overlap() {
    if [ ! -f build/shared-v90/slopes/both.gbc ]; then
        "$H/slopes/run.sh" build
    fi
    "$P" "$B/build111.py"
}

old=build/shared-v90/slopes/both.gbc
out=build/shared-v90/overlap
extra() {
    case "$1" in
        simulation) "$P" "$H/facets/costflight104.py" "$old" "$out/both.gbc" ;;
        slack) "$P" "$H/blank/slack106.py" "$old" "$out/both.gbc" "$out/slack.csv" ;;
        windows) "$P" "$B/verify111.py" ;;
        trials) "$P" "$B/trials111.py" ;;
        *) "$P" "$H/steps/verify${1}105.py" "$old" "$out/both.gbc" "$out/$1-checks.csv" ;;
    esac
}
case "${1:-build}" in
    build) build_overlap ;;
    simulation|slack|windows|trials|walk|window|foot|actor|tree) extra "$1" ;;
    report) "$P" "$B/bench111.py" summary ;;
    all)
        build_overlap
        for t in walk foot actor tree window slack simulation windows trials; do
            extra "$t"
        done
        for task in shorecheck resume flightcheck wallcheck writercheck crossings thinkcheck objectcheck frames queuecheck inputscheck starts records verify check live stages profile components headings compare; do
            "$P" "$B/bench111.py" "$task"
        done
        if command -v ffmpeg >/dev/null 2>&1; then
            "$P" "$B/bench111.py" video
        fi
        ;;
    *) "$P" "$B/bench111.py" "$@" ;;
esac
