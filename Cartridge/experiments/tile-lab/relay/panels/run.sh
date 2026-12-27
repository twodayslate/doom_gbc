#!/bin/sh
# Compare the map and collision routines against the linked v114 cartridge.
set -eu
cd "$(dirname "$0")/../../../.."
E=experiments/tile-lab
H=$E/relay
B=$H/panels
P="${PYTHON:-python3}"
export PYTHONPATH="$B:$H/scanout:$H/jambs:$H/terraces:$H/overlap:$H/slopes:$H/flight:$H/shore:$H/endpoints:$H/blank:$H/steps:$H/facets:$H/project:$H/reuse:$H/objects:$H/walls:$H/crossings:$H/frames:$H/rays:$H/spans:$H/writer:$H/raster:$H/posts:$H/edges:$H/surfaces:$H/columns:$H/grid:$H/single:$H:$E/wide:$E/finish:$E/lanes:$E/stability:$E/sections:$E/four:$E/mapping:${E}:experiments/pixel-audit:tests:tools"
export PYTHONDONTWRITEBYTECODE=1 PYTHONOPTIMIZE=0 OPENBLAS_NUM_THREADS=1 VECLIB_MAXIMUM_THREADS=2

build_panels() {
    if [ ! -f build/shared-v90/scanout/both.gbc ]; then
        "$H/scanout/run.sh" build
    fi
    "$P" "$B/build115.py"
}

old=build/shared-v90/scanout/both.gbc
out=build/shared-v90/panels
extra() {
    case "$1" in
        simulation) "$P" "$H/facets/costflight104.py" "$old" "$out/both.gbc" ;;
        slack) "$P" "$H/blank/slack106.py" "$old" "$out/both.gbc" "$out/slack.csv" ;;
        windows) "$P" "$B/verify115.py" ;;
        trials|schedules|admission|refine|secondary) "$P" "$B/trials115.py" "$1" ;;
        direct)
            "$P" "$B/trials115.py" direct
            "$P" "$H/steps/verifywindow105.py" "$old" "$out/direct.gbc" "$out/direct-checks.csv" ;;
        paired) "$P" "$B/starts115.py" ;;
        diagonal) "$P" "$B/verifydiagonal115.py" "$old" "$out/both.gbc" "$out/diagonal-checks.csv" ;;
        edges) "$P" "$B/verifyrows115.py" ;;
        angles|stress|trace) "$P" "$B/verify115.py" "$1" ;;
        *) "$P" "$H/steps/verify${1}105.py" "$old" "$out/both.gbc" "$out/$1-checks.csv" ;;
    esac
}
case "${1:-build}" in
    build) build_panels ;;
    simulation|slack|windows|trials|schedules|admission|refine|secondary|direct|paired|diagonal|edges|angles|stress|trace|walk|window|foot|actor|tree) extra "$1" ;;
    report) "$P" "$B/bench115.py" summary ;;
    all)
        build_panels
        for t in walk foot actor tree window slack simulation windows paired diagonal edges stress trace direct trials schedules admission refine secondary angles; do
            extra "$t"
        done
        for task in shorecheck resume flightcheck wallcheck writercheck crossings thinkcheck objectcheck frames queuecheck inputscheck starts records verify check live stages profile components headings compare; do
            "$P" "$B/bench115.py" "$task"
        done
        if command -v ffmpeg >/dev/null 2>&1; then
            "$P" "$B/bench115.py" video
        fi
        ;;
    *) "$P" "$B/bench115.py" "$@" ;;
esac
