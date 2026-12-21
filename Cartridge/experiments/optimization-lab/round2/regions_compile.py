"""Certified camera-cell refinement for invariant PVS-filtered BSP draw order.

Only immutable one-sided PVS exclusions from round1 are used. Every remaining
BSP node with candidates in both children must have one constant strict side
inside a terminal camera cell. Boundary cameras fall back to original order.
This is a host compiler/correctness experiment, not a performance claim.
"""
from pathlib import Path
from fractions import Fraction
from functools import lru_cache
import argparse, collections, hashlib, json, math, struct, sys, time
ROOT=Path(__file__).resolve().parents[3]
sys.path.insert(0,str(ROOT/'experiments/optimization-lab'))
from visibility import Experiment,clip,dot_plane,cross
import source_bsp_v49 as sb
OUT=ROOT/'build/optimization-lab/round2/regions'

def area(poly):
 return sum(a[0]*b[1]-a[1]*b[0] for a,b in zip(poly,poly[1:]+poly[:1]))/2

def canonical(node):
 x,y,dx,dy=node[:4];a=-dy;b=dx;c=dy*x-dx*y
 g=math.gcd(math.gcd(a,b),c);a//=g;b//=g;c//=g
 if a<0 or (a==0 and b<0):a=-a;b=-b;c=-c
 return a,b,c

def relevant_nodes(e,row):
 out=[]
 def visit(ref):
  if ref&32768:
   first,count,_=e.compiled_leaves[ref&32767]
   return bool(row&(((1<<count)-1)<<first))
  a,b=e.nodes[ref][-2:];aa=visit(a);bb=visit(b)
  if aa and bb:out.append(ref)
  return aa or bb
 visit(len(e.nodes)-1)
 return out

def order(e,row,x,y):
 def walk(ref):
  if ref&32768:
   first,count,_=e.compiled_leaves[ref&32767]
   return [s for s in range(first,first+count)if row>>s&1]
  node=e.nodes[ref];d=dot_plane(node,(x,y))
  # Strict interior only: ties are separately treated as fallback.
  side=int(d>0)
  return walk(node[-2+side])+walk(node[-2+(side^1)])
 return walk(len(e.nodes)-1)

def restrict_leaf(e,rid,poly):
 first,count,_=e.compiled_leaves[rid]
 for a,b,*_ in e.segs[first:first+count]:
  va,vb=e.vertices[a],e.vertices[b]
  poly=clip(poly,(*va,vb[0]-va[0],vb[1]-va[1]),0)
 assert len(poly)>=3 and area(poly)!=0
 return poly

def compile_regions(e,rows,restrict=True,limit=None):
 cells=[];trees=[];regions=[];started=time.monotonic();side_certificates=0
 # Keep original camera leaf lookup. A per-leaf refinement tree tests only
 # relevant nonconstant planes; fixed planes do not require runtime work.
 for rid,poly in enumerate(e.polygons):
  if limit is not None and rid>=limit:break
  if restrict:poly=restrict_leaf(e,rid,poly)
  row=rows[rid];relevant=relevant_nodes(e,row);crossing=[];seen=set()
  for nid in relevant:
   values=[dot_plane(e.nodes[nid],p) for p in poly]
   key=canonical(e.nodes[nid])
   if min(values)<0<max(values)and key not in seen:crossing.append(nid);seen.add(key)
  tree=[]
  def visit(polygon,remaining,depth):
   nonlocal side_certificates
   # Every relevant node is either constant or represented by a chosen
   # split. Choosing a line with a balanced area split reduces lookup depth.
   candidates=[]
   for nid in remaining:
    vals=[dot_plane(e.nodes[nid],p)for p in polygon]
    if min(vals)<0<max(vals):
     aa=clip(polygon,e.nodes[nid],0);bb=clip(polygon,e.nodes[nid],1)
     score=abs(abs(area(aa))-abs(area(bb)))
     candidates.append((score,nid,aa,bb))
   at=len(tree);tree.append(None)
   if not candidates:
    for nid in relevant:
     vals=[dot_plane(e.nodes[nid],p)for p in polygon]
     assert not min(vals)<0<max(vals),(rid,nid)
     side_certificates+=1
    x=sum(p[0]for p in polygon)/len(polygon);y=sum(p[1]for p in polygon)/len(polygon)
    seq=order(e,row,x,y)
    cid=len(cells);cells.append(dict(region=rid,poly=polygon,order=seq,depth=depth))
    tree[at]=['cell',cid]
   else:
    _,nid,aa,bb=min(candidates,key=lambda t:(t[0],t[1]))
    remaining=[q for q in remaining if q!=nid]
    a=visit(aa,remaining,depth+1);b=visit(bb,remaining,depth+1)
    tree[at]=['node',nid,a,b]
   return at
  visit(poly,crossing,0)
  trees.append(tree);owned=[c for c in cells if c['region']==rid]
  regions.append(dict(region=rid,relevant_nodes=len(relevant),crossing_unique_lines=len(crossing),cells=len(owned),tree_nodes=len(tree),depth=max(c['depth']for c in owned),candidate_segments=bin(row).count('1')))
  if (rid+1)%20==0:print(json.dumps(dict(done=rid+1,cells=len(cells),seconds=time.monotonic()-started)),flush=True)
 return cells,trees,regions,side_certificates

def analyze_lists(cells,e):
 # Exact duplicate lists and suffix DAG are actual materialized storage,
 # not estimates from per-room average counts.
 unique={};suffix={};prefix={};cell_ids=[]
 for c in cells:
  seq=tuple(c['order'])
  if seq not in unique:unique[seq]=len(unique)
  cell_ids.append(unique[seq])
  tail=0
  for sid in reversed(seq):
   key=(sid,tail)
   if key not in suffix:suffix[key]=len(suffix)+1
   tail=suffix[key]
  head=0
  for sid in seq:
   key=(head,sid)
   if key not in prefix:prefix[key]=len(prefix)+1
   head=prefix[key]
 leaf_of={sid:lid for lid,(first,count,_)in enumerate(e.compiled_leaves)for sid in range(first,first+count)}
 leaf_lists=set()
 for seq in unique:
  leaves=[]
  for sid in seq:
   lid=leaf_of[sid]
   if not leaves or leaves[-1]!=lid:leaves.append(lid)
  leaf_lists.add(tuple(leaves))
 suffix_next=(len(suffix).bit_length()+7)//8;prefix_next=(len(prefix).bit_length()+7)//8
 return dict(cells=len(cells),unique_lists=len(unique),raw_segment_ids_bytes=2*sum(len(c['order'])for c in cells),deduplicated_segment_ids_bytes=2*sum(map(len,unique)),suffix_dag_records=len(suffix),suffix_next_index_bytes=suffix_next,suffix_dag_bytes=(2+suffix_next)*len(suffix),prefix_trie_records=len(prefix),prefix_next_index_bytes=prefix_next,prefix_trie_bytes=(2+prefix_next)*len(prefix),unique_leaf_lists=len(leaf_lists),deduplicated_leaf_ids_bytes=sum(map(len,leaf_lists)),maximum_list_length=max(map(len,unique)),mean_list_length=sum(map(len,unique))/len(unique)),unique,cell_ids,suffix

def write(out,cells,trees,regions,certs,e,restrict):
 out.mkdir(parents=True,exist_ok=True);stats,unique,cell_ids,suffix=analyze_lists(cells,e)
 summary=dict(kind=__doc__,wad_sha256=e.wad_sha,source_sha256=hashlib.sha256(e.blob).hexdigest(),restricted_to_actual_convex_leaves=restrict,regions=len(regions),cell_side_certificates=certs,lookup=dict(total_tree_nodes=sum(map(len,trees)),split_records=sum(sum(r[0]=='node'for r in t)for t in trees),terminal_records=len(cells),maximum_depth=max(c['depth']for c in cells),mean_cell_depth=sum(c['depth']for c in cells)/len(cells)),lists=stats)
 summary['lookup']['packed_binary_tree_bytes']=sum(6 if r[0]=='node'else 4 for t in trees for r in t)+4*len(trees)
 serial=[]
 for c,lid in zip(cells,cell_ids):serial.append(dict(c,poly=[[[p[0].numerator,p[0].denominator],[p[1].numerator,p[1].denominator]]for p in c['poly']],list_id=lid))
 (out/'cells.json').write_text(json.dumps(serial,separators=(',',':'))+'\n');(out/'trees.json').write_text(json.dumps(trees,separators=(',',':'))+'\n');(out/'region-stats.json').write_text(json.dumps(regions,indent=2)+'\n')
 (out/'summary.json').write_text(json.dumps(summary,indent=2)+'\n')
 lists=sorted(unique,key=unique.get);(out/'unique-lists.json').write_text(json.dumps(lists,separators=(',',':'))+'\n')
 print(json.dumps(summary,indent=2))
 return summary

def main():
 p=argparse.ArgumentParser();p.add_argument('--full-partitions',action='store_true');p.add_argument('--limit',type=int);p.add_argument('--out',type=Path,default=OUT);a=p.parse_args();e=Experiment(Path('/tmp/doom-sprite-splicing/doom1.wad'));raw=(ROOT/'build/optimization-lab/visibility/region-pvs.bin').read_bytes();rows=[int.from_bytes(raw[i:i+92],'little')for i in range(0,len(raw),92)]
 cells,trees,regions,certs=compile_regions(e,rows,not a.full_partitions,a.limit);write(a.out,cells,trees,regions,certs,e,not a.full_partitions)
if __name__=='__main__':main()
