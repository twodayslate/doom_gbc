"""Combine exact Q256 arithmetic with separately measured generic compactions.

The four axis-normal table values directly encode the former ternaries.
The front-plane reorder is root's separately validated conservative cull.
Both transformations remain independent of map contents or object identity.
"""
from pathlib import Path
import hashlib
import json
import sys

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(Path(__file__).parent))
from native_variant import build

OLD = '''        S->nx=SEG->normal==0u ? -1 : SEG->normal==3u ? 1 : 0;
        S->ny=SEG->normal==1u ? 1 : SEG->normal==2u ? -1 : 0;'''
NEW = '''        S->nx=source_axis_nx[SEG->normal];
        S->ny=source_axis_ny[SEG->normal];'''
TABLES = '''static const int8_t source_axis_nx[4]={-1,0,0,1};
static const int8_t source_axis_ny[4]={0,1,-1,0};
'''
VERTICES = '''    read_vertex(SEG->a,A);
    read_vertex(SEG->b,B);
    if (A->z<=0 && B->z<=0) return 0;
'''


def axes(source):
    assert source.count(OLD) == 1
    assert source.count('static uint8_t project_segment(void) {') == 1
    return source.replace(OLD, NEW).replace('static uint8_t project_segment(void) {', TABLES+'static uint8_t project_segment(void) {')


def front(source):
    assert source.count(VERTICES) == 1
    marker = '    if (S->plane<=0) return 0;\n'
    assert source.count(marker) == 1
    return source.replace(VERTICES, '').replace(marker, marker+VERTICES)


def attempt(name, base, source):
    out = ROOT/'build/optimization-lab/round3'/name
    out.mkdir(parents=True, exist_ok=True)
    path = out/'source.c'
    path.write_text(source)
    (out/'candidate.json').write_text(json.dumps(dict(method=__doc__, input_source=str(base), input_sha256=hashlib.sha256(base.read_bytes()).hexdigest(), source_sha256=hashlib.sha256(source.encode()).hexdigest()), indent=2)+'\n')
    try:
        build(path, out/'linked')
    except AssertionError as error:
        assert (out/'linked/capacity-failure.json').exists()
        print(name, error, flush=True)


if __name__ == '__main__':
    frozen = ROOT/'build/optimization-lab/round2/retained-v52/source_bsp.c'
    q256 = ROOT/'build/optimization-lab/round3/edge-q256/source.c'
    attempt('edge-axis-tables', frozen, axes(frozen.read_text()))
    attempt('edge-q256-compact', q256, front(axes(q256.read_text())))
