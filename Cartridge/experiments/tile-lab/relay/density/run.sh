#!/bin/sh
set -eu
cd "$(dirname "$0")/../../../.."
E=experiments/tile-lab
H=$E/relay
B=$H/density
P="${PYTHON:-python3}"
export PYTHONPATH="$B:$H/widths:$H/chroma:$H/panels:$H/scanout:$H/jambs:$H/terraces:$H/overlap:$H/slopes:$H/flight:$H/shore:$H/endpoints:$H/blank:$H/steps:$H/facets:$H/project:$H/reuse:$H/objects:$H/walls:$H/crossings:$H/frames:$H/rays:$H/spans:$H/writer:$H/raster:$H/posts:$H/edges:$H/surfaces:$H/columns:$H/grid:$H/single:$H:$E/wide:$E/finish:$E/lanes:$E/stability:$E/sections:$E/four:$E/mapping:${E}:experiments/pixel-audit:tests:tools"
export PYTHONDONTWRITEBYTECODE=1 PYTHONOPTIMIZE=0 OPENBLAS_NUM_THREADS=1 VECLIB_MAXIMUM_THREADS=2
case "${1:-build}" in
 build)
   if [ ! -f build/shared-v90/widths/split40.gbc ];then "$H/widths/run.sh" build;fi
   "$P" "$B/build118.py" ;;
 check) "$P" "$B/check118.py" ;;
 geometry) "$P" "$B/geometry118.py" ;;
 all)
   for t in build check geometry scores time controls report; do "$B/run.sh" "$t"; done
   if command -v ffmpeg >/dev/null 2>&1; then "$B/run.sh" video; fi ;;
 *) "$P" "$B/bench118.py" "$@" ;;
esac
