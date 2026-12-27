#!/bin/sh
# Compare the terminal surface trials against the linked v112 cartridge.
set -eu
cd "$(dirname "$0")/../../../.."
E=experiments/tile-lab
H=$E/relay
B=$H/jambs
P="${PYTHON:-python3}"
export PYTHONPATH="$B:$H/terraces:$H/overlap:$H/slopes:$H/flight:$H/shore:$H/endpoints:$H/blank:$H/steps:$H/facets:$H/project:$H/reuse:$H/objects:$H/walls:$H/crossings:$H/frames:$H/rays:$H/spans:$H/writer:$H/raster:$H/posts:$H/edges:$H/surfaces:$H/columns:$H/grid:$H/single:$H:$E/wide:$E/finish:$E/lanes:$E/stability:$E/sections:$E/four:$E/mapping:${E}:experiments/pixel-audit:tests:tools"
export PYTHONDONTWRITEBYTECODE=1 PYTHONOPTIMIZE=0 OPENBLAS_NUM_THREADS=1 VECLIB_MAXIMUM_THREADS=2

build_jambs() {
    if [ ! -f build/shared-v90/terraces/both.gbc ]; then
        "$H/terraces/run.sh" build
    fi
    "$P" "$B/build113.py"
}

old=build/shared-v90/terraces/both.gbc
out=build/shared-v90/jambs
extra() {
    case "$1" in
        simulation) "$P" "$H/facets/costflight104.py" "$old" "$out/both.gbc" ;;
        slack) "$P" "$H/blank/slack106.py" "$old" "$out/both.gbc" "$out/slack.csv" ;;
        windows) "$P" "$B/verify113.py" ;;
        trials) "$P" "$B/trials113.py" ;;
        moving) "$P" "$B/moving113.py" ;;
        walltimes) "$P" "$B/cost113.py" ;;
        vblank) "$P" "$B/vblank113.py" ;;
        tune) "$P" "$B/tune113.py" ;;
        play) "$P" "$B/play113.py" ;;
        *) "$P" "$H/steps/verify${1}105.py" "$old" "$out/both.gbc" "$out/$1-checks.csv" ;;
    esac
}
case "${1:-build}" in
    build) build_jambs ;;
    simulation|slack|windows|trials|moving|walltimes|vblank|tune|play|walk|window|foot|actor|tree) extra "$1" ;;
    report) "$P" "$B/bench113.py" summary ;;
    all)
        build_jambs
        for t in walk foot actor tree window slack simulation windows moving walltimes vblank trials tune play; do
            extra "$t"
        done
        for task in shorecheck resume flightcheck wallcheck writercheck crossings thinkcheck objectcheck frames queuecheck inputscheck starts records verify check live stages profile components headings compare; do
            "$P" "$B/bench113.py" "$task"
        done
        if command -v ffmpeg >/dev/null 2>&1; then
            "$P" "$B/bench113.py" video
        fi
        ;;
    *) "$P" "$B/bench113.py" "$@" ;;
esac
