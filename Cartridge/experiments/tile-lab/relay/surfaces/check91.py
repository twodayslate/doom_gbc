"""Validate both.gbc or one supplied surface ROM, independently of timings.

Run from Cartridge with the surfaces and columns experiment paths enabled.
CSV results for other variants are prefixed by the ROM stem.
"""

from collections import Counter
from hashlib import sha256
from pathlib import Path
import sys
from unittest.mock import patch

import numpy as np

import build91
import check_columns90 as columns
import check_grid90 as grid
import compare_grid90 as report
import load91
from shared import SLOTS


def watch(rom, counters, mission, gb, errors):
    """Guard the full active WRAM page around each call to the tile writer."""
    m = gb.memory
    pending = []
    valid = np.zeros((16, 256), bool)
    for bank, tile in SLOTS:
        valid[bank, tile] = True
    if rom[load91.CALLER : load91.CALLER + len(load91.ENTRY)] == load91.ENTRY:
        valid[8, 227:] = True
    dynamic = rom[118 * load91.PAGE] == 0xCD  # call Reset
    # Tile and attribute planes have 12 hidden bytes per row. Guard those,
    # depth, clip state, kernel code and other scratch on both drawing pages.
    allowed = np.zeros(4096, bool)
    allowed[:1024].reshape(2, 16, 32)[:, :14, :20] = True
    allowed[0x47C] = True  # Shade
    if dynamic and mission == 1:
        allowed[0x6B1:0x6BB] = True
        allowed[0x6C0:0x700] = True

    def page():
        bank = m[0xFF70] & 7
        assert bank in (2, 3) and bank == m[0xC289] and m[0xC2FF] == 9
        return bank, np.asarray(m[0xD000:0xE000], dtype="u1")

    def enter():
        assert not pending
        pending.append(page())

    def leave():
        original, before = pending.pop()
        bank, after = page()
        assert original == bank
        bad = np.flatnonzero((before != after) & ~allowed)
        assert not bad.size, (mission, bank, hex(0xD000 + int(bad[0])))
        tile, attr = after[:1024].reshape(2, 16, 32)[:, :14, :20]
        slots = valid.copy()
        count = 0
        if dynamic and mission == 1:
            count = int(after[0x6B1])
            assert count <= 8
            first = 152 if bank == 2 else 192
            ids = [first + i + 16 * (i >= 4) for i in range(count)]
            slots[8, ids] = True
            keys = after[0x6B2 : 0x6B2 + count]
            assert len(set(keys)) == count and np.all(keys >= 192)
            assert np.array_equal(after[0x600 + keys.astype(int)], ids)
        # This is before switch and actor overlays. No panel, HUD, object,
        # opposite-page detail ID or unresolved key should appear yet.
        good = slots[attr & 8, tile] & ((attr & 0x90) == 0)
        good &= ~np.isin(attr & 7, [4, 7])
        if not good.all():
            y, x = np.argwhere(~good)[0]
            raise AssertionError((mission, bank, x, y, tile[y, x], attr[y, x]))
        counter = counters[mission]
        counter[bank] += 1
        counter["guarded_bytes"] += int((~allowed).sum())
        counter["peak_slots"] = max(counter["peak_slots"], count)

    def capture(action):
        # PyBoy can suppress exceptions raised by a native callback.
        if not errors:
            try:
                action()
            except Exception as exc:
                errors.append(exc)

    # Surround the far call in the common caller, independent of writer size.
    gb.hook_register(236, 0x7408, capture, enter)
    gb.hook_register(236, 0x7410, capture, leave)


def run(path):
    if not __debug__:
        raise RuntimeError("Run the checks with assertions enabled")
    rom = path.read_bytes()
    digest = sha256(rom).hexdigest()
    prefix = "" if path.stem == "both" else path.stem + "-"
    counters = {n: Counter() for n in range(1, 10)}
    errors = []

    def save(name, rows):
        if errors:
            raise errors[0]
        assert path.read_bytes() == rom
        report.save(prefix + name, [dict(row, sha256=digest) for row in rows])

    def selected(name, rows):
        save(name, [row for row in rows if row["build"] == path.stem])

    class GuardedCamera(grid.Camera):
        def __init__(self, data, level, n, **kwargs):
            super().__init__(data, level, n, **kwargs)
            watch(data, counters, n, self.gb, errors)

    camera = grid.camera

    def guarded(data):
        c = camera(data)
        watch(data, counters, 1, c.gb, errors)
        return c

    with (
        patch.object(report, "OUT", build91.OUT),
        patch.object(grid, "TARGET", path),
        patch.object(grid, "save", save),
        patch.object(columns, "save", selected),
    ):
        columns.cells({"grid": columns.ROMS["grid"].read_bytes(), path.stem: rom})
        grid.run(["wide"])
        with (
            patch.object(grid, "Camera", GuardedCamera),
            patch.object(grid, "camera", guarded),
        ):
            grid.run(["missions"])
            rays = grid.exercise(rom, raster_bank=115)
        print("rays", rays, flush=True)
        save("check-rays", [rays])
        rows = []
        for n, counter in counters.items():
            assert counter[2] and counter[3], n
            rows.append(
                dict(
                    mission=n,
                    page2=counter[2],
                    page3=counter[3],
                    guarded_bytes=counter["guarded_bytes"],
                    peak_slots=counter["peak_slots"],
                )
            )
        save("check-wram", rows)
        if rom[load91.CALLER : load91.CALLER + len(load91.ENTRY)] == load91.ENTRY:
            loads = {**load91.check(rom), **load91.check_missions(rom)}
            print("loads", loads, flush=True)
            save("check-load", [loads])
    print("passed", path, digest, flush=True)


if __name__ == "__main__":
    run(Path(sys.argv[1]) if len(sys.argv) > 1 else build91.OUT / "both.gbc")
