"""Isolate actual angular resolution. These in-memory cartridges are valid
only at their generating position. Only turn in place, never translate.
"""

from unittest.mock import patch
import csv
import sys
import numpy as np

from widths import compile_src, cart, OUT
from dense_source import D
from scene import m, Camera
from timing import headroom, measure, EXTRA, trial
from comparison import shots, save, sheet, compare, summarize, VIEWS


def put(buf, bank, address, data):
    i = 16384 * bank + address - 0x4000
    buf[i : i + len(data)] = data


def base(width):
    buf = bytearray((OUT / "Width40.gbc").read_bytes())
    cart.link.work = D / f"obj-{width}"
    cart.link.work.mkdir(exist_ok=True)
    n = width // 20
    code = compile_src("still_rays.c", 0x5E00, SUB=n, HALF=n // 2, AFTER=n - n // 2 - 1)
    fetch = compile_src("still_fetch.c", 0xD600)
    assert len(code) < 0xD00 and len(fetch) < 156
    assert buf[255 * 16384 + 0x1B00 : 255 * 16384 + 0x1B04] == fetch[:4]
    # The host binds the complete camera including the exact door height.
    # Bypass the moving-camera directory after the usual kernel setup.
    router = buf[255 * 16384 + 0x16C0 : 255 * 16384 + 0x1A00]
    before = bytes.fromhex("fa 84 c1 87 fa 85 c1 17 fe 17")
    after = bytes.fromhex("cd 00 d6 c3 00 64")
    assert router.count(before) == router.count(after) == 1
    put(
        buf,
        255,
        0x56C0 + router.index(before),
        b"\xc3" + (0x56C0 + router.index(after)).to_bytes(2, "little"),
    )
    put(buf, 255, 0x5B00, fetch)
    put(buf, 484, 0x5E00, code)
    rays = (
        np.rint(
            np.arctan2((np.arange(width) + 0.5) * 160 / width - 80, 80) * 512 / np.pi
        ).astype(int)
        % 1024
    )
    assert len(np.unique(rays)) == width
    put(buf, 484, 0x5C00, rays.astype("<u2").tobytes())
    return buf, rays


def fixture(buf, key, tables):
    i = tables["offsets"][key]
    put(buf, 484, 0x4C00, tables["indices"][i].tobytes())
    put(buf, 484, 0x5000, tables["geo"][i].tobytes())
    for bank, addr in [(255, 0x6800), (259, 0x5000)]:
        put(buf, bank, addr, tables["book"][i].tobytes())
    # Recompute over patches in compiled RAM fixture, never save over a playable build.
    buf[334:336] = bytes(2)
    buf[334:336] = (int(np.frombuffer(buf, "u1").sum()) % 65536).to_bytes(2, "big")
    return bytes(buf), i


def inspect(gb, rays, i, yaw, tables):
    # Check the two most recently drawn WRAM pages for this stationary camera.
    # D400 sampling trace is safe to inspect on a background-only fixture.
    count = len(rays) // 20
    which = (yaw * 4 + rays) % 1024
    expected = tables["indices"][i, which].reshape(20, count)
    depth = tables["geo"][i, which].reshape(20, count)[:, count // 2]
    r = gb.memory
    for bank in (2, 3):
        taps = np.array(r[bank, 0xD400:0xD4A0]).reshape(20, 8)[:, :count]
        if not np.array_equal(taps, expected):
            continue
        a, b = expected[:, 0], expected[:, -1]
        weight = 2 * (expected == a[:, None]).sum(1) + (
            (expected != a[:, None]) & (expected != b[:, None])
        ).sum(1)
        cut = np.where(a == b, 8, (weight * (8 // count) + 1) // 2)
        primary = np.where(a == b, expected[:, count // 2], np.where(cut <= 4, b, a))
        master = np.array(r[bank, 0xD700:0xD750]).reshape(20, 4)
        if not np.array_equal(master[:, 3], depth):
            continue
        assert np.array_equal(
            np.array(r[bank, 0xD7A0:0xD7F0]).reshape(20, 4)[:, 0], cut
        )
        assert np.all(master[:, :3] == primary[:, None])
        return
    raise AssertionError((i, yaw, count, taps[:3], expected[:3], depth[:3]))


def capture_all(width, refs, poses, tables, quick=False):
    buf, rays = base(width)
    frames = {}
    for s, (x, y, yaw, sec, eye) in zip(refs, poses, strict=True):
        x -= m.ox
        y = m.oy - y
        data, i = fixture(buf, (x, y, sec, int(bool(s.opened))), tables)
        camera = Camera(data, m, 1, sound=False, readiness_refreshes=900)
        try:
            g = camera.view(
                x,
                y,
                yaw,
                5,
                opened=s.opened,
                hidden=range(m.objects) if s.background else (),
            )
            g.tick(6, True)
            assert (
                g.memory[0xC197] == yaw
                and g.memory[0xC1AF] == sec
                and g.memory[0xC2D9] == ((eye - 41) // 8) % 256
            )
            before = g.screen.ndarray[:112, :, :3].copy()
            if s.background:
                inspect(g, rays, i, yaw, tables)
                g.memory[0xFF40] &= ~2
                g.tick(1, True)
                pic = g.screen.ndarray[:112, :, :3].copy()
                assert (pic != before).any(2).sum() == 460
            else:
                pic = before
            frames[s.name] = pic
        finally:
            camera.gb.stop(save=False)
    if quick:
        return
    np.savez_compressed(D / f"{width}.npz", **frames)
    timings = []
    with patch.dict(measure.trials, EXTRA):
        for test in ("turn", "stairs", "fight", "computer", "crossing"):
            x, y = measure.trials[test][:2]
            data, i = fixture(buf, (x, y, int(m.grid[y // 16, x // 16]), 0), tables)

            def init(tag, key):
                return headroom.init("fast", key, data)

            with patch.object(measure, "init", init):
                t = trial(str(width), test)
                assert (t["x"], t["y"]) == (x, y) and t["hits"] == t["draws"], t
                timings.append(t)
    save(D / f"timing-{width}.csv", timings)
    print(width, "FPS", [r["background"] for r in timings], flush=True)


if __name__ == "__main__":
    table = dict(np.load(D / "inputs.npz"))
    table["offsets"] = {tuple(row): i for i, row in enumerate(table["coords"])}
    refs = [s for s in shots()[0] if s.group != "start" or s.name == "E1M1"]
    poses = np.load(D.parent / "Glide-frames.npz")["poses"]
    if "--report" in sys.argv:
        frames = {w: dict(np.load(D / f"{w}.npz")) for w in (20, 40, 80, 160)}
        rows = compare(refs, frames, poses)
        save(D / "scores.csv", rows)
        save(D / "summary.csv", summarize(rows, frames))
        times = []
        for w in frames:
            with (D / f"timing-{w}.csv").open() as source:
                trials = list(csv.DictReader(source))
                assert len(trials) == 5 and all(t["tag"] == str(w) for t in trials)
                times.extend(trials)
        save(D / "timing.csv", times)
        sheet(D / "comparisons.png", refs, frames, rows, VIEWS, 2, dense=True)
    else:
        n = int(sys.argv[1])
        quick = "--quick" in sys.argv
        capture_all(
            n, refs[:7] if quick else refs, poses[:7] if quick else poses, table, quick
        )
