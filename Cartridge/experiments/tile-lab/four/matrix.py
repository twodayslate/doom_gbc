"""Build and measure all 16 combinations on the same source ROM and inputs."""

import csv
import hashlib
import json
import struct
from pathlib import Path
import numpy as np
from capture90 import ROM, capture, VIEW_SHARED, shots
from measure90 import actor_checks, camera, speed
from benchmark_combat import measure
from score import difference
import delta
import depth
import surfaces

OUT = Path("build/shared-v90/four")
NAMES = [
    "stock",
    "S",
    "E",
    "C",
    "D",
    "SECD",
    "CD",
    "SE",
    "SC",
    "SD",
    "EC",
    "ED",
    "SEC",
    "SED",
    "SCD",
    "ECD",
]
CONTROLS = [
    ("turn", ["right"]),
    ("walk", ["up"]),
    ("early", ["up"]),
    ("fire", ["right", "a"]),
    ("fight", ["right", "a"]),
    ("stairs", ["up"]),
]


def build(name):
    raw = ROM.read_bytes()
    assert hashlib.sha256(raw).hexdigest() == delta.BASE
    buf = bytearray(raw)
    if "S" in name or "E" in name:
        surfaces.install(buf, "S" in name, "E" in name)
    if "C" in name:
        delta.apply(buf)
        buf[249 * 16384 : 249 * 16384 + 3] = struct.pack("<BH", 0xC3, delta.ENTRY)
    if "D" in name:
        depth.apply(buf)
    assert len(buf) == 8388608
    buf[334:336] = bytes(2)
    buf[334:336] = (sum(buf) & 65535).to_bytes(2, "big")
    if name == "stock":
        assert buf == raw
    return bytes(buf)


def play(data, name, route, keys, instrument=False):
    c = camera(data)
    try:
        x, y, yaw = 1856, 1616, 192
        if route in ("fight", "stairs"):
            s = [s for s in shots()[0] if s.background][6 if route == "fight" else 1]
            x, y, yaw = s.camera[:3]
            x, y = x - c.m.ox, c.m.oy - y
        gb = c.view(x, y, yaw, VIEW_SHARED)
        counts = dict(start=0, depth=0, draw=0, compressed=0, bsp=0)
        if instrument:

            def tick(key):
                counts[key] += 1

            for label, point in [
                ("start", depth.ENTRY),
                ("draw", (249, 0x4000)),
                ("compressed", (249, delta.HIT)),
                ("depth", depth.HIT),
                ("bsp", depth.BSP),
            ]:
                if (label in ("start", "depth") and "D" not in name) or (
                    label == "compressed" and "C" not in name
                ):
                    continue
                gb.hook_register(*point, tick, label)
        duration = 120 if route == "early" else 300
        row = measure(gb, keys, duration)
        assert (
            row["overflow"] == 0 and row["frames"] == duration and row["end_mode"] == 1
        ), (
            name,
            route,
            row,
        )
        return row, counts
    finally:
        c.gb.stop(save=False)


def metrics(rgb, ref, edge):
    diff = difference(rgb, ref)
    pct = (diff <= 2).mean((1, 2)) * 100
    return dict(
        pc=round(float(pct.mean()), 4),
        edge=round(100 * float((diff[edge] <= 2).mean()), 4),
        exact=round(100 * float((diff == 0).mean()), 4),
        pass50=int((pct >= 50).sum()),
    )


def save(rows, filename):
    with (OUT / filename).open("w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=rows[0], lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    summary = []
    runs = []
    poses = []
    old = None
    for name in NAMES:
        print("start", name, flush=True)
        data = build(name)
        if name in ("stock", "S", "C", "E", "D", "SECD", "CD", "SE"):
            (OUT / (name + ".gbc")).write_bytes(data)
        d = {k: np.asarray(v) for k, v in capture(False, data).items()}
        if old is None:
            old = d
            np.savez(
                OUT / "reference.npz",
                pc=d["pc"],
                edges=d["edges"],
                names=d["names"],
                poses=d["poses"],
            )
        else:
            # Last field is a light ramp, neutral on projected map hits.
            np.testing.assert_array_equal(old["poses"][:, :5], d["poses"][:, :5])
            for k in ["pc", "names", "src"]:
                np.testing.assert_array_equal(old[k], d[k])
        rgb = d["lcd"]
        if "D" in name and name != "SECD":
            partner = name.replace("D", "") or "stock"
            np.testing.assert_array_equal(rgb, np.load(OUT / (partner + ".npz"))["lcd"])
        if "C" in name and name != "C":
            np.testing.assert_array_equal(rgb[:7], np.load(OUT / "C.npz")["lcd"][:7])
        actor = actor_checks(data, False)
        np.savez(OUT / (name + ".npz"), lcd=rgb, actor=actor)
        precision = metrics(rgb, d["pc"], d["edges"])
        summary_line = dict(
            trial=name,
            **precision,
            changed=int((old["lcd"] != rgb).any((1, 2, 3)).sum()),
        )
        for i, title in enumerate(d["names"]):
            diff = difference(rgb[i], d["pc"][i])
            mask = d["edges"][i]
            poses.append(
                dict(
                    trial=name,
                    view=title,
                    match=round(100 * (diff <= 2).mean(), 4),
                    edge=round(100 * (diff[mask] <= 2).mean(), 4) if mask.any() else "",
                    different=int((old["lcd"][i] != rgb[i]).any(2).sum()),
                )
            )
        for route, keys in CONTROLS:
            row, _ = play(data, name, route, keys)
            repeat, counts = play(data, name, route, keys, True)
            assert row == repeat, (row, repeat)
            runs.append(dict(trial=name, route=route, **row, **counts))
            summary_line[route] = row["world_fps"]
        summary_line.update(
            forced=speed(data, 192), sha256=hashlib.sha256(data).hexdigest()
        )
        summary.append(summary_line)
        save(summary, "summary.csv")
        save(runs, "controller.csv")
        save(poses, "poses.csv")
        print(json.dumps(summary_line), flush=True)

    np.testing.assert_array_equal(
        np.load(OUT / "SEC.npz")["lcd"], np.load(OUT / "SECD.npz")["lcd"]
    )
    print("All 16 passed")


if __name__ == "__main__":
    main()
