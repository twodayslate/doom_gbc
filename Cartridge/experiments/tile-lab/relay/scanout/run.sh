#!/bin/sh
# Compare the display schedules against the linked v113 cartridge.
set -eu
cd "$(dirname "$0")/../../../.."
E=experiments/tile-lab
H=$E/relay
B=$H/scanout
P="${PYTHON:-python3}"
export PYTHONPATH="$B:$H/jambs:$H/terraces:$H/overlap:$H/slopes:$H/flight:$H/shore:$H/endpoints:$H/blank:$H/steps:$H/facets:$H/project:$H/reuse:$H/objects:$H/walls:$H/crossings:$H/frames:$H/rays:$H/spans:$H/writer:$H/raster:$H/posts:$H/edges:$H/surfaces:$H/columns:$H/grid:$H/single:$H:$E/wide:$E/finish:$E/lanes:$E/stability:$E/sections:$E/four:$E/mapping:${E}:experiments/pixel-audit:tests:tools"
export PYTHONDONTWRITEBYTECODE=1 PYTHONOPTIMIZE=0 OPENBLAS_NUM_THREADS=1 VECLIB_MAXIMUM_THREADS=2

build_scanout() {
    if [ ! -f build/shared-v90/jambs/both.gbc ]; then
        "$H/jambs/run.sh" build
    fi
    "$P" "$B/build114.py"
}

old=build/shared-v90/jambs/both.gbc
out=build/shared-v90/scanout
extra() {
    case "$1" in
        simulation) "$P" "$H/facets/costflight104.py" "$old" "$out/both.gbc" ;;
        slack) "$P" "$H/blank/slack106.py" "$old" "$out/both.gbc" "$out/slack.csv" ;;
        windows) "$P" "$B/verify114.py" ;;
        trials|checkpoints|polls|refine) "$P" "$B/trials114.py" "$1" ;;
        actorcalls) "$P" "$B/actors114.py" ;;
        angles) "$P" "$B/angles114.py" ;;
        decisions|boundary) "$P" "$B/verify114.py" "$1" ;;
        *) "$P" "$H/steps/verify${1}105.py" "$old" "$out/both.gbc" "$out/$1-checks.csv" ;;
    esac
}
case "${1:-build}" in
    build) build_scanout ;;
    simulation|slack|windows|trials|checkpoints|polls|refine|actorcalls|angles|decisions|boundary|walk|window|foot|actor|tree) extra "$1" ;;
    report) "$P" "$B/bench114.py" summary ;;
    all)
        build_scanout
        for t in walk foot actor tree window slack simulation windows decisions boundary actorcalls trials checkpoints polls refine angles; do
            extra "$t"
        done
        for task in shorecheck resume flightcheck wallcheck writercheck crossings thinkcheck objectcheck frames queuecheck inputscheck starts records verify check live stages profile components headings compare; do
            "$P" "$B/bench114.py" "$task"
        done
        if command -v ffmpeg >/dev/null 2>&1; then
            "$P" "$B/bench114.py" video
        fi
        ;;
    *) "$P" "$B/bench114.py" "$@" ;;
esac
