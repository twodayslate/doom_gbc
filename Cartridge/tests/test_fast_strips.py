"""Observe actual hardware OAM on each LCD refresh of a congested encounter."""
from pathlib import Path
from benchmark_combat import Camera, Mission, Wad, encounter
import argparse, json, math, hashlib
from collections import Counter

def run(rom, wad, target):
    data=rom.read_bytes()
    out=[]
    for n in range(1,10):
        level=Mission(data,Wad(wad),n)
        i,j,x,y,_=encounter(level)
        tx,ty=level.actors[i][:2]
        yaw=round(math.atan2(ty-y,tx-x)*256/math.tau)%256
        cam=Camera(data,level,n,sound=True,readiness_refreshes=900)
        try:
            gb=cam.view(x,y,yaw,5)
            gb.button_press("a")
            m=gb.memory
            last=None
            changes=positions=over=peak=count=events=0
            for frame in range(300):
                gb.tick(1,True)
                if m[0xc1a4]!=1: break
                events+=1
                oam=bytes(m[0xfe00:0xfea0])
                if last==oam: continue
                last=oam
                changes+=1
                lines=Counter()
                for top in oam[::4]:
                    if 0<top<160:
                        lines.update(range(max(0,top-16),min(144,top)))
                count=max(count,sum(0<v<160 for v in oam[::4]))
                high=max(lines.values(),default=0)
                peak=max(peak,high)
                over+=int(high>10)
                positions+=len(lines)
            out.append(dict(mission=n,refreshes=events,different_layouts=changes,
                            positions=positions,peak_line=peak,peak_objects=count,
                            over_budget=over,shots=50-m[0xc19d],overflow=m[0xcd18]))
            print(n,events,changes,peak,count,over,flush=True)
        finally:
            cam.gb.stop(save=False)
    target.write_text(json.dumps(dict(sha256=hashlib.sha256(data).hexdigest(),rows=out),indent=2)+'\n')
    assert all(not r["over_budget"] and not r["overflow"] and r["shots"]>0 for r in out)

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    for name in ('rom','wad','output'):p.add_argument('--'+name,type=Path,required=True)
    a=p.parse_args()
    run(a.rom,a.wad,a.output)
