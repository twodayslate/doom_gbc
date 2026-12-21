"""Test source-plane backface rejection before endpoint projection.

Same supporting plane and conservative rejection as v52, reordered before
potentially expensive endpoint transforms/divisions. No production edits.
"""
from pathlib import Path
import hashlib
import json
import sys
ROOT=Path(__file__).resolve().parents[3]
sys.path[:0]=[str(Path(__file__).parent),str(ROOT/'experiments/optimization-lab')]
from native_variant import build
from measure_variant import run

OUT=ROOT/'build/optimization-lab/round3/front-cull'
BASE=ROOT/'build/optimization-lab/round2/retained-v52/source_bsp.c'
source=BASE.read_text()
old='''    read_vertex(SEG->a,A);
    read_vertex(SEG->b,B);
    if (A->z<=0 && B->z<=0) return 0;
'''
assert source.count(old)==1
source=source.replace(old,'')
marker='    if (S->plane<=0) return 0;\n'
assert source.count(marker)==1
source=source.replace(marker,marker+old)
OUT.mkdir(parents=True,exist_ok=True)
path=OUT/'source.c';path.write_text(source)
(OUT/'candidate.json').write_text(json.dumps(dict(method=__doc__,baseline_source_sha256=hashlib.sha256(BASE.read_bytes()).hexdigest(),source_sha256=hashlib.sha256(source.encode()).hexdigest()),indent=2)+'\n')
rom=build(path,OUT/'linked')
run(rom,OUT/'measure',draws=5)
