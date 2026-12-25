"""Emulated LCD updates, page flips and checks on matched input. No hooks in timing runs."""

import csv
import io
import sys
from collections import Counter
from concurrent.futures import ProcessPoolExecutor

from scene import Camera, D, hook, m, points, raw  # isort: skip
from benchmark_combat import REFRESH_HZ
from benchmark_engine import queue_state
from pyboy import PyBoy
from test_cartridge import position

runs = [
    ("entry", 192, "right", 300),
    ("entry", 192, "up", 120),
    ("entry", 192, "shuttle", 340),
    ("computer", 14, "right+a", 300),
    ("computer", 14, "left+a", 300),
    ("computer", 14, "up+a", 300),
    ("computer", 14, "up+right", 300),
    ("stairs", 64, "right", 300),
    ("pool", 61, "right", 300),
    ("zigzag", 28, "right+a", 300),
    ("zigzag", 28, "up", 90),
    ("east", 129, "right", 300),
    ("door", 0, "left", 300),
    ("use", 0, "up+b", 96),
    ("replay", 0, "level", 1209),
    ("computer", 14, "up+a", 109),
]
route = [
    ("up", 78),
    ("", 30),
    ("right", 48),
    ("", 30),
    ("up", 80),
    ("", 32),
    ("left", 48),
    ("", 32),
    ("up", 155),
    ("", 32),
    ("right", 48),
    ("", 36),
    ("up", 44),
    ("", 32),
    ("b", 7),
    ("", 47),
    ("up+a", 95),
    ("a", 90),
    ("", 40),
    ("left+a", 15),
    ("a", 145),
    ("", 45),
]


def rom(tag):
    return raw if tag == "v84" else (D / (tag + ".gbc")).read_bytes()


def game(data, name, angle, hidden=False):
    if name == "replay":
        gb = PyBoy(io.BytesIO(data), window="null", sound_emulated=True, cgb=True)
        gb.set_emulation_speed(0)
        gb.tick(240, True)
        gb.button("start", 9)
        gb.tick(249, True)
        return gb
    cam = Camera(data, m, 1, sound=True, readiness_refreshes=900)
    x, y = (2300, 496) if name == "use" else points[name]
    return cam.view(x, y, angle, 5, hidden=range(m.objects) if hidden else ())


def script(pair):
    name, yaw, keys, n = pair
    if name == "replay":
        seq = [k for k, t in route for _ in range(t)]
        assert len(seq) == n
        return seq
    if keys == "shuttle":
        return [("up" if f % 68 < 34 else "down") for f in range(n)]
    return [keys] * n


def steps(gb, s):
    held = set()
    for i, ks in enumerate(s, 1):
        new = set(ks.split("+")) if ks else set()
        for k in sorted(held - new):
            gb.button_release(k)
        for k in sorted(new - held):
            gb.button_press(k)
        held = new
        gb.tick(1, True)
        if gb.memory[0xC1A4] != 1:
            break
        yield i


def run(args):
    tag, i, profile = args
    name, angle, keys, duration = runs[i]
    gb = game(rom(tag), name, angle)
    r = gb.memory
    assert r[0xC1A4] == 1
    taps = Counter()
    hit = [False]

    def start(r):
        hit[0] = True

    def fail(r):
        hit[0] = False

    def end(r):
        taps["draw"] += 1
        taps["hit"] += hit[0] and tag != "v84"
        hit[0] = False

    if profile:
        hook(gb, 0xEB7A9C, start)
        hook(gb, "_render_source_bsp", fail)
        hook(gb, "_project_masked_faces", end)
    try:
        last_pose = (*position(gb), r[0xC197])
        last_move = 0
        last = gb.screen.ndarray[:112].tobytes()
        changes = [0]
        world = [0]
        page = r[0xFF40] & 8
        ammo = r[0xC19D]
        doors = set()
        shots = 0
        peak = 0
        t = 0
        overflow = 0
        for t in steps(gb, script(runs[i])):
            pose = (*position(gb), r[0xC197])
            if pose != last_pose:
                last_move = t
            last_pose = pose
            image = gb.screen.ndarray[:112].tobytes()
            if image != last:
                changes.append(t)
            last = image
            if r[0xFF40] & 8 != page:
                world.append(t)
            page = r[0xFF40] & 8
            doors.add(r[0xC521])
            shots += max(0, ammo - r[0xC19D])
            ammo = r[0xC19D]
            overflow |= r[0xCD18]
            peak = max(peak, queue_state(gb)["pending"])
        assert t == duration, (name, keys, t)
        f = REFRESH_HZ / t
        bg_hold = max(b - a for a, b in zip(world, world[1:] + [t]))
        result = dict(
            build=tag,
            scene=name,
            keys=keys,
            refreshes=t,
            lcd=round(f * (len(changes) - 1), 2),
            world=round(f * (len(world) - 1), 2),
            world_hold=round(bg_hold * 1000 / REFRESH_HZ),
            last_move=last_move,
            last_flip=world[-1],
            shots=shots,
            health=r[0xC19B],
            door_states=len(doors),
            x=position(gb)[0],
            y=position(gb)[1],
            yaw=r[0xC197],
            peak=peak,
            overflow=overflow,
            hits=taps["hit"],
            draws=taps["draw"],
        )
        assert not result["overflow"]
        return result
    finally:
        gb.stop(save=False)


if __name__ == "__main__":
    tags = sys.argv[1:]
    with ProcessPoolExecutor(max_workers=4) as pool:
        for tag in tags:
            main = list(pool.map(run, [(tag, i, False) for i in range(len(runs))]))
            more = list(pool.map(run, [(tag, i, True) for i in range(len(runs))]))
            with (D / (tag + ".csv")).open("w") as out:
                f = csv.DictWriter(out, fieldnames=list(main[0]), lineterminator="\n")
                f.writeheader()
                for a, b in zip(main, more):
                    a.update(hits=b["hits"], draws=b["draws"])
                    f.writerow(a)
                    print(
                        tag,
                        a["scene"],
                        a["keys"],
                        a["lcd"],
                        a["world"],
                        a["hits"],
                        a["draws"],
                        a["x"],
                        a["y"],
                        a["shots"],
                        flush=True,
                    )
