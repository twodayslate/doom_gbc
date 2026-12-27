#!/bin/sh
set -eu
cd "$(dirname "$0")/../../../.."
E=experiments/tile-lab
H=$E/relay
B=$H/bake124
P="${PYTHON:-python3}"
export PYTHONPATH="$B:$H/finish123:$H/relief:$H/apertures:$H/shutters:$H/doors:$H/density:$H/widths:$H/chroma:$H/panels:$H/scanout:$H/jambs:$H/terraces:$H/overlap:$H/slopes:$H/flight:$H/shore:$H/endpoints:$H/blank:$H/steps:$H/facets:$H/project:$H/reuse:$H/objects:$H/walls:$H/crossings:$H/frames:$H/rays:$H/spans:$H/writer:$H/raster:$H/posts:$H/edges:$H/surfaces:$H/columns:$H/grid:$H/single:$H:$E/wide:$E/finish:$E/lanes:$E/stability:$E/sections:$E/four:$E/mapping:${E}:experiments/pixel-audit:tests:tools"
export PYTHONDONTWRITEBYTECODE=1 PYTHONOPTIMIZE=0 OPENBLAS_NUM_THREADS=1 VECLIB_MAXIMUM_THREADS=2
case "${1:-build}" in
 build)
   if [ ! -f build/shared-v90/finish123/finish123.gbc ] || [ ! -f build/shared-v90/finish123/maps160.npy ]; then "$H/finish123/run.sh" build; fi
   if [ "$#" -gt 0 ]; then shift; fi
   "$P" "$B/build124.py" "$@" ;;
 check) shift; "$P" "$B/check124.py" "$@" ;;
 all)
   for t in build check before after report door-trials variants; do "$B/run.sh" "$t"; done ;;
 *) "$P" "$B/bench124.py" "$@" ;;
esac
