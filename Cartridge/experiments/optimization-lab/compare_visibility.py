"""Compare exact native artifacts and measured draw-cycle deltas."""
from pathlib import Path
import argparse,hashlib,json,sys
import numpy as np
ROOT=Path(__file__).resolve().parents[2]

def compare(variants,out):
 base=ROOT/'build/optimization-lab/visibility/baseline-measure5';br=json.loads((base/'report.json').read_text());baseline={r['name']:r for r in br['records']};result=dict(baseline=br['rom'],baseline_sha256=br['sha256'],native_draws_per_scene=5,variants={})
 for name,folder in variants.items():
  folder=Path(folder);report=json.loads((folder/'report.json').read_text());records=[]
  for row in report['records']:
   scene=row['name'];b=baseline[scene];aa=np.load(base/(scene+'.npz'));bb=np.load(folder/(scene+'.npz'));equal={k:bool(np.array_equal(aa[k],bb[k]))for k in ('pixels','canvas','depth')};assert all(equal.values()),(name,scene,equal)
   assert row['source']==5 and row['pack']==5 and row['fallback']==0
   records.append(dict(scene=scene,baseline_cycles=b['median_cycles'],cycles=row['median_cycles'],percent_change=100*(row['median_cycles']/b['median_cycles']-1),exact=equal))
  result['variants'][name]=dict(rom=report['rom'],sha256=report['sha256'],records=records,all_exact=True)
 out.write_text(json.dumps(result,indent=2)+'\n');print(json.dumps(result,indent=2));return result
if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('--variant',action='append',nargs=2);p.add_argument('--out',type=Path,default=ROOT/'build/optimization-lab/visibility/native-comparison.json');a=p.parse_args();compare(dict(a.variant),a.out)
