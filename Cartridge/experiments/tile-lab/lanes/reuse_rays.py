"""Replay the compiled direction strides against the actual in-flight resident grid.
An offline model, with no ROM mutation or inference of hardware frame rates.
"""

from pathlib import Path
from tempfile import TemporaryDirectory
from collections import Counter
import csv
import struct
import record_hangar
from measure90 import camera, VIEW_SHARED
from verify_motion import ROUTES, BASE, OUTPUT


class Trace:
    def __init__(self, path):
        self.data = path.read_bytes()
        p = 233 * 16384 + 0x152
        assert self.data[p : p + 6] == bytes.fromhex("cd00d6fa54d5")
        self.rays = []
        self.errors = []

    def setup(self, gb):
        m = gb.memory

        def frame(_):
            self.grid = bytes(m[0xA000:0xB000])
            self.pose = struct.unpack("<HHhh", bytes(m[0xC182:0xC18A]))

        def cast(_):
            try:
                r = gb.register_file
                x, y, cx, cy = self.pose
                xy = (r.B << 8) + r.C - 0xA000
                assert xy == (x // 16 - cx) + 64 * (y // 16 - cy)
                p = (m[0xFF99] - 1) * 16384 + (r.D << 8) + r.E
                steps = self.data[p : p + 480 : 5]
                assert len(steps) == 96 and set(steps) <= {9, 25}
                q = m[0xFFC0] & 3
                dx = -1 if q & 1 else 1
                dy = -64 if q & 2 else 64
                sector = m[0xFF9A]
                # Only the initial stretch with no cell transitions is
                # eligible. Keep all real crossings in the live code.
                start = xy
                for n, op in enumerate(steps):
                    xy += dx if op == 9 else dy
                    assert 0 <= xy < 4096
                    if self.grid[xy] != sector:
                        break
                else:
                    raise ValueError("no terminal")
                hit = p + 480 + 2 * n
                self.expected = bytes(
                    [self.data[hit], steps[n] & 16, self.data[hit + 1]]
                )
                # Any ray in this quadrant moves one unit per grid step.
                # Test the whole forward triangle for a stronger all-angle
                # bound. This is an oracle, requiring live window knowledge.
                radius = 0
                for k in range(1, min(n, 16) + 1):
                    if any(
                        self.grid[start + j * dx + (k - j) * dy] != sector
                        for j in range(k + 1)
                    ):
                        break
                    radius = k
                self.rays.append(
                    ((x // 16, y // 16, q, sector), (cx, cy), (x, y), steps, n, radius)
                )
            except Exception as exc:
                self.errors.append(exc)

        def after(_):
            # The very first portal's raw distance, axis and tangent must
            # match the emulated WRAM result before the raster consumes it.
            observed = bytes(m[0xD700:0xD703])
            if self.expected != observed:
                self.errors.append((self.expected, observed))

        gb.hook_register(233, 0x4155, after, None)
        gb.hook_register(233, 0x409F, frame, None)
        gb.hook_register(233, 0x4152, cast, None)


def inputs():
    train = Trace(BASE)
    for start, commands in ROUTES.values():
        c = camera(train.data)
        try:
            gb = c.view(*start, VIEW_SHARED)
            train.setup(gb)
            held = set()
            for keys, frames in commands:
                new = set(keys.split("+")) if keys else set()
                for key in held - new:
                    gb.button_release(key)
                for key in new - held:
                    gb.button_press(key)
                held = new
                gb.tick(frames, True)
        finally:
            c.gb.stop(save=False)
    path = Path("build/graphics-v89/textured-play-v89.gbc")
    test = Trace(path)
    with TemporaryDirectory(dir=OUTPUT) as d:
        record_hangar.capture(path, Path(d), setup=test.setup)
    for t in (train, test):
        print(
            "rays",
            len(t.rays),
            len(t.errors),
            Counter(min(r[4], 16) for r in t.rays),
            flush=True,
        )
        if t.errors:
            raise t.errors[0]
    return train.rays, test.rays


def evaluate(train, test, k, policy):
    # Learn the presence of a no-crossing run. A different XY within
    # the cell, angle, or ray phase can still have the same first k
    # strides. All post-skip distance and tangent data stay live.
    table = {}

    def key(row):
        cell, origin, xy, steps, n, radius = row
        return (cell, origin, steps[:k])

    def bucket(tag):
        if policy != "direct64":
            return tag
        (x, y, q, sector), _, strides = tag
        # Fold the bitset of X/Y steps into a six-bit slot address.
        path = sum((step >> 4) << i for i, step in enumerate(strides))
        return (
            x ^ (y << 3) ^ (q << 4) ^ sector ^ path ^ (path >> 6) ^ (path >> 12)
        ) & 63

    def learn(row):
        tag = key(row)
        slot = bucket(tag)
        entry = table.get(slot)
        if row[4] >= k:
            if entry is None or entry[0] != tag:
                table[slot] = (tag, row[2])
        elif entry and entry[0] == tag:
            del table[slot]

    if policy == "trained":
        for row in train:
            learn(row)
    good = stale = cross = 0
    for row in test:
        if policy == "quadrant":
            if row[5] >= k:
                good += 1
        elif policy == "oracle":
            if row[4] >= k:
                good += 1
        else:
            tag = key(row)
            entry = table.get(bucket(tag))
            if entry and entry[0] == tag:
                source = entry[1]
                if row[4] < k:
                    stale += 1
                else:
                    good += 1
                    cross += source != row[2]
            if policy in ("online", "direct64"):
                learn(row)
    # One no-change SM83 crossing is ADD HL,rr + CP [HL] + untaken
    # CALL NZ, 8 + 8 + 12 clocks. This upper bound charges nothing
    # for hashing, guarding, jumping over code or advancing the grid.
    return dict(
        policy=policy,
        steps=k,
        rays=len(test),
        entries=len(table),
        valid=good,
        stale=stale,
        different_xy=cross if table else "",
        valid_pct=round(100 * good / len(test), 3),
        gross_clocks_per_ray=round(28 * k * good / len(test), 2),
    )


def main():
    OUTPUT.mkdir(exist_ok=True, parents=True)
    train, test = inputs()
    stats = [
        evaluate(train, test, k, policy)
        for policy in ("trained", "online", "direct64", "quadrant", "oracle")
        for k in (2, 4, 8, 12, 16)
    ]
    with (OUTPUT / "reuse_rays.csv").open("w", newline="") as fp:
        w = csv.DictWriter(fp, stats[0], lineterminator="\n")
        w.writeheader()
        w.writerows(stats)
    for row in stats:
        print(row)


if __name__ == "__main__":
    main()
