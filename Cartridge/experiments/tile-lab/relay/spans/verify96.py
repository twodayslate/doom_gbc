"""Compare the rasterizer's active inputs to the packer, before tile conversion.

Each menu restore gives two cold draws. Two further requests keep the same
camera and let the ROM populate, then reuse, its stationary ray cache. The
test suppresses the primary directory and clears the extra redraw request
at begin_ray_frame in emulator memory only. No cache entries are inserted.
"""

import argparse
from collections import Counter
import csv
from hashlib import sha256
from pathlib import Path
from struct import unpack

import numpy as np

from bench96 import BEFORE, OUT, PIN
from depth import snapshot
import expand
from measure90 import VIEW_SHARED, camera, shots

BEGIN_RAY_FRAME = (234, 0x78E3)
DOORS = (4, 68, 76, 81)


def poses(level):
    matched = [s for s in shots()[0] if s.background]
    assert len(matched) == 123
    for s in matched:
        x, y, yaw = s.camera[:3]
        yield "matched", x - level.ox, level.oy - y, yaw, s.opened

    rng = np.random.default_rng(96)

    def jitter(n):
        return int(rng.integers(-n, n + 1))

    # Approach every clear walkable height transition from both sides.
    for x, y, dx, dy in level.steps():
        for side in (-1, 1):
            for _ in range(4):
                along, across = 8 - side * int(rng.integers(1, 29)), jitter(6)
                heading = (64 * dy + 128 * (side < 0) + jitter(28)) % 256
                yield (
                    "steps",
                    x + along * dx + across * dy,
                    y + along * dy + across * dx,
                    heading,
                    (),
                )

    for sector in np.unique(level.grid[level.open]):
        cells = np.argwhere(level.grid == sector)
        for row, col in cells[rng.choice(len(cells), 2)]:
            yield (
                "floor",
                int(col) * 16 + 8 + jitter(7),
                int(row) * 16 + 8 + jitter(7),
                int(rng.integers(256)),
                (),
            )

    # Place the camera one full cell back from a wall or shutter. Test
    # closed and open pairs at identical coordinates and orientations.
    for obstacle, count in [(255, 96), *((d, 8) for d in DOORS)]:
        starts = []
        for yaw, (dx, dy) in enumerate(((1, 0), (0, 1), (-1, 0), (0, -1))):
            target = level.grid == obstacle
            adjacent = np.roll(level.open, (dy, dx), axis=(0, 1))
            back = np.roll(level.open, (2 * dy, 2 * dx), axis=(0, 1))
            for r, c in np.argwhere(target & adjacent & back):
                x, y = int(c) - 2 * dx, int(r) - 2 * dy
                if 0 <= x < level.grid.shape[1] and 0 <= y < level.grid.shape[0]:
                    starts.append((x, y, 64 * yaw))
        assert starts, obstacle
        for index in rng.choice(len(starts), count, replace=len(starts) < count):
            col, row, yaw = starts[index]
            x, y, a = (
                col * 16 + 8 + jitter(6),
                row * 16 + 8 + jitter(6),
                (yaw + jitter(16)) % 256,
            )
            if obstacle == 255:
                yield "wall", x, y, a, ()
            else:
                yield "door_closed", x, y, a, ()
                yield "door_open", x, y, a, (obstacle,)


def read(gb):
    m = gb.memory
    assert m[0xFFA8] == 20
    ptr = unpack("<20H", bytes(m[0xD480:0xD4A8]))
    assert all(0xA000 <= p <= 0xAFE4 or 0xB000 <= p <= 0xBFE4 for p in ptr)
    raw = b"".join(bytes(m[1 if p & 0x1000 else 3, p : p + 28]) for p in ptr)
    assert len(raw) == 560 and max(raw) < 64
    flags = bytes(m[0xD6D4:0xD6E8])
    for x, first in enumerate(flags):
        assert first <= 28 and not any(v >= 16 for v in raw[28 * x : 28 * x + first]), (
            x,
            first,
        )
    key, sectors, light, body = snapshot(gb, wide=True, individual=True)
    return {
        "bands": raw,
        "first_mark": flags,
        "pose": key,
        "sectors": sectors,
        "light": light,
        "heights": bytes(m[0xD800:0xD855] + m[0xD900:0xD955]),
        "depth": body[:40],
        "materials": body[40:100],
        "clips": body[101:-560],
        "stack": gb.register_file.SP,
        "wram": m[0xFF70] & 7,
        "cache": m[0xD554],
    }, sum(p >= 0xB000 for p in ptr)


def capture(rom):
    c = camera(rom)
    gb, m = c.gb, c.gb.memory
    m[expand.BANK, expand.DIRECTORY : expand.DIRECTORY + 512] = bytes(512)
    errors = []
    panels = []
    hits = []
    warm = False

    def request(_):
        if warm:
            m[0xC1A6] = 0

    def start(_):
        hits.append(20)

    def miss(_):
        hits[-1] -= 1

    def pack(_):
        try:
            panels.append(read(gb))
        except Exception as exc:
            # Never rely on an exception to cross the native hook boundary.
            errors.append(exc)

    result = []
    try:
        gb.hook_register(*BEGIN_RAY_FRAME, request, None)
        gb.hook_register(115, 0x4098, start, None)
        gb.hook_register(20, 0x4200, miss, None)
        gb.hook_register(116, 0x4100, pack, None)
        for pose in poses(c.m):
            group, x, y, yaw, opened = pose
            assert group == "matched" or c.m.open[y // 16, x // 16], pose
            panels.clear()
            hits.clear()
            warm = False
            c.view(x, y, yaw, VIEW_SHARED, opened=opened)
            if errors:
                raise errors[0]
            assert len(panels) == 2, (pose, len(panels))
            warm = True
            for _ in range(2):
                m[0xC1A6] = 1
                gb.tick(18, False)
            if errors:
                raise errors[0]
            assert len(panels) == len(hits) == 4, (pose, hits, len(panels))
            assert [d["cache"] for d, _ in panels] == [0, 0, 1, 1], pose
            assert [d["wram"] for d, _ in panels] == [3, 2, 3, 2], pose
            assert hits[:2] == [0, 0] and all(0 <= v <= 20 for v in hits), (pose, hits)
            result.append((pose, panels.copy(), hits.copy()))
    finally:
        gb.stop(save=False)
    return result


def run(path, *, allow_more_hits=False):
    if not __debug__:
        raise RuntimeError("Enable assertions to compare projection output")
    old, new = BEFORE.read_bytes(), path.read_bytes()
    assert sha256(old).hexdigest() == PIN
    counts = {}
    for prev, trial in zip(capture(old), capture(new), strict=True):
        pose, base, hits = prev
        assert trial[0] == pose, pose
        after_hits = trial[2]
        if allow_more_hits:
            # Both cold draws must miss. Reuse may shift between the two
            # stationary draws, but no pose may lose hits in total.
            assert after_hits[:2] == hits[:2], pose
            assert sum(after_hits[2:]) >= sum(hits[2:]), (pose, hits, after_hits)
        else:
            assert after_hits == hits, (pose, hits, after_hits)
        for j, ((a, cache_a), (b, cache_b)) in enumerate(
            zip(base, trial[1], strict=True)
        ):
            for key, value in a.items():
                if value != b[key]:
                    if isinstance(value, bytes) and len(value) == len(b[key]):
                        pos = next(i for i, v in enumerate(value) if v != b[key][i])
                        loc = divmod(pos, 28) if key == "bands" else pos
                        raise AssertionError(
                            (pose, j, key, loc, value[pos], b[key][pos])
                        )
                    raise AssertionError((pose, j, key, value, b[key]))
            row = counts.setdefault(
                (pose[0], "cold" if j < 2 else "stationary"), Counter()
            )
            row.update(
                draws=1,
                bands=560,
                depth_samples=40,
                clip_triples=sum(a["clips"][:20]),
                marked_bands=sum(v >= 16 for v in a["bands"]),
                ray_hits=hits[j],
                cached_columns_before=cache_a,
                cached_columns_after=cache_b,
            )
            if allow_more_hits:
                row["ray_hits_after"] += after_hits[j]
    assert sum(r["ray_hits"] for r in counts.values()) > 0
    prefix = "" if path.stem == "both" else path.stem + "-"
    with path.with_name(prefix + "raw-bands.csv").open("w", newline="") as stream:
        writer = csv.DictWriter(
            stream,
            [
                "group",
                "mode",
                *next(iter(counts.values())),
                "before_sha256",
                "after_sha256",
            ],
            lineterminator="\n",
        )
        writer.writeheader()
        digest = sha256(new).hexdigest()
        for (group, mode), row in counts.items():
            writer.writerow(
                dict(
                    group=group,
                    mode=mode,
                    **row,
                    before_sha256=PIN,
                    after_sha256=digest,
                )
            )
    print("Raw span comparison", dict(sum(counts.values(), Counter())))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("path", nargs="?", type=Path, default=OUT / "both.gbc")
    run(parser.parse_args().path)
