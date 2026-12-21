"""Replay the recorded title-to-Hangar input samples with no RAM edits or savestates."""
import argparse
import hashlib
import io
import json
from pathlib import Path
from pyboy import PyBoy
from benchmark_fps import REFRESH_HZ

def run(rom,source,dest):
    manifest=json.loads(source.read_text())
    data=rom.read_bytes()
    sha=hashlib.sha256(data).hexdigest()
    same=sha==manifest["boot"]["romSha256"]
    gb=PyBoy(io.BytesIO(data),window="null",sound_emulated=True,cgb=True)
    gb.set_emulation_speed(0)
    windows=manifest.get("windows",[(2379,2863),(2433,2863),(2528,2863),(2618,2863),(2658,2863)])
    first=min(p[0] for p in windows)
    held=set()
    bad=[]
    comparisons=0
    pictures=[]
    folder=dest.parent/dest.stem
    folder.mkdir(exist_ok=True)
    try:
        frame=manifest["boot"]["frame"]
        gb.tick(frame,True)
        for event in manifest["events"]:
            keys=set(event["buttons"])
            for key in sorted(held-keys): gb.button_release(key)
            for key in sorted(keys-held): gb.button_press(key)
            held=keys
            expected={r["frame"]:r["rgbaSha256"] for r in event["samples"]}
            for _ in range(event["frames"]):
                gb.tick(1,True)
                frame+=1
                if frame in expected:
                    comparisons+=1
                    if hashlib.sha256(gb.screen.ndarray.tobytes()).hexdigest()!=expected[frame]:
                        bad.append(frame)
                    if frame>=first: gb.screen.image.save(folder/f"{frame}.png")
                if frame>=first:
                    m=gb.memory
                    assert m[0xc1a4]==1 and m[0xc2ff]==5
                    pictures.append((frame,hashlib.sha256(gb.screen.ndarray[:112].tobytes()).hexdigest(),
                                     m[0xff40]&8,m[0xc19d],m[0xc19b],m[0xc197]))
    finally:
        gb.stop(save=False)
    report=dict(rom=rom.name,sha256=sha,source_rom=same,sample_count=comparisons,
                different_samples=bad,windows={})
    for start,end in windows:
        window=[p for p in pictures if start<=p[0]<=end]
        assert len(window)==end-start+1
        changed=[b[0] for a,b in zip(window,window[1:]) if a[1]!=b[1]]
        flips=sum(a[2]!=b[2] for a,b in zip(window,window[1:]))
        duration=(end-start)/REFRESH_HZ
        r=dict(start=start,end=end,changed=len(changed),LCD_fps=round(len(changed)/duration,3),
               world_fps=round(flips/duration,3),shots=window[0][3]-window[-1][3],
               hp=window[-1][4],longest_hold_ms=round(1000*max(b-a for a,b in zip([start]+changed,changed+[end]))/REFRESH_HZ))
        key=str(start)
        if key in report["windows"]: key=f"{start}-{end}"
        report["windows"][key]=r
    dest.write_text(json.dumps(report,indent=2)+"\n")
    print(rom.name,comparisons,len(bad),bad[:3],list(report["windows"].values())[:2])
    if same: assert not bad, "Native check diverged from the supplied samples"

if __name__=="__main__":
    a=argparse.ArgumentParser(description=__doc__)
    a.add_argument("--rom",type=Path,required=True)
    a.add_argument("--inputs",type=Path,required=True)
    a.add_argument("--output",type=Path,required=True)
    args=a.parse_args()
    run(args.rom,args.inputs,args.output)
