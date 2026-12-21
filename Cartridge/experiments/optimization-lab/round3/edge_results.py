"""Aggregate exact-edge experiments; no production edits or promotion."""
from pathlib import Path
import json
import numpy as np
ROOT=Path(__file__).resolve().parents[3];OUT=ROOT/'build/optimization-lab/round3/edge-summary';OUT.mkdir(parents=True,exist_ok=True)
old=ROOT/'build/optimization-lab/round2/retained-v52/measure'
baseline={r['name']:r for r in json.loads((old/'report.json').read_text())['records']}
variants=['edge-renderer','edge-const-renderer','edge-const-depth-renderer']
reports={v:{r['name']:r for r in json.loads((ROOT/'build/optimization-lab/round3'/v/'measure/report.json').read_text())['records']}for v in variants}
records=[]
for name,b in baseline.items():
 ref=np.load(old/(name+'.npz'));physical=np.load(ROOT/'build/optimization-lab/round3/edge-renderer/measure'/(name+'.npz'))
 row=dict(name=name,v52_cycles=b['median_cycles'],physical_differences_vs_v52={k:int(np.count_nonzero(ref[k]!=physical[k]))for k in['canvas','depth','pixels']},variants={})
 for variant in variants:
  r=reports[variant][name];a=np.load(ROOT/'build/optimization-lab/round3'/variant/'measure'/(name+'.npz'))
  identical={k:bool(np.array_equal(a[k],physical[k]))for k in['canvas','depth','pixels']};assert all(identical.values())
  row['variants'][variant]=dict(cycles=r['median_cycles'],cost_change_percent=100*(r['median_cycles']/b['median_cycles']-1),arrays_identical_to_first_physical=identical,accepted_draws=len(r['costs']),source=r['source'],pack=r['pack'],fallback=r['fallback'])
 records.append(row)
old_boundary=json.loads((ROOT/'build/optimization-lab/round2/retained-v52/boundary-v52.json').read_text())['records'];new_boundary=json.loads((ROOT/'build/optimization-lab/round3/edge-renderer/boundaries.json').read_text())['records'];assert len(old_boundary)==len(new_boundary)==636
boundary=dict(cases=636,old_source=sum(r.get('result')=='source'for r in old_boundary),new_source=sum(r.get('result')=='source'for r in new_boundary),status_differences=sum(a.get('result')!=b.get('result')for a,b in zip(old_boundary,new_boundary)),changed_published_source_canvas=sum(a.get('canvas_sha256')!=b.get('canvas_sha256')for a,b in zip(old_boundary,new_boundary)if b.get('result')=='source'),old_analytic_core_errors=sum(r.get('core_errors',0)for r in old_boundary),new_analytic_core_errors=sum(r.get('core_errors',0)for r in new_boundary),newly_worse=[dict(line=b['line'],pose=b['pose'],before=a.get('core_errors',0),after=b.get('core_errors',0))for a,b in zip(old_boundary,new_boundary)if b.get('core_errors',0)>a.get('core_errors',0)])
result=dict(status='Native physical-edge correctness supported in tested domain; reject these DDA implementations for performance promotion',baseline='Official v52 a452ce42…9ea, exact fixed-view harness and same sound/actor-free conditions.',records=records,boundary=boundary,limitations=['Physical band-center edges intentionally differ from legacy depth/pixel rounding; output identity with v52 is not a fidelity gate.','All45accepted draws per variant contain a source entry, one pack and no fallback. These fixed-draw cycles exclude finish/publication/full simulation and are not gameplay FPS.','Original-PC boundary disagreement scope and kernel/PCM limitations are retained in their separate receipts.'])
(OUT/'report.json').write_text(json.dumps(result,indent=2)+'\n')
print(json.dumps(result,indent=2))
