"""Exact E1M1 convex-cell/adjacency compiler; lab only, no production edits.

Cells use exact original BSP cuts, optionally intersected with directed
subsector seg halfplanes. Shared edges are atomized at every collinear cell
endpoint, so unequal segmentation cannot silently lose a neighbor.
"""
from pathlib import Path
from fractions import Fraction as F
from collections import Counter,defaultdict
import argparse,hashlib,json,math,sys,time
ROOT=Path(__file__).resolve().parents[3]
sys.path[:0]=[str(ROOT/'experiments/optimization-lab'),str(ROOT/'experiments/optimization-lab/round2')]
from visibility import Experiment,clip,cross
from regions_compile import area
OUT=ROOT/'build/optimization-lab/round3/portal'

def linekey(a,b):
    dx,dy=b[0]-a[0],b[1]-a[1]
    v=(-dy,dx,dy*a[0]-dx*a[1]);scale=1
    for x in v:scale=math.lcm(scale,F(x).denominator)
    v=[int(x*scale)for x in v];g=math.gcd(math.gcd(*v[:2]),v[2]);v=[x//g for x in v]
    if v[0]<0 or(v[0]==0 and v[1]<0):v=[-x for x in v]
    return tuple(v)
def parameter(p,key):return p[1]if key[1]==0 else p[0]
def point(t,key):
    a,b,c=key
    return(F(-c,a),t)if b==0 else(t,F(-c-a*t,b))
def cells(e,restricted=True):
    out=[]
    for rid,p in enumerate(e.polygons):
        if restricted:
            first,count,_=e.compiled_leaves[rid]
            for a,b,*_ in e.segs[first:first+count]:
                va,vb=e.vertices[a],e.vertices[b]
                p=clip(p,(*va,vb[0]-va[0],vb[1]-va[1]),0)
        assert len(p)>=3 and area(p)>0,(rid,p)
        out.append(p)
    return out
def compile_graph(e,restricted=True):
    polys=cells(e,restricted);groups=defaultdict(list);seg_lines=defaultdict(list)
    for rid,p in enumerate(polys):
        for a,b in zip(p,p[1:]+p[:1]):
            key=linekey(a,b);aa,bb=parameter(a,key),parameter(b,key)
            groups[key].append((rid,min(aa,bb),max(aa,bb),int(aa>bb)))
    for lid,(first,count,sector)in enumerate(e.compiled_leaves):
        for sid in range(first,first+count):
            a,b,near,far,flags,axis=e.segs[sid];a,b=e.vertices[a],e.vertices[b]
            key=linekey(a,b);aa,bb=parameter(a,key),parameter(b,key)
            seg_lines[key].append((lid,sid,min(aa,bb),max(aa,bb)))
    edges=[[]for _ in polys];fail=[];stats=Counter();allpoints=set(e.vertices)
    for key,items in groups.items():
        breaks=sorted(set(t for _r,a,b,_d in items for t in(a,b)))
        # Include source segmentation endpoints so every physical atom maps
        # wholly to its original compiled seg, never just its center point.
        breaks=sorted(set(breaks)|set(t for _l,_s,a,b in seg_lines[key]for t in(a,b)))
        for lo,hi in zip(breaks,breaks[1:]):
            owners=[q for q in items if q[1]<=lo and q[2]>=hi]
            if not owners:continue
            if len(owners)>2:fail.append(dict(kind='overlap',line=key,interval=[str(lo),str(hi)],owners=owners));continue
            if len(owners)==2 and owners[0][3]==owners[1][3]:fail.append(dict(kind='equal-direction',line=key,owners=owners))
            a,b=point(lo,key),point(hi,key);allpoints.update((a,b))
            for rid,_lo,_hi,reverse in owners:
                neighbor=next((r for r, *_ in owners if r!=rid),255)
                matched=[s for l,s,aa,bb in seg_lines[key]if l==rid and aa<=lo and bb>=hi]
                if len(matched)>1:fail.append(dict(kind='duplicate-source-seg',leaf=rid,source=matched))
                sid=matched[0]if len(matched)==1 else 65535
                if sid!=65535:
                    _va,_vb,near,far,flags,_axis=e.segs[sid]
                    if neighbor!=255 and e.compiled_leaves[neighbor][2]!=far:
                        fail.append(dict(kind='physical-neighbor-sector',leaf=rid,neighbor=neighbor,source=sid,far=far,neighbor_sector=e.compiled_leaves[neighbor][2]))
                    if neighbor==255 and far!=255:stats['two_sided_unpaired']+=1
                elif neighbor==255:stats['unmapped_boundary']+=1
                elif e.compiled_leaves[rid][2]!=e.compiled_leaves[neighbor][2]:
                    fail.append(dict(kind='sector-change-without-seg',leaf=rid,neighbor=neighbor,line=key,interval=[str(lo),str(hi)]))
                if reverse:aa,bb=b,a
                else:aa,bb=a,b
                edges[rid].append(dict(a=aa,b=bb,neighbor=neighbor,source=sid,line=key))
                stats['directed_edges']+=1;stats['physical_edges'if sid!=65535 else'partition_edges']+=1
                if neighbor!=255:stats['paired_directed_edges']+=1
    rational=[p for p in allpoints if any(F(x).denominator!=1 for x in p)]
    sourcepoints=set(e.vertices);extra=allpoints-sourcepoints
    summary=dict(kind=__doc__,restricted=restricted,wad_sha256=e.wad_sha,source_sha256=hashlib.sha256(e.blob).hexdigest(),cells=len(polys),counts=dict(stats),topology_failures=len(fail),maximum_edges=max(map(len,edges)),mean_edges=sum(map(len,edges))/len(edges),all_vertices=len(allpoints),new_vertices=len(extra),rational_vertices=len(rational),max_coordinate_denominator=max(F(c).denominator for p in allpoints for c in p),estimated_storage=dict(cell_directory_u16_count_u8=3*len(edges),directed_edge_vertex_ids_u16_neighbor_u8_source_u16=7*sum(map(len,edges)),extra_vertex_integer16_if_exact=4*len(extra),warning='Fractional vertices need exact line predicates or rational representation; integer estimate is not a valid encoding for them.'))
    return polys,edges,summary,fail
def encode(v):
    if isinstance(v,F):return[str(v.numerator),str(v.denominator)]
    raise TypeError(type(v))
def main():
    p=argparse.ArgumentParser();p.add_argument('--unrestricted',action='store_true');a=p.parse_args();e=Experiment(Path('/tmp/doom-sprite-splicing/doom1.wad'));polys,edges,summary,fail=compile_graph(e,not a.unrestricted)
    out=OUT/('unrestricted'if a.unrestricted else'restricted');out.mkdir(parents=True,exist_ok=True)
    (out/'summary.json').write_text(json.dumps(summary,indent=2)+'\n');(out/'failures.json').write_text(json.dumps(fail,indent=2)+'\n');(out/'cells.json').write_text(json.dumps(polys,default=encode,separators=(',',':'))+'\n');(out/'edges.json').write_text(json.dumps(edges,default=encode,separators=(',',':'))+'\n');print(json.dumps(summary,indent=2))
if __name__=='__main__':main()
