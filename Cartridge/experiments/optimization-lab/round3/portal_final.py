"""One exact combined portal follow-up, authenticated v54 allocation only.

Combines the no-cache pending-cell coalescing/FIFO/task-window candidate
with the independently tested exact source-local Q256 math, short depth
divider, and mechanically matching lazy endpoint projection. No new mesh,
geometry approximation, source-seeder edit or production edit is made.
"""
from pathlib import Path
import hashlib,importlib.util,json
ROOT=Path(__file__).resolve().parents[3];HERE=Path(__file__).parent
spec=importlib.util.spec_from_file_location('portal_final_linker',HERE/'native_variant.py');link=importlib.util.module_from_spec(spec);spec.loader.exec_module(link)

def vertex_function(text):
    a=text.index('static void read_vertex(');b=text.index('#include "source_projection.inc"',a)
    return text[a:b]

def main():
    parent=ROOT/'build/optimization-lab/round3/portal';base=parent/'cull-share-coalesce-fifo-window-prune/source.c';source=base.read_text();math=(HERE/'edge_q256.inc').read_text();divider=(ROOT/'build/optimization-lab/round3/depth-divide8/helper.inc').read_text();lazy=(ROOT/'build/optimization-lab/round3/edge-lazy-q256/source.c').read_text();v52=(ROOT/'build/optimization-lab/round2/retained-v52/source_bsp.c').read_text()
    assert vertex_function(source)==vertex_function(v52),'Source endpoint function changed unexpectedly; refuse a nonmechanical transplant.'
    assert hashlib.sha256(math.encode()).hexdigest()=='c47cc3e5dda020c4893477182e2e6f3ba2248f07b57fb3b68ac33826fa0f65fc'
    assert source.count('#include "source_math.inc"')==1
    source=source.replace('#include "source_math.inc"',math)
    source=source.replace(vertex_function(source),vertex_function(lazy))
    begin=source.index('static uint16_t source_ray_depth(void)');end=source.index('static void source_paint_opaque',begin)
    body=source[begin:end];assert body.count('call _shore_divide')==1;body=body.replace('call _shore_divide','call _source_divide8');source=source[:begin]+divider+'\n'+body+source[end:]
    out=parent/'combined-exact';out.mkdir(exist_ok=True);path=out/'source.c';path.write_text(source)
    report={'method':__doc__,'base_source_sha256':hashlib.sha256(base.read_bytes()).hexdigest(),'source_sha256':hashlib.sha256(source.encode()).hexdigest(),'q256_sha256':hashlib.sha256(math.encode()).hexdigest(),'short_divider_sha256':hashlib.sha256(divider.encode()).hexdigest(),'lazy_source_sha256':hashlib.sha256(lazy.encode()).hexdigest(),'mechanical_endpoint_transplant':True,'metadata_unchanged':True,'source_seeder_unchanged':True};(out/'candidate.json').write_text(json.dumps(report,indent=2)+'\n')
    link.BASE=ROOT/'build/doom-portal-experiment-v54.gbc';link.BASE_SHA='2d4dfff3cf2c66ce10a859f074786237ed94cb1f98fccbc9d10a587fa51fb2c7';link.SLOTS={'source_bsp':(1,0x4e03,0x7ccb),'source_seed':link.SLOTS['source_seed']}
    rom=link.build(path,out/'linked');raw=rom.read_bytes();original=link.BASE.read_bytes();assert all(raw[b*16384:(b+1)*16384]==original[b*16384:(b+1)*16384]for b in[462,498]);report['rom_sha256']=hashlib.sha256(raw).hexdigest();(out/'candidate.json').write_text(json.dumps(report,indent=2)+'\n');print(json.dumps(report,indent=2))
if __name__=='__main__':main()
