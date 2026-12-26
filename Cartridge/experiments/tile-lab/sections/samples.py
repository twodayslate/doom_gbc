"""Collect exact v90 keys. No PC pixels or route recording enter the cache."""

import hashlib
import struct
from pathlib import Path

import numpy as np
import delta
import depth
from matrix import camera, measure, shots, VIEW_SHARED

OUT = Path("build/shared-v90/sections")
PRIOR = Path("build/shared-v90/four/P.gbc")
PREV_SHA = "c780ba6d42e7b79b19f6b42895b3072d0db8eb2b20f9f5005307f9f7755ffc91"
OLD = 324


def key_for(pose, state):
    return struct.pack("<HHBBBB", *pose, state[9])


def collect():
    stock = delta.ROM.read_bytes()
    prev = PRIOR.read_bytes()
    assert hashlib.sha256(stock).hexdigest() == delta.BASE
    assert hashlib.sha256(prev).hexdigest() == PREV_SHA
    plan = {}
    for pose, state in delta.poses(stock):
        x, y, a, _, _ = pose
        plan[x, y, a, bool(state[9])] = "prior"
    assert len(plan) == OLD
    c = camera(stock)
    try:
        fixed = [
            (s.camera[0] - c.m.ox, c.m.oy - s.camera[1], s.camera[2], bool(s.opened))
            for s in shots()[0]
            if s.background
        ]
    finally:
        c.gb.stop(save=False)
    for item in fixed:
        plan.setdefault(item, "audit")
    # P's normal controller traces are a separate set of *candidate* poses.
    # Re-render them on v90 to obtain independent scene records.
    for label, start in [("walk", (1856, 1616, 192)), ("stairs", fixed[1][:3])]:
        c = camera(prev)
        try:
            gb = c.view(*start, VIEW_SHARED)

            def see(_):
                pose, state = delta.snapshot(gb)
                plan.setdefault((*pose[:3], bool(state[9])), label)

            gb.hook_register(249, 0x4000, see, None)
            measure(gb, ["up"], 300)
        finally:
            c.gb.stop(save=False)
    for label, start in [
        ("fight", fixed[6][:3]),
        ("walkway", fixed[3][:3]),
        ("offset", (1856, 1584, 192)),
    ]:
        x, y, a = start
        for i in range(256):
            plan.setdefault((x, y, (a + i) % 256, False), label)
    c = camera(stock)
    rows = {}

    def capture(_):
        key, state, _, payload = depth.snapshot(c.gb, wide=True)
        body = payload[:-560]
        assert rows.setdefault(key, (state, body)) == (state, body)

    try:
        c.gb.hook_register(249, 0x4000, capture, None)
        for i, (x, y, yaw, opened) in enumerate(plan):
            gb = c.view(x, y, yaw, VIEW_SHARED, opened=(4,) if opened else ())
            assert key_for(*delta.snapshot(gb)) in rows
            if i % 100 == 0:
                print("collected", i, "of", len(plan), flush=True)
    finally:
        c.gb.stop(save=False)
    assert len(rows) == len(plan)
    return rows, list(plan.values())


def poses(rows):
    return [(struct.unpack("<HHBBB", k[:7]), v[0]) for k, v in rows.items()]


def save(rows, groups, maps):
    keys = np.frombuffer(b"".join(rows), "u1").reshape(-1, 8)
    states = np.frombuffer(b"".join(s for s, b in rows.values()), "u1").reshape(-1, 170)
    bodies = [b for s, b in rows.values()]
    np.savez_compressed(
        OUT / "pool.npz",
        keys=keys,
        states=states,
        groups=groups,
        maps=maps,
        stream=np.frombuffer(b"".join(bodies), "u1"),
        ends=np.cumsum(list(map(len, bodies))),
    )


def load():
    with np.load(OUT / "pool.npz") as z:
        parts = np.split(z["stream"], z["ends"][:-1])
        rows = {
            k.tobytes(): (s.tobytes(), b.tobytes())
            for k, s, b in zip(z["keys"], z["states"], parts, strict=True)
        }
        assert len(rows) == len(parts)
        return rows, z["groups"], z["maps"]


def main():
    OUT.mkdir(exist_ok=True, parents=True)
    rows, groups = collect()
    print("candidates", dict(zip(*np.unique(groups, return_counts=True))), flush=True)
    maps = (
        np.array(delta.project(poses(rows)), "<u2")
        .view("u1")
        .reshape(-1, 14, 20, 2)
        .transpose(0, 3, 1, 2)
        .copy()
    )
    save(rows, groups, maps)
    check, names, frames = load()
    assert check == rows and names.tolist() == groups and np.array_equal(frames, maps)


if __name__ == "__main__":
    main()
