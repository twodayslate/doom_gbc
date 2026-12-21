"""Retain native portal comparisons without mixing fixed cycles and FPS."""
from pathlib import Path
import json
import numpy as np
ROOT=Path(__file__).resolve().parents[3];OUT=ROOT/'build/optimization-lab/round3/portal'
def main():
    baselines={'v54':OUT/'native/fixed9','v52':ROOT/'build/optimization-lab/round3/zero-step-official/baseline'};summary=[];cycles={}
    for candidate in sorted(OUT.iterdir()):
        report=candidate/'fixed9/report.json'
        if not report.exists():continue
        report=json.loads(report.read_text());name=candidate.name;comparisons={}
        for label,directory in baselines.items():
            reference={x['name']:x for x in json.loads((directory/'report.json').read_text())['records']};rows=[]
            for current in report['records']:
                scene=current['name'];old=reference[scene];before=np.load(directory/(scene+'.npz'));after=np.load(candidate/'fixed9'/(scene+'.npz'))
                row={'name':scene,'cycles':current['median_cycles'],'reference_cycles':old['median_cycles'],'cpu_reduction_percent':100*(1-current['median_cycles']/old['median_cycles'])};row.update({k+'_different_values':int(np.count_nonzero(before[k]!=after[k]))for k in ['canvas','depth','pixels']});rows.append(row)
            (candidate/'fixed9'/('comparison-'+label+'.json')).write_text(json.dumps(rows,indent=2)+'\n');comparisons[label]={'all_canvas_equal':all(not r['canvas_different_values']for r in rows),'all_depth_equal':all(not r['depth_different_values']for r in rows),'all_lcd_equal':all(not r['pixels_different_values']for r in rows)}
        row={'variant':name,'sha256':report['sha256'],'source_entries':sum(x['source']for x in report['records']),'source_packs':sum(x['pack']for x in report['records']),'fallbacks':sum(x['fallback']for x in report['records']),'fixed_draws':sum(len(x['costs'])for x in report['records']),'comparisons':comparisons};summary.append(row);cycles[name]={x['name']:x['median_cycles']for x in report['records']};print(json.dumps(row))
    (OUT/'iteration-fixed-summary.json').write_text(json.dumps(summary,indent=2)+'\n');(OUT/'iteration-cycle-summary.json').write_text(json.dumps(cycles,indent=2)+'\n')
if __name__=='__main__':main()
