"""Compare real completed native fixed draws, without treating draw time as FPS."""
from pathlib import Path
import argparse,json,hashlib
import numpy as np
p=argparse.ArgumentParser();p.add_argument('candidate',type=Path);p.add_argument('--baseline',type=Path,default=Path('build/optimization-lab/round2/retained-v52/measure'));a=p.parse_args()
b=json.loads((a.baseline/'report.json').read_text());c=json.loads((a.candidate/'report.json').read_text());rows=[]
for old,new in zip(b['records'],c['records']):
 assert old['name']==new['name'];name=old['name'];x=np.load(a.baseline/(name+'.npz'));y=np.load(a.candidate/(name+'.npz'))
 row=dict(name=name,before_cycles=old['median_cycles'],after_cycles=new['median_cycles'],draw_reduction_percent=100*(1-new['median_cycles']/old['median_cycles']),arrays={k:dict(equal=bool(np.array_equal(x[k],y[k])),changed_values=int(np.count_nonzero(x[k]!=y[k])))for k in ['canvas','depth','pixels']});rows.append(row)
r=dict(baseline_rom_sha256=b['sha256'],candidate_rom_sha256=c['sha256'],method=__doc__,records=rows);(a.candidate/'comparison.json').write_text(json.dumps(r,indent=2)+'\n');print(json.dumps(r,indent=2))
