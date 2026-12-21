"""Source-local lazy endpoint projection, original directed spans preserved."""
from pathlib import Path
import hashlib
import json
import sys

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(Path(__file__).parent))
from edge_q256_compact import axes, front
from native_variant import build

BASE = ROOT/'build/optimization-lab/round2/retained-v52/source_bsp.c'
OLD = '''    if (out->z>0) {
        int32_t n=scale32(out->l,80);
        int32_t q=divide(n,out->z);
        if (n>0 && *(int32_t *)0xaf28u) ++q;
        q+=80;
        out->screen=q< -64 ? -64 : q>224 ? 224 : (int16_t)q;
    } else out->screen=0;'''
NEW = '''    if (out->z>0) {
        if (out->l<= -out->z) out->screen=-64;
        else if (out->l>=out->z) out->screen=224;
        else {
            int32_t n=scale32(out->l,80);
            int16_t q=(int16_t)divide(n,out->z);
            if (!(*(uint8_t *)0xaf23u&128u) && *(int32_t *)0xaf28u) ++q;
            out->screen=q+80;
        }
    } else out->screen=0;'''


def main():
    source = BASE.read_text()
    assert source.count(OLD) == 1
    source = source.replace(OLD, NEW)
    for name, text in [('edge-lazy', source), ('edge-lazy-front', front(source)), ('edge-lazy-axis', axes(source))]:
        out = ROOT/'build/optimization-lab/round3'/name
        out.mkdir(parents=True, exist_ok=True)
        path = out/'source.c'
        path.write_text(text)
        (out/'candidate.json').write_text(json.dumps(dict(method=__doc__, baseline_source_sha256=hashlib.sha256(BASE.read_bytes()).hexdigest(), source_sha256=hashlib.sha256(text.encode()).hexdigest(), front_plane_reorder=name.endswith('-front')), indent=2)+'\n')
        try:
            build(path, out/'linked')
        except AssertionError as error:
            assert (out/'linked/capacity-failure.json').exists()
            print(name, error, flush=True)


if __name__ == '__main__':
    main()
