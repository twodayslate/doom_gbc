"""Remove table answers independently in memory. No writes to ROM files.

The reader cost remains in every control. This isolates the value of its
answers, not the net speed compared to a build without a lookup at all.
"""
from argparse import ArgumentParser
import csv
import math
from pathlib import Path
from statistics import median
from benchmark_combat import Camera, Mission, Wad, encounter, measure


def force_live(rom,bank,count):
    end=(bank+1)*16384
    pointers=rom[end-2*count:end]
    pos=min(int.from_bytes(pointers[k:k+2],"little") for k in range(0,len(pointers),2))
    start=(bank-1)*16384+pos
    assert bank*16384<=start<end-2*count
    rom[start:end-2*count]=bytes(end-2*count-start)


def main(args):
    data=args.rom.read_bytes()
    rows=[]
    for n in range(1,10):
        m=Mission(data,Wad(args.wad),n)
        i,j,x,y,_=encounter(m)
        tx,ty=m.actors[i][:2]
        yaw=round(math.atan2(ty-y,tx-x)*256/math.tau)%256
        for variant in ("neither","movement","visibility","both"):
            raw=bytearray(data)
            if variant in ("neither","movement"):
                force_live(raw,274+n-1,len(m.native))
            if variant in ("neither","visibility"):
                force_live(raw,440+n-1,m.grid.size//64)
            for turn in ("left","right"):
                cam=Camera(bytes(raw),m,n,sound=True,readiness_refreshes=900)
                try:
                    gb=cam.view(x,y,yaw,5)
                    row=dict(mission=n,variant=variant,route=turn+"+a")
                    row.update(measure(gb,[turn,"a"],300))
                    rows.append(row)
                finally:
                    cam.gb.stop(save=False)
        print(n,[(r["variant"],r["LCD_fps"]) for r in rows[-8:]],flush=True)
    with args.output.open("w",newline="") as f:
        out=csv.DictWriter(f,fieldnames=list(rows[0]))
        out.writeheader()
        out.writerows(rows)
    for name in ("neither","movement","visibility","both"):
        items=[r for r in rows if r["variant"]==name]
        print(name,{k:median(r[k] for r in items if r[k] is not None) for k in
                    ("LCD_fps","world_fps","final_queue","longest_hold_ms","first_ammo_drop_ms")})


if __name__=="__main__":
    p=ArgumentParser(description=__doc__)
    p.add_argument("--rom",type=Path,required=True)
    p.add_argument("--wad",type=Path,required=True)
    p.add_argument("--output",type=Path,required=True)
    main(p.parse_args())
