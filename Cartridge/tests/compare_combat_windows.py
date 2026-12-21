"""Replay each paired turn-and-fire input for the same time on both ROMs.

Cut each pair at its first death or time limit using the previous full
duration CSVs. Never reset health or edit actors to extend a measurement.
"""
import argparse
import csv
from pathlib import Path
from statistics import median
from benchmark_combat import Camera, Mission, Wad, measure


def read(path):
    with path.open() as f:
        return {(int(r["mission"]),r["route"]):r for r in csv.DictReader(f)
                if r["quality"]=="5" and "+" in r["route"] and r["enemies"]=="True"}


def main(args):
    previous=read(args.previous_csv)
    current=read(args.current_csv)
    assert len(current)==18 and current.keys()==previous.keys()
    results=[]
    for key,row in current.items():
        old=previous[key]
        assert all(row[k]==old[k] for k in ("x","y","yaw","first_enemy","second_enemy"))
        n,route=key
        span=min(int(old["frames"]),int(row["frames"]))
        result=dict(mission=n,route=route,frames=span)
        for label,rom,r in (("old",args.previous,old),("new",args.current,row)):
            if int(r["frames"])!=span:
                raw=rom.read_bytes()
                level=Mission(raw,Wad(args.wad),n)
                cam=Camera(raw,level,n,sound=True,readiness_refreshes=900)
                try:
                    gb=cam.view(int(r["x"]),int(r["y"]),int(r["yaw"]),5)
                    r=measure(gb,route.split("+"),span)
                    assert r["frames"]==span
                finally:
                    cam.gb.stop(save=False)
            for k in ("LCD_fps","world_fps","longest_hold_ms","first_ammo_drop_ms","shots"):
                result[label+"_"+k]=r[k]
        results.append(result)
    with args.output.open("w",newline="") as f:
        out=csv.DictWriter(f,fieldnames=list(results[0]))
        out.writeheader()
        out.writerows(results)
    print("Total matched refreshes per ROM",sum(r["frames"] for r in results))
    for k in ("LCD_fps","world_fps","longest_hold_ms","first_ammo_drop_ms","shots"):
        vals=[[float(r[name+"_"+k]) for r in results if r[name+"_"+k]] for name in ("old","new")]
        print(k,*(round(median(v),3) for v in vals))
    for label in ("old","new"):
        f=sum(r["frames"] for r in results)
        print(label,"time-weighted LCD FPS",round(sum(float(r[label+"_LCD_fps"])*r["frames"] for r in results)/f,3))


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    for arg in ("previous","current","previous-csv","current-csv","wad","output"):
        p.add_argument("--"+arg,type=Path,required=True)
    main(p.parse_args())
