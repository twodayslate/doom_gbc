#!/bin/sh
# Compare the renderer changes against the linked v104 cartridge.
set -eu
cd "$(dirname "$0")/../../../.."
E=experiments/tile-lab
H=$E/relay
B=$H/steps
P="${PYTHON:-python3}"
export PYTHONPATH="$B:$H/facets:$H/project:$H/reuse:$H/objects:$H/walls:$H/crossings:$H/frames:$H/rays:$H/spans:$H/writer:$H/raster:$H/posts:$H/edges:$H/surfaces:$H/columns:$H/grid:$H/single:$H:$E/wide:$E/finish:$E/lanes:$E/stability:$E/sections:$E/four:$E/mapping:${E}:experiments/pixel-audit:tests:tools"
export PYTHONDONTWRITEBYTECODE=1 PYTHONOPTIMIZE=0 OPENBLAS_NUM_THREADS=1 VECLIB_MAXIMUM_THREADS=2

build_steps() {
    if [ ! -f build/shared-v90/facets/both.gbc ]; then
        "$H/facets/run.sh" build
    fi
    "$P" "$B/build105.py"
}

old=build/shared-v90/facets/both.gbc
out=build/shared-v90/steps
extra() {
    case "$1" in
        simulation) "$P" "$H/facets/costflight104.py" "$old" "$out/both.gbc" ;;
        walking) "$P" "$B/cost105.py" ;;
        direct) "$P" "$B/verifywindow105.py" "$old" "$out/direct.gbc" "$out/direct-checks.csv" ;;
        trials) "$P" "$B/trials105.py" ;;
        *) "$P" "$B/verify${1}105.py" "$old" "$out/both.gbc" "$out/$1-checks.csv" ;;
    esac
}
case "${1:-build}" in
    build) build_steps ;;
    simulation|walking|trials|walk|direct|window|foot|actor|tree) extra "$1" ;;
    report) "$P" "$B/bench105.py" summary ;;
    all)
        build_steps
        for t in walk foot actor tree window direct walking simulation trials; do
            extra "$t"
        done
        for task in flightcheck wallcheck writercheck crossings thinkcheck objectcheck frames queuecheck inputscheck starts records verify check live stages profile components headings compare; do
            "$P" "$B/bench105.py" "$task"
        done
        if command -v ffmpeg >/dev/null 2>&1; then
            "$P" "$B/bench105.py" video
        fi
        ;;
    *) "$P" "$B/bench105.py" "$@" ;;
esac
