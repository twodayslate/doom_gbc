"""Test wall-edge stepping against the existing integer-depth quantizer.

The input is the original split-wall/BSP host replay, not sampled screenshots.
Unclipped Q16 edge values are stepped before clipping. This deliberately
distinguishes that approach from interpolating already rounded band indices.
Native addition-vs-divide timing is a separate kernel experiment; it excludes
setup and does not establish complete renderer speed or correctness.
"""
from pathlib import Path
import collections,hashlib,json,sys
from fractions import Fraction
ROOT=Path(__file__).resolve().parents[2];OUT=ROOT/'build/optimization-lab/edge-interpolation';OUT.mkdir(parents=True,exist_ok=True)
source=(ROOT/'build/source-bsp/model_pc_rules_v49.py').read_text().split('result={name:')[0]
source=source.replace('def band(sec,d,ceil):return (min(112,max(0,round(56+(eye-heights[sec][ceil])*(320/3)/d)))+2)//4', '''def band(sec,d,ceil):
  delta=eye-heights[sec][ceil];nabs=abs(delta)*320;divisor=3*d
  offset=(nabs+divisor//2)//divisor
  if delta<0:offset=-offset
  old=(min(112,max(0,56+offset))+2)//4
  # Inverse depth is affine before the integer depth truncation.
  startq=(delta*320*(along*80-across*76)*65536)//(3*plane*20480)
  stepq=(delta*320*across*8*65536)//(3*plane*20480)
  q=startq+c*stepq
  off=(abs(q)+32768)//65536
  if q<0:off=-off
  stepped=(min(112,max(0,56+off))+2)//4
  query_log.append((c,sec,ceil,d))
  metrics['queries']+=1
  if old!=stepped:
   metrics['band_differences']+=1
   if len(examples)<20:examples.append(dict(world=[ox,oy,yaw],column=c,sector=sec,ceiling=ceil,depth=d,old=old,stepped=stepped))
  return stepped if INTERPOLATE else old''')
source=source.replace('d=max(1,plane*20480//den);hits+=1', '''num=plane;shift=0
    while num>104857:num//=2;shift+=1
    normalized_den=den//(1<<shift)
    if normalized_den<=0:return dict(error='normalized-denominator')
    d=max(1,((num*5)<<12)//normalized_den);hits+=1''')
source=source.replace(' return dict(closed=', ' return dict(canvas=canvas,depths=depths,top=top,bottom=bottom,owner=owner,closed=')
ns={'Fraction':Fraction,'metrics':collections.Counter(),'examples':[],'query_log':[]};exec(compile(source,'edge-interpolation-replay','exec'),ns)
records=[]
for name,x,y,_,opened in ns['CASES']:
 for yaw in range(0,256,8):
  ns['query_log'].clear();ns['INTERPOLATE']=False;a=ns['run'](x,y,yaw,opened);baseline_queries=ns['query_log'].copy()
  ns['query_log'].clear();ns['INTERPOLATE']=True;b=ns['run'](x,y,yaw,opened);candidate_queries=ns['query_log'].copy()
  if a.get('closed')!=20 or b.get('closed')!=20:raise AssertionError((name,yaw,a.get('closed'),b.get('closed')))
  differences=sum(v!=w for aa,bb in zip(a['canvas'],b['canvas'])for v,w in zip(aa,bb))
  records.append(dict(scene=name,yaw=yaw,baseline_band_queries=len(baseline_queries),candidate_band_queries=len(candidate_queries),query_sequence_equal=baseline_queries==candidate_queries,changed_canvas_bands=differences,old_core_errors=a['mismatches'],interpolated_core_errors=b['mismatches'],terminal_depths_equal=a['depths']==b['depths']))
assert all(r['query_sequence_equal']for r in records),[(r['scene'],r['yaw'])for r in records if not r['query_sequence_equal']]
assert ns['metrics']['queries']%2==0 and ns['metrics']['band_differences']%2==0
report=dict(scope=__doc__,cases=len(records),queries=ns['metrics']['queries'],different_band_queries=ns['metrics']['band_differences'],paired_queries=ns['metrics']['queries']//2,differing_paired_queries=ns['metrics']['band_differences']//2,counter_scope='Raw query and difference counters count both baseline and candidate runs; paired fields divide by2.',
 changed_views=sum(bool(r['changed_canvas_bands'])for r in records),changed_canvas_bands=sum(r['changed_canvas_bands']for r in records),
 old_core_errors=sum(r['old_core_errors']for r in records),interpolated_core_errors=sum(r['interpolated_core_errors']for r in records),
 decision='Do not promote: Q16 additions alone do not preserve v49 quantization; a full exact edge/setup/depth implementation needs independent native oracle validation.',
 examples=ns['examples'],records=records)
(OUT/'report.json').write_text(json.dumps(report,indent=2)+'\n');print(json.dumps({k:v for k,v in report.items()if k not in ('records','examples')},indent=2))
