"""Test the ray stream before traversal, independently of tile output and timing.

Use the v90 mathematical model on the pinned ROM for every projected and
reused ray. Also compare both cartridges directly for the same fixed poses.
In moving gameplay, check each actual camera against the model separately
since changed frame times can alter the sequence of cameras.
"""

import argparse
from collections import Counter, defaultdict
import csv
from hashlib import sha256
import math
from pathlib import Path
from struct import unpack

import numpy as np

from bench97 import BEFORE, OUT, PIN
from check_grid90 import ANGLES, expected
import expand
from measure90 import VIEW_SHARED, camera
from verify96 import BEGIN_RAY_FRAME, DOORS, poses
from verify_motion import ROUTES


def origins(level):
    # Cover every subcell phase pair, permuting headings independently.
    rng = np.random.default_rng(97)
    cells = np.argwhere(level.open)
    for i, yaw in enumerate(rng.permutation(256)):
        r, c = cells[rng.integers(len(cells))]
        yield int(c) * 16 + i % 16, int(r) * 16 + i // 16, int(yaw), ()
    # On the stair approach the range sentinel can be exactly half a
    # coordinate wrap from the player. Exercise both substeps in this case.
    for x in (1023, 1027):
        yield x, 1232, 128, ()
    for group, x, y, yaw, opened in poses(level):
        if group.startswith("door_"):
            yield x, y, yaw, opened


def reference_ray(rom, x, y, yaw, closed):
    ray, door = expected(rom, x, y, yaw, closed)
    # The range sentinel uses a dummy x=0 plane. At exactly 128 eight-unit
    # steps, signed wrapping before doubling yields lookup index 0 or 1.
    # The ordinary v90 model wraps after doubling. Preserve the cartridge's
    # unused tangent byte here too, so the raw comparison stays exact.
    if ray[-1] == 254 and (x + 2) // 8 % 256 == 128:
        dist = (x + 2) // 4 % 2
        a = min(63, abs((yaw + 64) % 128 - 64))
        tangent = round(dist * 4 * math.tan(a * math.pi / 128)) % 256
        ray = ray[:-2] + bytes((tangent, 254))
    return ray, door


def check_slot(m, width, yaw, data, door, fresh):
    """Inspect the actual SRAM1 tags and payload after lookup or insertion."""
    epoch = m[0xD555]
    tag = m[1, 0xA100 + yaw]
    assert epoch != 0
    if width == 32:
        opposite = m[1, 0xA100 + (yaw ^ 128)]
        assert opposite != epoch, (yaw, epoch, opposite)
        if fresh:
            assert opposite == 0, (yaw, opposite)
    if len(data) > width:
        assert fresh and tag != epoch, (yaw, len(data), tag, epoch)
        return
    assert tag == epoch, (yaw, len(data), tag, epoch)
    if door is not None:
        assert m[1, 0xA200 + yaw] == door, (yaw, door)
    address = 0xA400 + (yaw * width) % 0x1000
    saved = bytes(m[1, address : address + len(data)])
    assert saved == data, (yaw, hex(address), saved.hex(), data.hex())


def capture(rom, reference):
    c = camera(rom)
    gb, m = c.gb, c.gb.memory
    # Suppress the dense shortcut only in the emulator. Leave the stationary
    # ray cache intact, including its invalidation when the aperture changes.
    m[expand.BANK, expand.DIRECTORY : expand.DIRECTORY + 512] = bytes(512)
    # Only variants replacing the v96 Save routine use 128 double slots.
    save = slice(115 * 0x4000 + 0x14E, 115 * 0x4000 + 0x18D)
    width = 16 if rom[save] == reference[save] else 32
    groups = defaultdict(Counter)
    angles, phases = defaultdict(set), defaultdict(set)
    streams = defaultdict(sha256)
    doors_seen, aperture = set(), set()
    slots = {}
    returns = 0
    errors, fixed = [], []
    group = "cold"
    fresh = False

    def request(_):
        if group == "warm":
            m[0xC1A6] = 0

    def project(_):
        nonlocal fresh
        fresh = True

    def check(_):
        nonlocal fresh, returns
        if errors:
            return
        try:
            x, y = unpack("<HH", bytes(m[0xC182:0xC186]))
            column = m[0xFFA8]
            yaw = (m[0xC197] + ANGLES[column]) % 256
            closed = {
                s
                for s in DOORS
                if (m[0xC500 + 8 * s] ^ 128) >= (m[0xC501 + 8 * s] ^ 128)
            }
            ray, door = reference_ray(reference, x, y, yaw, closed)
            data = bytes(m[0xD700 : 0xD700 + len(ray)])
            key = (group, x, y, yaw, column, fresh)
            assert data == ray, (key, closed, data.hex(), ray.hex())
            # The sample interrupt must see the restored PCM bank flag.
            # Wall traversal also relies on both rounded origin bytes.
            assert m[0xCD0F] == 0, (key, m[0xCD0F])
            assert m[0xFFAC] == ((x + 2) & 252), (key, m[0xFFAC])
            assert m[0xFFAD] == ((y + 2) & 252), (key, m[0xFFAD])
            assert m[0xFFAE] == yaw, (key, m[0xFFAE])
            # Validate the in-ROM direction bits against the original
            # table initialized by the engine, including cardinal rays.
            assert m[0xFFC0] == m[2, 0xA300 + yaw], (key, m[0xFFC0], m[2, 0xA300 + yaw])
            if fresh:
                assert m[0xFF9C] == len(ray) - 4, (key, m[0xFF9C], ray.hex())
            if door is not None:
                assert m[0xFF9D] == door, (key, m[0xFF9D], door)
                doors_seen.add(door)
            bank, cache = m[0xFF70] & 7, m[0xD554]
            assert bank == m[0xC289] and bank in (2, 3), (key, bank, m[0xC289])
            assert fresh or cache, key
            if cache:
                check_slot(m, width, yaw, data, door, fresh)
            if group in ("cold", "warm"):
                assert (x, y, m[0xC197]) == pose[:3], (pose, key)
                assert cache == (group == "warm"), key
                assert column == len(fixed) % 20, key
                assert bank == (3, 2)[len(fixed) // 20 % 2], key
                if group == "warm":
                    # The first 20 rays populate empty slots. On the next
                    # buffered page, every fitting ray must be a hit.
                    filling = len(fixed) % 40 < 20
                    assert fresh == (filling or len(data) > width), (
                        key,
                        width,
                        len(data),
                    )
                fixed.append((key, data, door, bank, cache, gb.register_file.SP))
            elif group == "door" and (door == 4 or 4 in data[3::4]):
                aperture.add(m[0xC521])
            elif group == "alias" and cache and len(data) <= 32:
                # Count A -> A+128 -> A within the same stationary epoch.
                # Require distinct data and a stream too long for the old
                # 16-byte slots, so accidental reuse would be observable.
                slot = (x, y, m[0xD555], yaw & 127)
                last = slots.get(slot)
                if last is None:
                    slots[slot] = yaw, data, False
                elif last[0] != yaw:
                    assert last[0] == yaw ^ 128
                    if (
                        last[2]
                        and last[1] != data
                        and max(len(last[1]), len(data)) > 16
                    ):
                        returns += 1
                    slots[slot] = yaw, data, True
            angles[group].add(yaw)
            phases[group].add((x % 16, y % 16))
            streams[group].update(data)
            row = groups[group]
            row.update(
                rays=1,
                events=len(data) // 4,
                hits=int(not fresh),
                multi=int(len(data) > 4),
                door=int(door is not None),
                void=int(data[-1] == 254),
                solid=int(data[-1] == 255),
            )
            fresh = False
        except Exception as exc:
            # Exceptions in native callbacks must be re-raised after tick.
            errors.append(exc)

    def checked():
        if errors:
            raise errors[0]

    try:
        gb.hook_register(*BEGIN_RAY_FRAME, request, None)
        gb.hook_register(20, 0x4200, project, None)
        gb.hook_register(115, 0x418D, check, None)
        for pose in origins(c.m):
            x, y, yaw, opened = pose
            start = len(fixed)
            group = "cold"
            c.view(x, y, yaw, VIEW_SHARED, opened=opened)
            checked()
            assert len(fixed) == start + 40, pose
            group = "warm"
            for _ in range(2):
                m[0xC1A6] = 1
                gb.tick(18, False)
                checked()
            assert len(fixed) == start + 80, pose
        for name in ("cold", "warm"):
            assert len(angles[name]) == len(phases[name]) == 256
        assert not groups["cold"]["hits"] and groups["warm"]["hits"] > 0
        assert doors_seen == set(DOORS), doors_seen
        for group, (start, commands) in ROUTES.items():
            c.view(*start, VIEW_SHARED)
            checked()
            for keys, duration in commands:
                buttons = keys.split("+") if keys else []
                for button in buttons:
                    gb.button_press(button)
                gb.tick(duration, False)
                checked()
                for button in buttons:
                    gb.button_release(button)
            assert groups[group]["rays"] > 40, group
        assert len(aperture) > 2, aperture
        # Use only controller inputs after spawn. No yaw writes, redraw
        # overrides, menu restores or SRAM resets between turns.
        group = "alias"
        for scene in ("stairs", "zigzag"):
            slots.clear()
            start_returns = returns
            c.view(*ROUTES[scene][0], VIEW_SHARED)
            checked()
            for button in ("right", "left"):
                gb.button_press(button)
                gb.tick(300, False)
                gb.button_release(button)
                gb.tick(12, False)
                checked()
            assert returns > start_returns, scene
        assert groups["alias"]["hits"] > 0
        groups["alias"]["opposite_returns"] = returns
        assert all(
            sum(row[t] for row in groups.values()) for t in ("door", "void", "solid")
        )
        groups["door"]["apertures"] = len(aperture)
    finally:
        gb.stop(save=False)
    return fixed, {
        name: dict(
            row,
            headings=len(angles[name]),
            subcell_phases=len(phases[name]),
            stream_sha256=streams[name].hexdigest(),
        )
        for name, row in groups.items()
    }


def run(path):
    if not __debug__:
        raise RuntimeError("Use enabled assertions to verify ray streams")
    old, new = BEFORE.read_bytes(), path.read_bytes()
    assert sha256(old).hexdigest() == PIN
    base, before = capture(old, old)
    trial, after = capture(new, old)
    for a, b in zip(base, trial, strict=True):
        # Only the hit/miss choice may change on a warm redraw. Cold
        # draws must still project every ray, even at stationary origins.
        if a[0][0] == "warm":
            assert a[0][:-1] == b[0][:-1] and a[1:] == b[1:], (a, b)
        else:
            assert a == b, (a, b)
    prefix = "" if path.stem == "both" else path.stem + "-"
    with path.with_name(prefix + "records.csv").open("w", newline="") as stream:
        writer = csv.DictWriter(
            stream,
            [
                "build",
                "group",
                *before["cold"],
                "apertures",
                "opposite_returns",
                "sha256",
            ],
            lineterminator="\n",
        )
        writer.writeheader()
        for build, data, rows in (("before", old, before), ("after", new, after)):
            digest = sha256(data).hexdigest()
            for name, row in rows.items():
                writer.writerow(dict(build=build, group=name, **row, sha256=digest))
                print(build, name, dict(row))
    print(f"{len(base)} fixed-camera rays matched directly, all rays matched model")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("candidate", nargs="?", type=Path, default=OUT / "both.gbc")
    run(parser.parse_args().candidate)
