"""Compare timing and visible changes with no hooks in the timed runs."""

import csv
import sys
import struct
import numpy as np
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from geometry import OUT, m
from scene import hook, raw, Camera, D
from bench import REFRESH_HZ as HZ, steps, script, runs, game, position


def rom(tag):
    return raw if tag == "v84" else ((D if tag == "atlas" else OUT) / (tag + ".gbc")).read_bytes()


trials = {
    "turn": (1856, 1616, 192, "right", 300),
    "forward": (1856, 1616, 192, "up", 120),
    "offset": (1820, 1600, 192, "up", 120),
    "diagonal": (1656, 1472, 221, "up", 94),
    "curve": (1856, 1616, 192, "up+left", 140),
    "water": (1856, 1232, 128, "left", 240),
    "fight": (1856, 1616, 192, "right+a", 240),
    "attack": (1856, 1616, 192, "up+a", 110),
    "replay": (0, 0, 0, "", 1209),
}


def init(tag, name):
    data = rom(tag)
    x, y, angle, keys, n = trials[name]
    if name == "replay":
        return game(data, "replay", 0), script(runs[14])
    if name in ("fight", "attack"):
        # Test fixture only. Relocate two of the existing soldiers before boot.
        # The downloadable ROMs do not change the actor table.
        data = bytearray(data)
        for i, location in [(3, (1816, 1440)), (4, (1896, 1440))]:
            assert m.actors[i][2] == 0
            struct.pack_into("<HH", data, m.thing_table + 6 * i, *location)
    cam = Camera(data, m, 1, sound=True, readiness_refreshes=900)
    return cam.view(x, y, angle, 5), [keys] * n


def bg(g):
    r = g.memory
    a = 0x9C00 if r[0xFF40] & 8 else 0x9800
    # Decode both bitplanes of all active background patterns and crop to the
    # visible window. This excludes offscreen columns and equivalent tile IDs.
    phase = r[0xFF4A] if r[0xFF4A] < 8 else 0
    width = 21 if phase else 20
    ids, attr = [
        np.asarray(r[b, a : a + 448], dtype=np.uint8).reshape(14, 32)[:, :width] for b in (0, 1)
    ]
    tiles = ids.astype(np.int16)
    if not r[0xFF40] & 16:
        tiles[tiles < 128] += 256
    tilebank = (attr >> 3) & 1
    data = np.asarray([r[b, 0x8000:0x9800] for b in (0, 1)], dtype=np.uint8).reshape(2, 384, 8, 2)
    bits = np.unpackbits(data[tilebank, tiles], axis=-1)
    pixels = bits[:, :, :, :8] + 2 * bits[:, :, :, 8:] + 4 * (attr[:, :, None, None] & 7)
    pixels = np.where((attr[:, :, None, None] & 32) > 0, pixels[:, :, :, ::-1], pixels)
    pixels = np.where((attr[:, :, None, None] & 64) > 0, pixels[:, :, ::-1, :], pixels)
    return pixels.transpose(0, 2, 1, 3).reshape(112, width * 8)[:, phase : phase + 160].tobytes()


def run(arg):
    tag, name, profile = arg
    gb, inputs = init(tag, name)
    r = gb.memory
    count = Counter()
    active = False

    def enter(r):
        nonlocal active
        active = True

    def live(r):
        nonlocal active
        active = False

    def end(r):
        nonlocal active
        count["total"] += 1
        count["hit"] += active and tag != "v84"
        active = False

    if profile:
        hook(gb, 0xEB7A9C, enter)
        hook(gb, "_render_source_bsp", live)
        hook(gb, "_project_masked_faces", end)
    try:
        last = gb.screen.ndarray[:112].tobytes()
        page = r[0xFF40] & 8
        scene = bg(gb)
        visible = [0]
        flips = [0]
        changed = [0]
        shots = overflow = t = 0
        ammo = r[0xC19D]
        for t in steps(gb, inputs):
            if profile:
                continue
            if page != r[0xFF40] & 8:
                flips.append(t)
                page = r[0xFF40] & 8
                new = bg(gb)
                if scene != new:
                    changed.append(t)
                scene = new
            img = gb.screen.ndarray[:112].tobytes()
            if img != last:
                visible.append(t)
            last = img
            overflow |= r[0xCD18]
            shots += max(0, ammo - r[0xC19D])
            ammo = r[0xC19D]
        assert t == len(inputs) and not overflow, (tag, name, t, overflow)
        if profile:
            return dict(hits=count["hit"], draws=count["total"])

        def rate(v):
            return round((len(v) - 1) * HZ / t, 2)

        return dict(
            tag=tag,
            test=name,
            ticks=t,
            pages=rate(flips),
            background=rate(changed),
            lcd=rate(visible),
            hold_ms=round(max(b - a for a, b in zip(changed, changed[1:] + [t])) * 1000 / HZ),
            shots=shots,
            hp=r[0xC19B],
            x=position(gb)[0],
            y=position(gb)[1],
            yaw=r[0xC197],
            overflow=overflow,
        )
    finally:
        gb.stop(save=False)


if __name__ == "__main__":
    with ProcessPoolExecutor(max_workers=4) as pool:
        for tag in sys.argv[1:] or ["v84", "atlas", "p32", "p64", "fine"]:
            rows = list(pool.map(run, [(tag, k, False) for k in trials]))
            profiles = list(pool.map(run, [(tag, k, True) for k in trials]))
            with (OUT / (tag + ".csv")).open("w") as out:
                for i, (row, b) in enumerate(zip(rows, profiles)):
                    row.update(b)
                    if not i:
                        w = csv.DictWriter(out, fieldnames=list(row), lineterminator="\n")
                        w.writeheader()
                    w.writerow(row)
                    print(
                        tag,
                        row["test"],
                        row["pages"],
                        row["background"],
                        row["lcd"],
                        b["hits"],
                        b["draws"],
                        flush=True,
                    )
