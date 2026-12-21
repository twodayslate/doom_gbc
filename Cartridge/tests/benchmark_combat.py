"""Measure sound-on live fights with repeated inputs at the same encounter on each map.

Camera.view selects a starting location and quality, then plays with normal AI and
damage. No health locks, forced redraws, or object changes during measurement.
Only the optional control runs remove enemies at mission load. A page flip is
a world publication, not necessarily a new viewpoint. The LCD count excludes
the HUD but includes visible sprite, palette, and weapon animation changes.
"""
import argparse
import csv
import hashlib
import math
from pathlib import Path
from statistics import median

from benchmark_engine import queue_state
from benchmark_fps import REFRESH_HZ
from test_episode_consistency import Camera, Mission, Wad, encounter


def measure(gb, keys, refreshes):
    m = gb.memory
    assert m[0xc1a4] == 1 and m[0xc2fe] == 0 and m[0xc198] == 1
    screen = gb.screen.ndarray[:112].tobytes()
    page = m[0xff40] & 8
    ammo = m[0xc19d]
    hp = m[0xc19b]
    yaw = m[0xc197]
    initial = queue_state(gb)
    peak = initial["pending"]
    flips = shots = 0
    changed = [0]
    first_shot = first_turn = None
    for key in keys:
        gb.button_press(key)
    for f in range(1, refreshes + 1):
        gb.tick(1, True)
        if m[0xc1a4] != 1:
            break
        if (m[0xff40] & 8) != page:
            page = m[0xff40] & 8
            flips += 1
        now = gb.screen.ndarray[:112].tobytes()
        if now != screen:
            changed.append(f)
            screen = now
        peak = max(peak, queue_state(gb)["pending"])
        if m[0xc19d] < ammo:
            shots += ammo - m[0xc19d]
            first_shot = first_shot or f
        ammo = m[0xc19d]
        if m[0xc197] != yaw:
            first_turn = first_turn or f
    for key in keys:
        gb.button_release(key)
    duration = f if m[0xc1a4] == 1 else f-1
    assert duration > 0
    seconds = duration / REFRESH_HZ
    hold = max(b-a for a,b in zip(changed, changed[1:]+[duration]))
    final = queue_state(gb)
    return dict(frames=duration, LCD_fps=round((len(changed)-1)/seconds,3),
                world_fps=round(flips/seconds,3), longest_hold_ms=round(1000*hold/REFRESH_HZ),
                shots=shots, first_ammo_drop_ms=round(1000*first_shot/REFRESH_HZ) if first_shot else None,
                first_yaw_change_ms=round(1000*first_turn/REFRESH_HZ) if first_turn else None,
                hp_start=hp, hp_end=m[0xc19b], initial_queue=initial["pending"], peak_queue=peak,
                final_queue=final["pending"], overflow=final["overflow"], end_mode=m[0xc1a4])


def main(a):
    data = a.rom.read_bytes()
    a.out.mkdir(parents=True, exist_ok=True)
    print(a.rom, hashlib.sha256(data).hexdigest(), a.refreshes, "refreshes per route")
    rows = []
    for n in a.missions:
        mission = Mission(data, Wad(a.wad), n)
        i, j, x, y, _ = encounter(mission)
        # Face one member of each pair so that stationary fire has a target.
        tx, ty = mission.actors[i][:2]
        yaw = round(math.atan2(ty-y, tx-x)*256/math.tau) % 256
        enemies = [k for k, actor in enumerate(mission.actors) if actor[2] < 6]
        for mode in a.modes:
            for active in ([True, False] if a.control else [True]):
                for route in ("right", "a", "right+a", "left", "left+a"):
                    # Boot separately to avoid restoring a state inside a banked draw.
                    camera = Camera(data, mission, n, sound=True, readiness_refreshes=900)
                    try:
                        gb = camera.view(x,y,yaw,mode,hidden=() if active else enemies)
                        assert gb.memory[0xc2ff] == mode
                        if route == "right":
                            gb.screen.image.save(a.out / f"m{n}-q{mode}-{'live' if active else 'control'}.png")
                        row = dict(mission=n,quality=mode,enemies=active,route=route,x=x,y=y,yaw=yaw,
                                   first_enemy=i,second_enemy=j)
                        row.update(measure(gb,route.split("+"),a.refreshes))
                        rows.append(row)
                    finally:
                        camera.gb.stop(save=False)
                print(n,mode,active,[(r["route"],r["LCD_fps"],r["shots"],r["hp_end"]) for r in rows[-5:]],flush=True)
        with (a.out / "results.csv").open("w", newline="") as stream:
            w = csv.DictWriter(stream, fieldnames=list(rows[0]))
            w.writeheader()
            w.writerows(rows)
    for mode in a.modes:
        for active in ([True, False] if a.control else [True]):
            for action in ("turn","fire","both"):
                selected = [r for r in rows if r["quality"] == mode and r["enemies"] == active and
                            ("both" if "+" in r["route"] else "fire" if r["route"] == "a" else "turn") == action]
                selected = [r for r in selected if r["frames"] == a.refreshes and r["end_mode"] == 1]
                if not selected:
                    continue
                print(mode,active,action,len(selected), {k:median(r[k] for r in selected) for k in
                      ("LCD_fps","world_fps","shots","longest_hold_ms","peak_queue")})


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--rom",required=True,type=Path)
    p.add_argument("--wad",required=True,type=Path)
    p.add_argument("--out",required=True,type=Path)
    p.add_argument("--refreshes",default=300,type=int)
    p.add_argument("--missions",type=int,nargs="+",default=list(range(1,10)))
    p.add_argument("--modes",type=int,nargs="+",choices=(0,1,3,5),default=[1,3,0,5])
    p.add_argument("--control",action="store_true",help="Repeat with enemies removed.")
    main(p.parse_args())
