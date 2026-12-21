"""Compare compact geometry screenshots, center depths, grid and sampled game inputs to the full project."""
from pathlib import Path
import numpy as np
import hashlib,json,sys
sys.path.insert(0,'tests')
from benchmark_engine import Camera,Mission,Wad,position,measure,finish_pages
from test_episode_consistency import encounter
root=Path('build/optimization-lab/round4')
wad=Wad(root/'geometry-fixture.wad')
a=Path('build/doom-rapid-geometry-v57.gbc').read_bytes()
b=Path(sys.argv[1]).read_bytes()
report=dict(first=hashlib.sha256(a).hexdigest(),second=hashlib.sha256(b).hexdigest(),fixed=[],maps=[])
for path in sorted((root/'v57/frames').glob('*-capture.npz')):
    with np.load(path) as x,np.load(root/'small/frames'/path.name) as y:
        diff={key:int((x[key]!=y[key]).sum()) for key in ('canvas','lcd','depths')}
        report['fixed'].append(dict(scene=path.name,delta=diff))
        assert not any(diff.values()),(path.name,diff)
for i in range(1,10):
    x=Mission(a,wad,i)
    y=Mission(b,wad,i)
    assert np.array_equal(x.grid,y.grid) and x.records==y.records and x.actors==y.actors and x.native==y.native
    cameras=[Camera(raw,m,i,sound=True,readiness_refreshes=900) for raw,m in [(a,x),(b,y)]]
    try:
        _,_,px,py,yaw=encounter(x)
        gb=[c.view(px,py,yaw,1,geometry=True) for c in cameras]
        for machine in gb:finish_pages(machine)
        for stage,key,n in [('still',None,30),('walk','up',72),('back','down',72),('turn','right',60)]:
            items=[]
            for machine in gb:
                if key:
                    machine.button_press(key)
                    machine.tick(n,True)
                    machine.button_release(key)
                machine.tick(90,True)
                items.append(dict(position=list(position(machine)),yaw=machine.memory[0xc197],frame=hashlib.sha256(machine.screen.ndarray[:112].tobytes()).hexdigest(),mode=machine.memory[0xc1a4]))
            assert all(row['mode']==1 for row in items)
            report['maps'].append(dict(mission=i,stage=stage,identical=items[0]==items[1],states=items))
    finally:
        for c in cameras:c.gb.stop(save=False)
(root/'small/compare.json').write_text(json.dumps(report,indent=2)+'\n')
print('All seven fixed camera comparisons matched. Identical timed states:',sum(r['identical'] for r in report['maps']),'of',len(report['maps']))
