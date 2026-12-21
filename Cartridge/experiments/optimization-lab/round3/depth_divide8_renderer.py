"""Full-renderer exact short-divider candidates in the official v54 allocation.

First reproduces the official v54 module byte for byte. The experimental BSP
candidate then reuses only that authenticated code extent; unused v54 metadata
is preserved. A retained candidate still requires its own official build.
"""
from pathlib import Path
import argparse, hashlib, importlib.util, json
ROOT=Path(__file__).resolve().parents[3]; HERE=Path(__file__).parent
spec=importlib.util.spec_from_file_location('divide8_authenticated_linker',HERE/'native_variant.py'); link=importlib.util.module_from_spec(spec);spec.loader.exec_module(link)
link.BASE=ROOT/'build/doom-portal-experiment-v54.gbc'
link.BASE_SHA='2d4dfff3cf2c66ce10a859f074786237ed94cb1f98fccbc9d10a587fa51fb2c7'
link.SLOTS={'source_bsp':(1,0x4e03,0x7ccb),'source_seed':link.SLOTS['source_seed']}
def main():
 p=argparse.ArgumentParser();p.add_argument('variant',choices=['identity','divide8','q256-divide8','q256-divide8-cull','lazy-q256-divide8-cull']);a=p.parse_args()
 out=ROOT/'build/optimization-lab/round3/depth-divide8-renderer'/a.variant;out.mkdir(parents=True,exist_ok=True)
 if a.variant=='identity':
  src=ROOT/'build/optimization-lab/round3/portal/official/source-candidate.c'
 else:
  src=ROOT/('build/optimization-lab/round3/edge-lazy-q256/source.c' if a.variant.startswith('lazy-') else 'build/optimization-lab/round3/edge-q256/source.c' if 'q256' in a.variant else 'build/optimization-lab/round2/retained-v52/source_bsp.c')
 source=src.read_text()
 if a.variant!='identity':
  helper=(ROOT/'build/optimization-lab/round3/depth-divide8/helper.inc').read_text()
  mark='#include "shore_divide.inc"\n';assert source.count(mark)==1;source=source.replace(mark,mark+helper)
  assert source.count('call _shore_divide')==1;source=source.replace('call _shore_divide','call _source_divide8')
  if a.variant.endswith('-cull') and not a.variant.startswith('lazy-'):
   old='    read_vertex(SEG->a,A);\n    read_vertex(SEG->b,B);\n    if (A->z<=0 && B->z<=0) return 0;\n';mark='    if (S->plane<=0) return 0;\n'
   assert source.count(old)==source.count(mark)==1;source=source.replace(old,'').replace(mark,mark+old)
 path=out/'source.c';path.write_text(source);rom=link.build(path,out/'linked')
 raw=rom.read_bytes();base=link.BASE.read_bytes()
 if a.variant=='identity':assert raw==base
 assert raw[462*16384:463*16384]==base[462*16384:463*16384]
 assert raw[498*16384:499*16384]==base[498*16384:499*16384]
 receipt=dict(variant=a.variant,source_sha256=hashlib.sha256(source.encode()).hexdigest(),rom_sha256=hashlib.sha256(raw).hexdigest(),official_v54_identity=a.variant=='identity',unused_metadata_preserved=True)
 (out/'candidate.json').write_text(json.dumps(receipt,indent=2)+'\n');print(json.dumps(receipt))
if __name__=='__main__':main()
