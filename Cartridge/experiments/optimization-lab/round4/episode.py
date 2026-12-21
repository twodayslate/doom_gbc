"""Spawn a sound-enabled native game on each map. Count only LCD changes."""
from pathlib import Path
import json,sys,hashlib,struct
sys.path.insert(0,'tests')
from benchmark_engine import Camera,Mission,Wad,position,measure,finish_pages
from test_episode_consistency import encounter
root=Path('build/optimization-lab/round4')
out=root/sys.argv[1]
rom=Path(sys.argv[2])
raw=rom.read_bytes()
report=dict(rom=str(rom),sha256=hashlib.sha256(raw).hexdigest(),physical_bytes=len(raw),
    last_non_ff_per_bank_sum=sum(len(raw[i:i+16384].rstrip(b'\xff')) for i in range(0,len(raw),16384)),records=[])
assert len(raw)==32768<<raw[0x148] and len(raw)<=8*1024*1024
assert (sum(raw[:0x14e])+sum(raw[0x150:]))%65536==int.from_bytes(raw[0x14e:0x150],'big')
for i in range(1,10):
    m=Mission(raw,Wad(root/'geometry-fixture.wad'),i)
    b,o=m.spawn
    sx,sy,syaw=struct.unpack_from('<HHB',raw,b*16384+o)
    _,_,cx,cy,cyaw=encounter(m)
    c=Camera(raw,m,i,sound=True,readiness_refreshes=900)
    try:
        for label,x,y,yaw,key,n,geometry in [('turn',sx,sy,syaw,'right',360,True),('mixed',cx,cy,cyaw,'alternateturn',180,True),('normal',sx,sy,syaw,'right',120,False)]:
            if not geometry and len(raw)<=4194304:continue
            gb=c.view(x,y,yaw,1,geometry=geometry)
            finish_pages(gb)
            assert gb.memory[0xc196]==i-1
            assert bool(gb.memory[0xc2fe])==geometry
            assert bool(gb.memory[0xc102] or gb.memory[0xc103])!=geometry
            row=measure(gb,key,n,True)
            row.update(mission=i,label=label,geometry=geometry,start=[x,y,yaw])
            report['records'].append(row)
            print(i,label,round(row['changed_lcd_fps'],2),round(row['world_fps'],2),row['queue_high_water'],row['queue_final']['overflow'],row['remained_in_play'],flush=True)
            (out/'episode.json').write_text(json.dumps(report,indent=2)+'\n')
    finally:
        c.gb.stop(save=False)
