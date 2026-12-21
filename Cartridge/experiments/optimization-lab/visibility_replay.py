"""Exact-operation host replay of the native source renderer.

This measures avoided work, not native cycles/FPS. An independent original-WAD
oracle verifies mask/PVS certificates in visibility.py. This replay adds an
end-to-end state/output equivalence check for those conservative exclusions.
"""
from pathlib import Path
import argparse,json,statistics,sys,time
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(Path(__file__).parent));from visibility import Experiment,bit_count

def renderer(experiment,pvs):
    # Keep the original diagnostic model historical and read-only. The replay
    # changes traversal only; all projection, clipping and paint operations are
    # identical between baseline and experimental runs of this model.
    text=(ROOT/'build/source-bsp/model_pc_rules_v49.py').read_text().split('result={name:')[0]
    text=text.replace("raw=Path('build/source-bsp/hangar-v49.bin').read_bytes()",'raw=experiment.blob')
    text=text.replace('def run(x,y,yaw,opened):',"def run(x,y,yaw,opened,mode='base',changes=None):")
    text=text.replace(' root=nn-1;child=root',''' if changes:
  for sec,fl,ce in changes:heights[sec]=[fl,ce]
 root=nn-1;child=root''')
    text=text.replace(' camera=leaves[child&32767][2];eye=', ' region=child&32767\n camera=leaves[region][2];eye=')
    text=text.replace('visits=hits=projected=owner_skips=0','visits=hits=projected=owner_skips=nodes_read=leaves_read=mask_queries=mask_skips=pvs_skips=0')
    text=text.replace('''  if not child&32768:
   n=nodes[child];''','''  if not child&32768:
   if mode in ('masks','both'):
    mask_queries+=1
    active=sum(1<<s for s in set(owner[c] for c in range(20) if top[c]<bottom[c]))
    if not experiment.sector_bits[child]&active:mask_skips+=1;continue
   if mode in ('pvs','both') and not experiment.segment_bits[child]&pvs[region]:pvs_skips+=1;continue
   nodes_read+=1
   n=nodes[child];''')
    text=text.replace('''  first,count,_=leaves[child&32767]
  for a,b,near,far,flags,axis in segs[first:first+count]:''','''  leaves_read+=1
  first,count,sector=leaves[child&32767]
  if not any(owner[c]==sector and top[c]<bottom[c] for c in range(20)):continue
  for sid in range(first,first+count):
   if mode in ('pvs','both') and not (pvs[region]>>sid&1):pvs_skips+=1;continue
   a,b,near,far,flags,axis=segs[sid]''')
    stop=text.index(' ref,core,*_=oracle.reference')
    text=text[:stop]+''' return dict(canvas=canvas,depth=depths,top=top,bottom=bottom,owner=owner,closed=sum(t>=b for t,b in zip(top,bottom)),region=region,nodes=nodes_read,leaves=leaves_read,segments=visits,projected=projected,hits=hits,owner_skips=owner_skips,mask_queries=mask_queries,mask_skips=mask_skips,pvs_skips=pvs_skips)
'''
    old=sys.path[:];sys.path[:0]=[str(ROOT/'tests'),str(ROOT/'tools')]
    env=dict(experiment=experiment,pvs=pvs,__name__='visibility_replay_model');exec(compile(text,'<historical model plus traversal experiments>','exec'),env);sys.path[:]=old
    return env['run'],env['CASES']

def main():
    p=argparse.ArgumentParser();p.add_argument('--wad',type=Path,default=Path('/tmp/doom-sprite-splicing/doom1.wad'));p.add_argument('--out',type=Path,default=ROOT/'build/optimization-lab/visibility');a=p.parse_args();a.out.mkdir(parents=True,exist_ok=True)
    exp=Experiment(a.wad);raw=(a.out/'region-pvs.bin').read_bytes();rows=[int.from_bytes(raw[i:i+92],'little')for i in range(0,len(raw),92)];run,cases=renderer(exp,rows)
    fixtures=[]
    for name,x,y,yaw,opened in cases:
      for turn in (0,16,64,128):
        for state in ('original','open','partial','raised-floor'):
          changes=None
          if state=='open':changes=[(4,exp.sectors[4][0],88)]
          elif state=='partial':changes=[(4,exp.sectors[4][0],32)]
          elif state=='raised-floor':changes=[(4,40,88)]
          fixtures.append((f'{name}-yaw{(yaw+turn)&255}-{state}',x,y,(yaw+turn)&255,opened,changes))
    # Every complete BSP camera area is covered by exact certificates. These
    # centroids/yaws are additional renderer replay probes, not the PVS proof.
    for region,poly in enumerate(exp.polygons):
      x=float(sum(p[0]for p in poly)/len(poly));y=float(sum(p[1]for p in poly)/len(poly))
      for yaw in range(0,256,32):fixtures.append((f'region{region}-yaw{yaw}',round(x),round(y),yaw,(),None))
    records=[];failure=[];start=time.monotonic();fields=('canvas','depth','top','bottom','owner','closed');work=('nodes','leaves','segments','projected','hits','mask_queries','mask_skips','pvs_skips')
    for i,(name,x,y,yaw,opened,changes)in enumerate(fixtures):
      base=run(x,y,yaw,opened,'base',changes)
      if 'error'in base:continue
      row=dict(name=name,pose=[x,y,yaw],door_state=changes,base={k:base[k]for k in work},closed=base['closed'])
      for mode in ('masks','pvs','both'):
        got=run(x,y,yaw,opened,mode,changes)
        bad=[k for k in fields if got.get(k)!=base[k]]
        if bad:failure.append(dict(name=name,mode=mode,fields=bad,base=base,got=got))
        row[mode]={k:got.get(k)for k in work}
      records.append(row)
      if (i+1)%250==0:print(json.dumps(dict(done=i+1,total=len(fixtures),failures=len(failure))),flush=True)
    summary=dict(kind=__doc__,cases=len(records),failures=len(failure),seconds=time.monotonic()-start,output_fields_compared=fields,scope='Whole-region exclusion proof is independent; replay checks sampled camera/yaw/height inputs only. Host counts are not cycles or FPS.',door_scenarios=['authored','sector4openceil88','sector4partialceil32','sector4raisedfloor40ceil88'])
    summary['work_totals']={mode:{k:sum(r[mode][k]for r in records)for k in work}for mode in ('base','masks','pvs','both')}
    summary['fixture_work']=[r for r in records if not r['name'].startswith('region') and '-yaw'in r['name'] and r['name'].endswith('-original')]
    (a.out/'replay-summary.json').write_text(json.dumps(summary,indent=2)+'\n');(a.out/'replay-records.json').write_text(json.dumps(records,indent=2)+'\n');(a.out/'replay-failures.json').write_text(json.dumps(failure,indent=2)+'\n');print(json.dumps(summary,indent=2));assert not failure
if __name__=='__main__':main()
