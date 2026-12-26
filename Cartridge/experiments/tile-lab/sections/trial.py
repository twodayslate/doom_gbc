"""Compare the paired baseline, strip / difference trials and final wet build."""

import csv
import hashlib
import numpy as np

from capture90 import ROM, capture, shots, VIEW_SHARED
from matrix import CONTROLS, metrics, play
from measure90 import camera, measure, actor_checks
from score import difference
import depth
import delta
import expand
import liquid
import route_keys
import samples
from samples import OUT, PRIOR, OLD


def save(rows, name):
    with (OUT / name).open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]), lineterminator="\n")
        w.writeheader()
        w.writerows(rows)


def expanded():
    rows, groups, maps = samples.load()
    use = [
        i
        for i, k in enumerate(rows)
        if groups[i] not in ("walkway", "offset")
        or (groups[i] == "walkway" and abs((k[4] - 28 + 128) % 256 - 128) <= 10)
    ]
    keys = list(rows)
    assert len(use) == 773
    ordered = {keys[i]: rows[keys[i]] for i in use}
    return ordered, liquid.apply(maps[use], samples.poses(ordered))


def builds():
    yield (
        "P",
        PRIOR.read_bytes(),
        expand.subset(OLD)[0],
        dict(depth=48453, maps=118952, index=6292),
    )
    rows, _, raw = expand.subset(757)
    for tag, diff, staged in [
        ("strips", False, False),
        ("delta", True, False),
        ("staged", True, True),
    ]:
        b, s = expand.build(rows, raw, differences=diff, staged=staged)
        yield tag, b, rows, s
    rows, maps = expanded()
    b, s = expand.build(rows, maps, wet=True)
    yield "expanded", b, rows, s


def route(data, name, keys, watch):
    if name not in ("offset", "zigzag", "climb"):
        return play(data, "CD", name, keys, watch)
    c = camera(data)
    try:
        if name == "offset":
            x, y, yaw = 1856, 1584, 192
        else:
            shot = [s for s in shots()[0] if s.background][3 if name == "zigzag" else 1]
            x, y, yaw = shot.camera[:3]
            x, y = x - c.m.ox, c.m.oy - y
        gb = c.view(x, y, yaw, VIEW_SHARED)
        hits = dict(start=0, depth=0, draw=0, compressed=0, bsp=0)
        if watch:

            def inc(k):
                hits[k] += 1

            for k, p in zip(
                hits,
                [depth.ENTRY, depth.HIT, (249, 0x4000), (249, delta.HIT), depth.BSP],
                strict=True,
            ):
                gb.hook_register(*p, inc, k)
        ticks = 120 if name == "climb" else 300
        row = measure(gb, keys, ticks)
        assert row["frames"] == ticks and row["end_mode"] == 1 and not row["overflow"]
        return row, hits
    finally:
        c.gb.stop(save=False)


def controls(data, tag):
    for name, keys in CONTROLS + [
        ("climb", ["up"]),
        ("offset", ["right"]),
        ("zigzag", ["right"]),
        ("curved", ["up", "right"]),
        ("reverse", ["down", "left"]),
    ]:
        row, _ = route(data, name, keys, False)
        again, counts = route(data, name, keys, True)
        assert row == again and 0 <= counts["depth"] - counts["compressed"] <= 1
        print(tag, name, row["world_fps"], counts["depth"], counts["start"], flush=True)
        yield dict(trial=tag, route=name, **row, **counts)


def pc_keys(rows):
    # Audit coordinates include open and closed versions of the same door.
    c = camera(ROM.read_bytes())
    try:
        for s in [s for s in shots()[0] if s.background]:
            x, y, yaw = s.camera[:3]
            gb = c.view(x - c.m.ox, c.m.oy - y, yaw, VIEW_SHARED, opened=s.opened)
            pose, state = delta.snapshot(gb)
            key = samples.key_for(pose, state)
            assert rows[key][0] == state
            yield key
    finally:
        c.gb.stop(save=False)


def run():
    timing, summary, images = [], [], []
    keys = list(pc_keys(expand.subset(440)[0]))
    base = None
    reference = np.load(PRIOR.with_name("reference.npz"))
    for tag, data, rows, stats in builds():
        if tag != "P":
            (OUT / (tag + ".gbc")).write_bytes(data)
        run = list(controls(data, tag))
        timing.extend(run)
        save(timing, "timing.csv")
        d = {k: np.asarray(v) for k, v in capture(False, data).items()}
        for k in ("pc", "names", "edges"):
            np.testing.assert_array_equal(d[k], reference[k])
        np.testing.assert_array_equal(d["poses"][:, :5], reference["poses"][:, :5])
        lcd = d["lcd"]
        if tag == "P":
            base = lcd
            np.testing.assert_array_equal(
                base, np.load(PRIOR.with_suffix(".npz"))["lcd"]
            )
        elif tag == "strips":
            plain = lcd
        elif tag != "expanded":
            np.testing.assert_array_equal(lcd, plain)
        actor = actor_checks(data, False)
        np.savez_compressed(OUT / (tag + ".npz"), lcd=lcd, actor=actor)
        result = dict(
            trial=tag,
            views=len(rows),
            **stats,
            **route_keys.score(rows),
            audit_hits=sum(key in rows for key in keys),
            **metrics(lcd, d["pc"], d["edges"]),
            **{r["route"]: r["world_fps"] for r in run},
            sha256=hashlib.sha256(data).hexdigest(),
        )
        for i, title in enumerate(d["names"]):
            diff = difference(lcd[i], d["pc"][i])
            mask = d["edges"][i]
            images.append(
                dict(
                    trial=tag,
                    view=title,
                    hit=int(keys[i] in rows),
                    pc=round(100 * (diff <= 2).mean(), 4),
                    exact=round(100 * (diff == 0).mean(), 4),
                    edge=round(100 * (diff[mask] <= 2).mean(), 4) if mask.any() else "",
                    changed=int((base[i] != lcd[i]).any(2).sum()),
                )
            )
        summary.append(result)
        save(images, "poses.csv")
        save(summary, "summary.csv")
        print(result, flush=True)


if __name__ == "__main__":
    run()
