"""Exact infinitesimal BSP ray-owner seeding, sampled host renderer replay.

No native FPS claim. Nonzero camera side expressions preserve source ties;
only exact partition ties use derivative signs along the actual Q256 ray.
"""
from pathlib import Path
import collections,json,sys,time
ROOT=Path(__file__).resolve().parents[3];sys.path[:0]=[str(ROOT/'tests'),str(ROOT/'tools')]
text=(ROOT/'build/source-bsp/model_pc_rules_v49.py').read_text().split('result={name:')[0]
stop=text.index(' ref,core,*_=oracle.reference');text=text[:stop]+" return dict(canvas=canvas,depth=depths,top=top,bottom=bottom,owner=owner,closed=sum(t>=b for t,b in zip(top,bottom)),visits=visits,hits=hits,projected=projected,owner_skips=owner_skips,camera=camera)\n"
seeder='''def ray_sectors(x,y,cs,sn):
 owners=[];ties=0
 for col in range(20):
  side=col*8-76;rx=80*cs-side*sn;ry=80*sn+side*cs
  child=nn-1
  while not child&32768:
   node=nodes[child];nx,ny,dx,dy=node[:4];px=x-nx;py=y-ny
   if not dx:
    if not px:px=rx;ties+=1
    side=int(dy<0 if px<=0 else dy>0)
   elif not dy:
    if not py:py=ry;ties+=1
    side=int(dx<0 if py>=0 else dx>0)
   else:
    d=dx*py-dy*px
    if not d:d=dx*ry-dy*rx;ties+=1
    side=int(d<=0)
   child=node[-2+side]
  owners.append(leaves[child&32767][2])
 return owners
'''
text=text.replace('def run(x,y,yaw,opened):',seeder+'\ndef run(x,y,yaw,opened,seed=False):')
text=text.replace('owner=[camera]*20;', 'owner=ray_sectors(x,y,cs,sn) if seed else [camera]*20;')
env={'__name__':'stair_seed_host'};exec(compile(text,'<infinitesimal owner experiment>','exec'),env)
base=json.loads((ROOT/'build/optimization-lab/round2/stairs/boundary-baseline.json').read_text());rows=[];start=time.monotonic()
for r in base['records']:
 x,y,yaw=r['pose'];a=env['run'](x,y,yaw,(),False);b=env['run'](x,y,yaw,(),True)
 rows.append(dict(pose=[x,y,yaw],line=r['line'],baseline=a,seeded=b))
counts={mode:dict(collections.Counter('error' if 'error'in r[mode] else str(r[mode]['closed'])for r in rows))for mode in ['baseline','seeded']}
result=dict(method=__doc__,seconds=time.monotonic()-start,counts=counts,records=rows)
(ROOT/'build/optimization-lab/round2/stairs/seed-host.json').write_text(json.dumps(result,indent=2)+'\n');print(json.dumps({k:v for k,v in result.items()if k!='records'},indent=2))
