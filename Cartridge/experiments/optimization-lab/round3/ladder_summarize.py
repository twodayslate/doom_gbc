"""Validate and summarize the bounded native ladder receipts."""
from pathlib import Path
import collections,hashlib,json
R=Path(__file__).resolve().parents[3];O=R/'build/optimization-lab/round3/ladder'
d=json.loads((O/'measurement.json').read_text())['records']
u=json.loads((O/'measurement-unprofiled.json').read_text())['records']
h=json.loads((O/'measurement-empty-host-sound-off.json').read_text())['records']
common=['frames','elapsed_cycles','before','after','changed_frames','publications']
checks=[]
for kind,controls in [('observer-free',u),('host-APU-disabled',h)]:
 for r in controls:
  base=next(a for a in d if a['fixture']==r['fixture']and a['mode']==r['mode'])
  fields=common+(['exclusive_cycles','calls','completed']if kind=='host-APU-disabled'else[])
  matching={k:r[k]==base[k]for k in fields};assert all(matching.values()),(kind,r['fixture'],r['mode'],matching)
  checks.append(dict(control=kind,fixture=r['fixture'],mode=r['mode'],matching=matching))
for r in d:
 assert not r['failures']and not r['cleanup_failures'];assert set(r['source_returns'])=={1}
 assert r['before']['position']==r['after']['position']==[1856,1616]
 assert r['before']['IE']==r['after']['IE']==5 and r['before']['TAC']==r['after']['TAC']==7
 assert 52<=r['after']['command_write']-r['before']['command_write']<=53
 assert not r['after']['command_overflow'];assert sum(r['exclusive_cycles'].values())==r['elapsed_cycles']
for i in range(0,len(d),3):
 a=d[i];assert all(all(b[k]==a[k]for k in common+['exclusive_cycles','calls','completed'])for b in d[i:i+3])
rows=[]
for r in d[::3]:
 e=r['exclusive_cycles'];p=r['exclusive_percent'];ir=r['inclusive_cycles']['irq.timer']
 rows.append(dict(fixture=r['fixture'],mode=r['mode'],elapsed_cycles=r['elapsed_cycles'],seconds=r['seconds'],distinct_frames=r['changed_frames'],publications=r['publications'],distinct_fps=r['visible_fps'],publication_fps=r['publication_fps'],longest_hold_refreshes=r['longest_hold_refreshes'],cycles_per_publication=r['elapsed_cycles']/r['publications'],target30_budget_ratio=r['elapsed_cycles']/r['publications']/(8388608/30),exclusive_cycles=e,exclusive_percent=p,timer_irq_mean_cycles=sum(ir)/len(ir),source_completed=r['completed']['_render_source_bsp'],timer_entered=r['calls']['irq.timer'],timer_completed=r['completed']['irq.timer'],vblank_completed=r['completed']['irq.vblank'],pending_at_end=r['after']['command_write']-r['after']['command_read'],open_at_stop=r['open_at_stop']))
summary=dict(baseline_rom_sha256='a452ce42c4794df8799f059673def8a4a7d672172a2d0cd684fa4056f092a9ea',primary_trials=len(d),control_trials=len(checks),refreshes_per_trial=90,all_three_repeats_exact=True,all_controls_exact=True,native_source_completed=sum(r['completed']['_render_source_bsp']for r in d),native_source_fallbacks=0,timer_entries=sum(r['calls']['irq.timer']for r in d),timer_completions=sum(r['completed']['irq.timer']for r in d),vblank_completions=sum(r['completed']['irq.vblank']for r in d),target30_budget_cycles=8388608/30,rows=rows,controls=checks)
(O/'summary.json').write_text(json.dumps(summary,indent=2)+'\n');(O/'noninterference.json').write_text(json.dumps(dict(all_exact=True,comparisons=checks),indent=2)+'\n')
lines=['|Fixture|Audio|Distinct FPS|Published FPS|Source %|Pack %|Timer IRQ %|VBlank %|Longest hold (LCD refreshes)|','|---|---|---:|---:|---:|---:|---:|---:|---:|']
for r in rows:
 p=r['exclusive_percent'];lines.append('|'+ '|'.join([r['fixture'],r['mode'],f"{r['distinct_fps']:.2f}",f"{r['publication_fps']:.2f}",f"{p['render.source']:.2f}",f"{p['presentation.pack']:.2f}",f"{p['irq.timer']:.2f}",f"{p['irq.vblank']:.2f}",str(r['longest_hold_refreshes'])])+'|')
(O/'summary-table.md').write_text('\n'.join(lines)+'\n');print('\n'.join(lines));print(json.dumps({k:v for k,v in summary.items()if k not in ['rows','controls']},indent=2))
