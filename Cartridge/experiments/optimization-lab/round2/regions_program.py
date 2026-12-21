"""Partially evaluate PVS-pruned BSP ordering into compact per-camera-leaf programs.

Compile constant-order branches away, retain original side tests only for
planes that cross the entire camera region. This avoids flat-list expansion.
Program bytes0..236 draw original leaf; 255,node,lenA_u16,lenB_u16 introduces
original child0/child1 programs. Boundary side ties retain original R_PointOnSide.
"""
from pathlib import Path
from fractions import Fraction
import collections,json,struct,sys,time
ROOT=Path(__file__).resolve().parents[3];sys.path.insert(0,str(ROOT/'experiments/optimization-lab'));sys.path.insert(0,str(Path(__file__).parent))
from visibility import Experiment,dot_plane
from regions_compile import restrict_leaf
OUT=ROOT/'build/optimization-lab/round2/regions-program'

def compile_program(e,rows,restrict=False):
 # Constant side is proven over the closed polygon and must retain exact
 # original tie behavior. If zero appears, keep the original runtime test.
 stats=[];programs=[]
 for rid,poly in enumerate(e.polygons):
  if restrict:poly=restrict_leaf(e,rid,poly)
  row=rows[rid];counts=collections.Counter()
  def walk(ref):
   if ref&32768:
    first,count,_=e.compiled_leaves[ref&32767]
    if not row&(((1<<count)-1)<<first):counts['excluded_leaf']+=1;return b''
    counts['leaf']+=1;return bytes((ref&32767,))
   node=e.nodes[ref];a=walk(node[-2]);b=walk(node[-1])
   if not a or not b:
    counts['single_child']+=1;return a+b
   vals=[dot_plane(node,p)for p in poly]
   if min(vals)>0:counts['constant']+=1;return b+a
   if max(vals)<0:counts['constant']+=1;return a+b
   counts['dynamic']+=1
   return bytes((255,ref))+struct.pack('<HH',len(a),len(b))+a+b
  raw=walk(len(e.nodes)-1);programs.append(raw);stats.append(dict(region=rid,bytes=len(raw),counts=dict(counts)))
 return programs,stats

def main():
 OUT.mkdir(parents=True,exist_ok=True);e=Experiment(Path('/tmp/doom-sprite-splicing/doom1.wad'));raw=(ROOT/'build/optimization-lab/visibility/region-pvs.bin').read_bytes();rows=[int.from_bytes(raw[i:i+92],'little')for i in range(0,len(raw),92)]
 programs,stats=compile_program(e,rows);lengths=list(map(len,programs)); banks=[bytearray()];directory=[]
 for raw in programs:
  if len(banks[-1])+len(raw)>16384:banks.append(bytearray())
  directory.append((len(banks)-1,len(banks[-1]),len(raw)));banks[-1]+=raw
 for i,b in enumerate(banks):(OUT/('program-bank%d.bin'%i)).write_bytes(b)
 (OUT/'directory.bin').write_bytes(b''.join(struct.pack('<BHH',*r)for r in directory))
 (OUT/'programs.json').write_text(json.dumps([r.hex()for r in programs],separators=(',',':'))+'\n');(OUT/'region-stats.json').write_text(json.dumps(stats,indent=2)+'\n')
 report=dict(kind=__doc__,scope='All237 full BSP camera partitions inside whole original map bounds; no convex-leaf restriction.',program_bytes=sum(lengths),directory_bytes=5*len(programs),banks=[len(b)for b in banks],total_bytes=sum(lengths)+5*len(programs),program_size=dict(min=min(lengths),max=max(lengths),mean=sum(lengths)/len(lengths)),dynamic_nodes=dict(min=min(r['counts'].get('dynamic',0)for r in stats),max=max(r['counts'].get('dynamic',0)for r in stats),mean=sum(r['counts'].get('dynamic',0)for r in stats)/len(stats)),decision='Exact representation fits if five-bank budget permits; native lookup/copy/interpretation overhead still requires measurement.')
 (OUT/'summary.json').write_text(json.dumps(report,indent=2)+'\n');print(json.dumps(report,indent=2))
if __name__=='__main__':main()
