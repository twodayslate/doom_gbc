"""Attempt fixed ordered drawlists for whole BSP camera areas.

A region-center BSP order is a candidate, not a certificate. This test checks
whether other source partition planes cross the region, and replays complete
canvas/depth/clipping/owner state at interior vertices/midpoints and eight
headings. No sampled-view success is promoted to whole-area proof.
"""
from pathlib import Path
from fractions import Fraction
import collections,hashlib,json,struct,sys,time
ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(Path(__file__).parent))
from visibility import Experiment,bit_count,dot_plane,clip,cross
from visibility_replay import renderer
import source_bsp_v49 as source_bsp

def main():
 out=ROOT/'build/optimization-lab/visibility';e=Experiment(Path('/tmp/doom-sprite-splicing/doom1.wad'));raw=(out/'region-pvs.bin').read_bytes();rows=[int.from_bytes(raw[i:i+92],'little')for i in range(0,len(raw),92)]
 nv,nn,nl,ns,vo,no,lo,so=struct.unpack_from('<8H',e.blob);nodes=[struct.unpack_from('<4h10H',e.blob,no+28*i)for i in range(nn)]
 def order(x,y):
  x+=800;y=-2000-y;pending=[nn-1];result=[]
  while pending:
   n=pending.pop()
   if n&32768:result.append(n)
   else:
    side=source_bsp.reflected_side(x,y,nodes[n]);pending.extend((nodes[n][-2+(side^1)],nodes[n][-2+side]))
  return result
 # Restrict camera areas to the actual convex source leaf boundary,
 # excluding the outside-wall part of an infinite BSP partition cell.
 for rid,poly in enumerate(e.polygons):
  first,count,sector=e.compiled_leaves[rid]
  for a,b,*_ in e.segs[first:first+count]:
   va,vb=e.vertices[a],e.vertices[b]
   poly=clip(poly,(*va,vb[0]-va[0],vb[1]-va[1]),0)
  assert len(poly)>=3,(rid,poly)
  e.polygons[rid]=poly
 centers=[(sum(x for x,y in poly)/len(poly),sum(y for x,y in poly)/len(poly))for poly in e.polygons]
 orders=[order(x,y)for x,y in centers]
 run,_=renderer(e,rows)
 # Derive ordered replay from the already materialized diagnostic function.
 # Only traversal selection differs; projection/paint arithmetic stays equal.
 import inspect
 # renderer keeps all globals; recreate its source with one replacement.
 import visibility_replay
 source=Path(visibility_replay.__file__).read_text();start=source.index('def renderer(');end=source.index('\ndef main():',start);block=source[start:end]
 block=block.replace("stop=text.index(' ref,core,*_=oracle.reference')", "text=text.replace(' stack=[root]',\" stack=list(reversed(ordered_leaves[region])) if mode=='ordered' else [root]\")\n    stop=text.index(' ref,core,*_=oracle.reference')")
 block=block.replace("env=dict(experiment=experiment,pvs=pvs,__name__='visibility_replay_model')","env=dict(experiment=experiment,pvs=pvs,ordered_leaves=orders,__name__='visibility_replay_model')")
 env=dict(visibility_replay.__dict__,orders=orders);exec(compile(block,'<ordered traversal experiment>','exec'),env);run,_=env['renderer'](e,rows)
 ambiguous=[]
 for rid,poly in enumerate(e.polygons):
  crossings=[i for i,node in enumerate(e.nodes)if min(dot_plane(node,p)for p in poly)<0<max(dot_plane(node,p)for p in poly)]
  ambiguous.append(dict(region=rid,crossing_nonancestor_planes=crossings))
  # Ancestor partitions bound this region, so every strict crossing is an
  # independent partition whose order may change inside the camera region.
 fixedleaf=b''.join(struct.pack('<H',v)for row in orders for v in row)
 fixedseg=[]
 for rid,ordered in enumerate(orders):
  draw=[]
  for ref in ordered:
   first,count,sector=e.compiled_leaves[ref&32767]
   draw.extend(s for s in range(first,first+count)if rows[rid]>>s&1)
  fixedseg.append(draw)
 (out/'center-ordered-leaves.bin').write_bytes(fixedleaf)
 (out/'center-ordered-visible-segs.json').write_text(json.dumps(fixedseg,separators=(',',':'))+'\n')
 result=[];differences=[];fullorder_changes=0;tried=0;started=time.monotonic();fields=('canvas','depth','top','bottom','owner','closed')
 for rid,poly in enumerate(e.polygons):
  cx,cy=centers[rid];probes=[]
  for i,p in enumerate(poly):
   # Stay strictly inside this original convex camera region; boundary ties
   # still remain visible in the actual PVS compiler.
   probes.append((cx+(p[0]-cx)*Fraction(3,4),cy+(p[1]-cy)*Fraction(3,4)))
   q=poly[(i+1)%len(poly)];mx,my=(p[0]+q[0])/2,(p[1]+q[1])/2
   probes.append((cx+(mx-cx)*Fraction(3,4),cy+(my-cy)*Fraction(3,4)))
  for pi,(fx,fy)in enumerate(probes):
   x,y=round(fx),round(fy)
   # Require the entire 16-unit player disk inside this convex leaf. This
   # deliberately drops legal portal-straddling probes, never adds them.
   first,count,sector=e.compiled_leaves[rid]
   if any(cross(e.vertices[a],e.vertices[b],(x,y))>=0 or
          cross(e.vertices[a],e.vertices[b],(x,y))**2 < 256*((e.vertices[b][0]-e.vertices[a][0])**2+(e.vertices[b][1]-e.vertices[a][1])**2)
          for a,b,*_ in e.segs[first:first+count]):continue
   if order(x,y)!=orders[rid]:fullorder_changes+=1
   for yaw in range(0,256,32):
    for label,changes in [('authored',None),('all-portals-open',[(s,0,128)for s in range(85)])]:
     if changes is None and e.sectors[sector][1]-e.sectors[sector][0]<56:continue
     a=run(x,y,yaw,(),'base',changes);b=run(x,y,yaw,(),'ordered',changes);tried+=1
     bad=[k for k in fields if a.get(k)!=b.get(k)]
     if bad:
      differences.append(dict(camera_region=rid,inside_source_boundary_with_radius16=True,actual_region=a.get('region'),probe=pi,pose=[x,y,yaw],height_state=label,changed_fields=bad,base=a,ordered=b))
      if len(differences)>=5:break
    if len(differences)>=5:break
   if len(differences)>=5:break
  if len(differences)>=5:break
 summary=dict(kind=__doc__,whole_regions=237,regions_crossed_by_other_partitions=sum(bool(v['crossing_nonancestor_planes'])for v in ambiguous),crossing_planes=dict(min=min(len(v['crossing_nonancestor_planes'])for v in ambiguous),max=max(len(v['crossing_nonancestor_planes'])for v in ambiguous),mean=sum(len(v['crossing_nonancestor_planes'])for v in ambiguous)/237),center_leaf_order_bytes=len(fixedleaf),pvs_filtered_ordered_segment_ids_bytes=2*sum(map(len,fixedseg)),row_directory_additional_bytes=237*4,sampled_replays=tried,source_leaf_orders_changed_at_probes=fullorder_changes,output_counterexamples=len(differences),seconds=time.monotonic()-started,decision='REJECT sampled center lists as a whole-region proof: source partition sides vary within original leaves. If output counterexamples are zero, sampled equality is only a useful test, not certification. Retain original BSP order until camera regions are split/certified or an occlusion-order proof is implemented.')
 (out/'ordered-summary.json').write_text(json.dumps(summary,indent=2)+'\n');(out/'ordered-counterexamples.json').write_text(json.dumps(differences,indent=2)+'\n');(out/'ordered-region-crossings.json').write_text(json.dumps(ambiguous,indent=2)+'\n');print(json.dumps(summary,indent=2))
if __name__=='__main__':main()
