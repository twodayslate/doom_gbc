"""Read back emulator images and compare them on matched geometry and motion controls."""

import json
import csv
import numpy as np
from frames import shots
from score import pair, scores, difference, surfaces, save
from encode import D, inputs, GROUPS
from route import route

TAGS = [
    "plain",
    "mixed",
    "bold",
    "fine",
    "joint",
    "calm",
    "lit",
    "contrast",
    "stream",
    "trim",
    "rails",
    "detail",
]
RUNS = ["mixed", "joint", "calm", "lit", "contrast", "trim", "rails"]


def views():
    src = np.load(D / "audit-source.npz")
    refs = [r for r in shots()[0] if r.background]
    assert [s.name for s in refs] == list(src["groups"])
    with np.load(D.parent / "column-width/Glide-frames.npz") as old:
        base = np.stack([old[s.name] for s in refs])
    rgb = dict(Glide=base)
    for tag in TAGS:
        actual = np.load(D / "transport" / tag / "frames.npz")["frames"]
        assert np.array_equal(actual, np.load(D / (tag + "-estimate.npz"))["frames"])
        rgb[tag] = actual
    return refs, rgb


def assess():
    refs, actual = views()
    table = []
    summary = []
    for tag, frames in actual.items():
        group = []
        for s, a in zip(refs, frames, strict=True):
            p = pair(s.pc, a, "pc-4x4")[0]
            edge = dict(surfaces(s.labels))["boundary"]
            d = difference(p, a)
            group.append(
                dict(
                    name=s.name,
                    tag=tag,
                    **scores(p, a),
                    boundary=int(edge.sum()),
                    edge_hits=int((d[edge] <= 2).sum()),
                )
            )
        table.extend(group)
        summary.append(
            dict(
                tag=tag,
                views=len(group),
                **{
                    k: float(np.mean([r[k] for r in group]))
                    for k in ("match_pct", "exact555_pct", "mae", "mirror_pct")
                },
                passes=sum(r["pass50"] for r in group),
                boundary_match=100
                * sum(r["edge_hits"] for r in group)
                / sum(r["boundary"] for r in group),
                rooms=np.mean([r["match_pct"] for r in group[:7]]),
            )
        )
    assert (
        summary[0]["passes"] == 13 and abs(summary[0]["match_pct"] - 31.16539) < 0.00001
    )
    save(D / "accuracy.csv", summary)
    save(D / "scenes.csv", table)
    # Original projection as the fixed source for motion stability. Ignore edits
    # where the projected color really did move by more than four levels of 255.
    source = inputs(GROUPS)[0][route()]
    motion = []
    for tag in ("Glide", "mixed", "joint", "calm", "trim", "rails", "stream", "detail"):
        f = (
            D / "before-move.npz"
            if tag == "Glide"
            else D / "transport" / (tag + "-move") / "frames.npz"
        )
        movie = np.load(f)["frames"]
        assert movie.shape == source.shape
        for i, name in enumerate(["walk", "entry", "stairs", "computer", "zigzag"]):
            span = slice(48 * i, 48 * (i + 1))

            def delta(t):
                return np.abs(np.diff(t[span].astype("i2"), axis=0)).max(-1)

            quiet = delta(source) <= 4
            change = delta(movie)
            motion.append(
                dict(
                    tag=tag,
                    group=name,
                    frames=48,
                    quiet=int(quiet.sum()),
                    flashes=int((change[quiet] >= 24).sum()),
                    jump_pct=100 * (change[quiet] >= 24).mean(),
                    relative_mae=np.abs(movie[span].astype("i2") - source[span]).mean(),
                )
            )
    save(D / "stability.csv", motion)
    live = []
    for tag in RUNS:
        with (D / "live" / tag / "timing.csv").open() as f:
            for row in csv.DictReader(f):
                if row["tag"] != "shared" and tag != "mixed":
                    continue
                if row["test"] in ("forward", "attack"):
                    continue
                if row["tag"] == "shared":
                    assert row["hits"] == row["draws"] and row["overflow"] == "0"
                    row["tag"] = tag
                live.append(row)
        assert (D / "live" / tag / "checks.csv").read_bytes() == (
            D / "live/mixed/checks.csv"
        ).read_bytes()
    save(D / "timing.csv", live)
    transport = []
    for tag in TAGS + [
        "mixed-move",
        "joint-move",
        "calm-move",
        "trim-move",
        "rails-move",
        "stream-move",
        "detail-move",
    ]:
        rec = json.loads((D / "transport" / tag / "summary.json").read_text())
        assert rec["wrong_pixels"] == 0
        transport.append(dict(tag=tag, **rec))
    save(D / "transfer.csv", transport)
    results = []
    for area in GROUPS[:-1]:
        for storage in ("shared", "local"):
            key = f"{area}-{storage}"
            folder = D / "pan" / key
            rec = json.loads((folder / "summary.json").read_text())
            strip = np.load(D / (key + "-strip.npz"))["strip"]
            captured = np.load(folder / "frames.npz")["frames"]
            assert rec["wrong_pixels"] == 0 and len(captured) == 320
            for i, frame in enumerate(captured):
                assert np.array_equal(frame, strip[:, (np.arange(160) + 2 * i) % 640])
            results.append(dict(area=area, storage=storage, **rec))
    save(D / "scroll.csv", results)


if __name__ == "__main__":
    assess()
