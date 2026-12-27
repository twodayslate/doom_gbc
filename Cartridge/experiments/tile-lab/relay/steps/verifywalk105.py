"""Replay identical movement commands through the game tick on two ROMs.

The hooks pin input by simulation tic, independent of render time. Do not use
this run for FPS. Requires the bank 238 command loop and v104 RAM layout.
"""

from argparse import ArgumentParser
from collections import namedtuple
from hashlib import sha256
from pathlib import Path

from columns102 import save
from measure90 import camera, VIEW_SHARED

UP, DOWN, LEFT, RIGHT, B = 4, 8, 2, 1, 32


def commands(*runs):
    return bytes(32) + b"".join(bytes([key]) * n for key, n in runs) + bytes(8)


stairs = commands((UP, 74), (0, 8), (DOWN, 84))
turns = commands((UP, 46), (UP | RIGHT, 14), (UP, 34), (LEFT, 13), (DOWN, 58))
slide = commands((UP, 62), (UP | B | LEFT, 42), (UP | B | RIGHT, 44), (DOWN, 42))
cases = [
    ("stairs", 1205, 1236, 128, stairs),
    ("stairs-north", 1205, 1236, 134, stairs),
    ("stairs-south", 1205, 1236, 121, stairs),
    ("stairs-turn", 1205, 1236, 125, turns),
    ("spawn-left", 1856, 1616, 173, slide),
    ("spawn-right", 1856, 1616, 215, slide),
    ("spawn-turn", 1856, 1616, 183, turns),
    ("walkway", 3828, 1278, 34, slide),
]

Tick = namedtuple(
    "Tick",
    "index command x y floor pressure yaw zone support clock hp motion turn_fraction pressure_intent camera_floor",
)


def play(rom):
    c = camera(rom)
    gb = c.gb
    m = gb.memory
    all_traces = {}

    def index():
        return m[0xCD12] + 256 * m[0xCD13]

    # Immediately before pop_command and immediately after game_tick.
    def enter(_):
        i = index()
        if m[0xC1A4] == 1 and i < len(feed):
            m[5, 0xDE00 + (i & 511)] = feed[i]

    def leave(_):
        i = index() - 1
        if m[0xC1A4] == 1 and i < len(feed):
            sector = m[0xC2F9]
            floor = (m[0xC500 + sector * 8] + 128) % 256 - 128
            trace.append(
                Tick(
                    i,
                    m[0xCD16],
                    m[0xC182] + 256 * m[0xC183],
                    m[0xC184] + 256 * m[0xC185],
                    floor,
                    m[0xCD3D],
                    m[0xC197],
                    m[0xC1AF],
                    sector,
                    m[0xC18A],
                    m[0xC19B],
                    bytes(m[0xCD30:0xCD38]),
                    m[0xCD3B],
                    bytes(m[0xCD3E:0xCD40]),
                    (m[0xC2D9] + 128) % 256 - 128,
                )
            )

    try:
        gb.hook_register(238, 0x7595, enter, None)
        gb.hook_register(238, 0x75BF, leave, None)
        for name, x, y, yaw, feed in cases:
            trace = []
            c.view(x, y, yaw, VIEW_SHARED)
            for _ in range(len(feed) // 2):
                if len(trace) >= len(feed):
                    break
                gb.tick(10, False)
            assert m[0xC1A4] == 1 and not m[0xCD18], name
            assert [s[:2] for s in trace] == list(enumerate(feed)), (
                name,
                len(trace),
                trace[:1],
            )
            all_traces[name] = trace
    finally:
        gb.stop(save=False)
    return all_traces


def coverage(trace):
    pairs = list(zip(trace, trace[1:]))
    return dict(
        tics=len(trace),
        moving=sum(a[2:4] != b[2:4] for a, b in pairs),
        rises=sum(b.floor > a.floor for a, b in pairs),
        drops=sum(b.floor < a.floor for a, b in pairs),
        camera_changes=sum(a.camera_floor != b.camera_floor for a, b in pairs),
        blocked=sum(bool(b.pressure & 3) for a, b in pairs),
        sliding=sum(
            bool(
                b.pressure & 1
                and b.x == a.x
                and b.y != a.y
                or b.pressure & 2
                and b.y == a.y
                and b.x != a.x
            )
            for a, b in pairs
        ),
        turning=sum(a.yaw != b.yaw for a, b in pairs),
    )


def main():
    ap = ArgumentParser()
    for arg in ("before", "after", "output"):
        ap.add_argument(arg, type=Path)
    args = ap.parse_args()
    rows = []
    old = args.before.read_bytes()
    new = args.after.read_bytes()
    before = play(old)
    after = play(new)
    hashes = dict(
        before_sha256=sha256(old).hexdigest(), after_sha256=sha256(new).hexdigest()
    )
    for name, _, _, yaw, feed in cases:
        for i, (a, b) in enumerate(zip(before[name], after[name], strict=True)):
            assert a == b, (name, i, a, b)
        counts = coverage(before[name])
        print(name, counts)
        rows.append(dict(name=name, yaw=yaw, **counts, matched=len(feed), **hashes))
    # A detached input hook or invalid camera must not count as parity.
    assert all(r["moving"] for r in rows)
    assert min(rows[0]["rises"], rows[0]["drops"], rows[0]["camera_changes"]) >= 6
    assert any(r["sliding"] and r["turning"] for r in rows)
    save(args.output, rows)


if __name__ == "__main__":
    main()
