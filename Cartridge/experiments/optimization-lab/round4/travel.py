"""Retain the actual movement, page history and audio state during travel."""
import json,hashlib,sys
from pathlib import Path
sys.path.insert(0,'tests')
from benchmark_engine import Camera,Wad,Mission,position,measure,finish_pages
from benchmark_fps import REFRESH_HZ
out=Path('build/optimization-lab/round4')/sys.argv[1]
rom=Path(sys.argv[2]) if len(sys.argv)>2 else out/'diagnostic.gbc'
data=rom.read_bytes()
m=Mission(data,Wad(out.parent/'geometry-fixture.wad'),1)
c=Camera(data,m,1,sound=True,readiness_refreshes=900)
records=[]
try:
    for name,x,y,yaw,opened,k,n in [
        ('door-approach',1460,-2496,0,(4,),'up',72),
        ('door-turn',1460,-2496,0,(4,),'right',360),
        ('door-operate',1500,-2496,0,(),'b+up',96),
        ('stairs-down',84,-3264,128,(),'down',144),
        ('stairs-up',770,-3264,128,(),'up',108),
        ('stairs-ascent',480,-3232,128,(),'up',96),
        ('stairs-facing-down',84,-3264,0,(),'up',120),
    ]:
        gb=c.view(x-m.ox,m.oy-y,yaw,1,opened=opened,geometry=True)
        gb.tick(90,True)
        assert gb.memory[0xc2fe]==1 and gb.memory[0xc102:0xc104]==[0,0]
        start=position(gb)
        ceiling=gb.memory[0xc521]
        record=measure(gb,k,n,True)
        record.update(scene=name,start=list(start),end=list(position(gb)),key=k,door_ceiling=[ceiling,gb.memory[0xc521]])
        records.append(record)
        print(name,round(record['changed_lcd_fps'],2),round(record['world_fps'],2),record['longest_lcd_hold_refreshes'],record['queue_high_water'],record['queue_final']['overflow'],start,position(gb),record['door_ceiling'],flush=True)
finally:
    c.gb.stop(save=False)
(out/'travel.json').write_text(json.dumps(dict(rom=str(rom),sha256=hashlib.sha256(data).hexdigest(),records=records),indent=2)+'\n')
