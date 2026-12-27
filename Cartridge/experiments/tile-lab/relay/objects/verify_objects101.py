"""Replay exact v100 video_objects inputs on a second cartridge at the same PC."""

import csv
from dataclasses import replace
from hashlib import sha256
from io import BytesIO
from pathlib import Path
import sys

from pyboy import PyBoy
from bench101 import BEFORE, OUT, PIN
from compare_columns90 import grid, matched
from frame98 import CASES, ROUTES, VIEW_SHARED, camera, measure

ENTRY = 0x6182
RETURNS = (0x7762, 0x77E0)


def outputs(gb):
    """All OAM slots, Seen records and image metadata, plus bank 5 through PROJECTED."""
    m = gb.memory
    return {
        0xC000: bytes(m[0xC000:0xC0A0]),
        0xC208: bytes(m[0xC208:0xC259]),
        0xC273: bytes(m[0xC273:0xC277]),
        0xC282: bytes([m[0xC282]]),
        0xC28B: bytes([m[0xC28B]]),
        0xD000: bytes(m[5, 0xD000:0xDDDB]),
        # Compare every staged gun and world tile. The unused ends of
        # the four slots hold AI state and are outside the copied tiles.
        **{
            0x10000 + base: bytes(m[1, base : base + 16 * count])
            for base, count in zip((0xD000, 0xD400, 0xD800, 0xDC00), m[0xC273:0xC277])
            if count
        },
    }


def capture(rom, route):
    frames = []
    pending = None

    def record(pc):
        nonlocal pending
        if pc == ENTRY:
            stream = BytesIO()
            gb.save_state(stream)
            pending = stream
        elif pending is not None:
            frames.append((pending, pc, outputs(gb)))
            pending = None

    def arm():
        gb.hook_register(241, ENTRY, record, ENTRY)
        for pc in RETURNS:
            gb.hook_register(238, pc, record, pc)

    if route == "computer":
        # Reproduce the same shifted sequence as the image comparison. Include
        # frames during weapon raising, before Camera.view declares readiness.
        m = matched.Mission(rom, matched.Wad(matched.WAD), 1)
        c = matched.Camera(rom, m, 1, sound=False, readiness_refreshes=900)
        gb = c.gb
        try:
            shifted = []
            for i, case in enumerate([s for s in grid.shots()[0] if s.background][:7]):
                x, y, *rest = case.camera
                pos = (x, y - 4) if i == 1 else (x + 4, y)
                shifted.append(replace(case, camera=(*pos, *rest)))
            for name, pose, opened, _ in matched.cameras(rom, m, shifted):
                if name == route:
                    assert pose == ROUTES["combat-offset"][0] and not opened
                    arm()
                c.view(*pose, VIEW_SHARED, opened=opened)
                gb.tick(6, True)
                if name == route:
                    break
        finally:
            gb.stop(save=False)
    else:
        pose, buttons, n = ROUTES[route]
        c = camera(rom)
        try:
            gb = c.view(*pose, VIEW_SHARED)
            arm()
            measure(gb, buttons, n)
        finally:
            c.gb.stop(save=False)
    assert frames, route
    return frames


def replay(after, route, frames):
    gb = PyBoy(BytesIO(after), window="null", sound_emulated=route != "computer")
    result = []

    def finish(pc):
        if not result:
            result.append((pc, outputs(gb)))

    try:
        for pc in RETURNS:
            gb.hook_register(238, pc, finish, pc)
        for i, (stream, pc, expected) in enumerate(frames):
            result.clear()
            stream.seek(0)
            gb.load_state(stream)
            assert gb.register_file.PC == ENTRY
            for _ in range(10):
                gb.tick(1, False)
                if result:
                    break
            assert result and result[0][0] == pc, (route, i, pc)
            actual = result[0][1]
            if actual != expected:
                raise AssertionError(
                    (
                        route,
                        i,
                        [
                            (hex(base + j), u, v)
                            for base, data in expected.items()
                            for j, (u, v) in enumerate(zip(data, actual[base]))
                            if u != v
                        ][:16],
                    )
                )
    finally:
        gb.stop(save=False)


if __name__ == "__main__":
    before = BEFORE.read_bytes()
    assert __debug__ and sha256(before).hexdigest() == PIN
    after = (Path(sys.argv[1]) if len(sys.argv) > 1 else OUT / "both.gbc").read_bytes()
    rows = []
    for route in ("computer", *CASES):
        frames = capture(before, route)
        replay(after, route, frames)
        rows.append(
            dict(route=route, matched=len(frames), sha256=sha256(after).hexdigest())
        )
        print(route, len(frames), flush=True)
    dest = Path(sys.argv[1]).parent if len(sys.argv) > 1 else OUT
    with (dest / "object-checks.csv").open("w", newline="") as stream:
        w = csv.DictWriter(stream, fieldnames=rows[0], lineterminator="\n")
        w.writeheader()
        w.writerows(rows)
    print(
        "Matching actor passes",
        sum(row["matched"] for row in rows),
        sha256(after).hexdigest(),
    )
