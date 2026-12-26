"""Compare changed scenery in emulation and estimate display-only color loss.
Run from Cartridge with the prerequisites in HEADROOM.md. Outputs are numbers only.
"""

import csv
import hashlib
import io
from pathlib import Path
import struct
from unittest.mock import patch

import numpy as np
from pyboy import PyBoy
import measure as probe
from scene import wad, Mission, Camera
from compare_fast_views import captures, references

OUT = Path("build/graphics-v89/headroom")
BLOCKS = ((8, 4), (4, 2), (2, 2), (2, 1), (1, 1))


def init(tag, name, rom):
    mode = 7 if tag == "textured-play" else 5
    data = bytearray(rom)
    m = Mission(data, wad, 1)
    x, y, angle, keys, n = probe.trials[name]
    if name == "replay":
        g = PyBoy(io.BytesIO(data), window="null", sound_emulated=True, cgb=True)
        g.set_emulation_speed(0)
        g.tick(240, True)
        if mode == 7:
            g.button("b", delay=9)
            g.tick(45, True)
        g.button("start", delay=9)
        g.tick(249, True)
        assert g.memory[0xC2FF] == mode
        return g, probe.script(probe.runs[14])
    if name in ("fight", "attack"):
        for i, loc in [(3, (1816, 1440)), (4, (1896, 1440))]:
            assert m.actors[i][2] == 0
            struct.pack_into("<HH", data, m.thing_table + 6 * i, *loc)
    cam = Camera(data, m, 1, sound=True, readiness_refreshes=900)
    return cam.view(x, y, angle, mode), [keys] * n


def benchmark(rom):
    with (OUT / "matched.csv").open("w", newline="") as file:
        writer = None
        for tag in ("textured-play", "fast", "shaded"):
            for name in probe.trials:
                if tag == "shaded":
                    r = probe.run((tag, name, False))
                else:
                    with patch.object(probe, "init", lambda t, n: init(t, n, rom)):
                        r = probe.run((tag, name, False))
                assert r["overflow"] == 0
                if writer is None:
                    writer = csv.DictWriter(file, fieldnames=list(r))
                    writer.writeheader()
                writer.writerow(r)
                print(tag, name, r["background"], r["hold_ms"])


def tiles(p):
    return (
        np.asarray(p, dtype=np.int16)
        .reshape(14, 8, 20, 8, 3)
        .transpose(0, 2, 1, 3, 4)
        .reshape(280, 64, 3)
    )


def fit(ts, ref):
    # Deterministic eight palette fit with four rounded RGB555 entries in each.
    flat = ts.reshape(-1, 3)
    bright = np.dot(flat.astype(float), [0.3, 0.59, 0.11]).reshape(280, 64).mean(1)
    groups = bright.argsort().argsort() // 35

    def round5(v):
        return (np.rint(v / 8).clip(0, 31) * 8).astype(np.int16)

    def init(c):
        u = c.reshape(-1, 3)
        return round5(np.percentile(u, [5, 35, 65, 95], axis=0))

    pal = np.stack([init(ts[groups == i]) for i in range(8)])
    best = 999
    for _ in range(8):
        ds = np.abs(ts[:, :, None, None, :] - pal[None, None, :, :, :]).sum(
            axis=-1, dtype=np.int16
        )
        group = ds.min(axis=3).sum(axis=1).argmin(axis=1)
        ids = ds[np.arange(280), :, group, :].argmin(axis=-1)
        fitted = pal[group[:, None], ids]
        score = np.abs(fitted - ref).mean()
        if score < best:
            best = score
            within = (np.abs(fitted - ref) <= 8).all(-1).mean()
            exact = ((fitted >> 3) == (ref >> 3)).all(-1).mean()
        for i in range(8):
            for j in range(4):
                sel = ts[(group[:, None] == i) & (ids == j)]
                if len(sel):
                    pal[i, j] = round5(np.median(sel, axis=0))
    return best, within, exact


def exact(a):
    """Fraction of pixels covered by eight groups of four exact RGB555 colors."""
    x = (a >> 3) @ np.array([1024, 32, 1])
    _, x = np.unique(x, return_inverse=True)
    x = x.reshape(280, 64)
    scores = np.zeros((280, x.max() + 1), np.int16)
    np.add.at(scores, (np.arange(280)[:, None], x), 1)
    best = np.zeros(280, dtype=int)
    # Greedy palette selection, then local improvement by reassigning cells.
    pals = []
    for _ in range(8):
        pal = []
        y = np.zeros(280, dtype=int)
        for _ in range(4):
            z = np.maximum(0, y[:, None] + scores - best[:, None]).sum(axis=0)
            z[pal] = -1
            k = z.argmax()
            pal.append(k)
            y += scores[:, k]
        pals.append(pal)
        best = np.maximum(best, y)
    for _ in range(8):
        gs = scores[:, pals].sum(axis=2).argmax(axis=1)
        for g in range(8):
            if np.any(gs == g):
                pals[g] = scores[gs == g].sum(axis=0).argsort()[-4:].tolist()
    return scores[:, pals].sum(axis=2).max(axis=1).mean() / 64


def ablate(a, w, h):
    coarse = (
        a.reshape(280, 8 // h, h, 8 // w, w, 3)
        .mean(axis=(2, 4))
        .round()
        .astype(np.int16)
    )
    zoom = coarse.repeat(h, axis=1).repeat(w, axis=2).reshape(a.shape)
    return fit(zoom, a)


def stills(rom):
    pc = references(Path("build/source-bsp/pc-reference"))
    live = captures(rom, wad, True, 7)
    assert len(pc) == len(live) == 16
    with (OUT / "display.csv").open("w", newline="") as f:
        wr = csv.writer(f)
        wr.writerow(
            [
                "case",
                "mean_error_v89",
                "within8_v89",
                "exact5_v89",
                "exact5_optimized",
                "upper_bound_exact5_per_tile",
                *[
                    f"{w}x{h}_{stat}"
                    for w, h in BLOCKS
                    for stat in ("mae", "within8", "exact5")
                ],
            ]
        )
        for k, p in pc.items():
            a = tiles(p)
            gb = tiles(live[k])
            delta = np.abs(gb - a)
            # Relax the eight-palette cap to compute a generous per-tile upper bound.
            ids = (a >> 3) @ np.array([1024, 32, 1])
            top4 = [
                np.sort(np.unique(row, return_counts=True)[1])[-4:].sum() for row in ids
            ]
            upper = np.mean(top4) / 64
            score = exact(a)
            assert 0 <= score <= upper <= 1
            wr.writerow(
                [
                    k,
                    delta.mean(),
                    (delta <= 8).all(-1).mean(),
                    ((gb >> 3) == (a >> 3)).all(-1).mean(),
                    score,
                    upper,
                    *[v for w, h in BLOCKS for v in ablate(a, w, h)],
                ]
            )


def main():
    rom = (OUT.parent / "textured-play-v89.gbc").read_bytes()
    assert (
        hashlib.sha256(rom).hexdigest()
        == "a2b8125fde3ea1fc1e5fd82d167cd614f004b89005c9aa6ce8ea40b1c24cef14"
    )
    assert (
        hashlib.sha256(probe.rom("shaded")).hexdigest()
        == "78d43a51ef6b08aa8f336d7f8d40ba770950b1e4ec8f1ba2d7a666aabd568472"
    )
    OUT.mkdir(exist_ok=True, parents=True)
    counts = [int(Mission(rom, wad, n).open.sum()) for n in range(1, 10)]
    print(
        "Open grid cells",
        counts,
        "naive cache sizes in MiB",
        counts[0] * 4 * 128 / 2**20,
        sum(counts) * 4 * 128 / 2**20,
    )
    benchmark(rom)
    stills(rom)


if __name__ == "__main__":
    main()
