"""Compare the cartridge's last Fold.exit with a full balanced reduction.

The test records all pre-join tile and attribute planes from the live ROM.
Reconstruct each of the 280 cells from those original inputs using the sparse
class lookup, independently of the compact ROM layout or SRAM accumulator.
"""

from collections import Counter
from hashlib import sha256
import sys

import numpy as np

from build_columns90 import assembly
from compare_columns90 import ROMS, experiment
from compare_grid90 import save
import expand
from measure90 import VIEW_SHARED, camera, shots
from shared import SLOTS
import tilemix90

WIDTHS = (40, 80, 160)


def reference(rom):
    classes, pairs = tilemix90.tables(rom)
    # Index planes as 16-bit hardware cells. Invalid input must not silently
    # use the zero-filled class in one of the reserved sprite or HUD slots.
    lookup = np.full(65536, -1, "i4")
    for palette in tilemix90.COUNTS:
        for flip in range(4):
            for bank, tile in SLOTS:
                attr = palette | bank | (flip << 5)
                page = (flip << 4) | palette | bank
                lookup[attr * 256 + tile] = classes[page * 256 + tile]
    ids, attrs = np.frombuffer(pairs, "u1").reshape(2, 4096).astype("i4")
    output = ids + 256 * attrs
    assert (lookup[output] >= 0).all()
    return lookup, output


def reduce(inputs, lookup, output, stats):
    layer = np.stack(inputs)
    while len(layer) > 1:
        left, right = layer[::2], layer[1::2]
        a, b = lookup[left], lookup[right]
        assert a.min() >= 0 and b.min() >= 0
        equal = left == right
        stats["bypasses"] += int(equal.sum())
        stats["joins"] += int((~equal).sum())
        stats["attr_only"] += int(((~equal) & ((left ^ right) & 255 == 0)).sum())
        layer = np.where(equal, left, output[a * 64 + b])
    return layer[0]


def exercise(
    rom, width, *, phase_addr=0xD6F0, fold_bank=116, assemble=assembly, tables=reference
):
    passes = width // 20
    code, labels = assemble(width)
    lookup, output = tables(rom)
    cam = camera(rom)
    gb = cam.gb
    m = gb.memory
    stats = Counter()
    events = []

    def record(entry):
        phase = m[phase_addr]
        if entry or phase == passes - 1:
            ids = np.array(m[0xD000:0xD1C0], "i4").reshape(14, 32)[:, :20]
            attrs = np.array(m[0xD200:0xD3C0], "i4").reshape(14, 32)[:, :20]
            depth = np.array(m[0xC1B8:0xC208], "u1").reshape(20, 4)
            events.append((phase, entry, ids + 256 * attrs, depth))

    try:
        # Force the grid on the standard camera set. Leave the compositor
        # ROM, per-visibility map and foreground rendering untouched.
        m[expand.BANK, expand.DIRECTORY : expand.DIRECTORY + 512] = bytes(512)
        for name, entry in (("Fold", True), ("Fold.exit", False)):
            bank, pc = labels[name]
            address = (fold_bank - 1) * 16384 + pc
            assert rom[address] == code[(bank - 1) * 16384 + pc]
            gb.hook_register(fold_bank, pc, record, entry)

        cases = [s for s in shots()[0] if s.background]
        assert len(cases) == 123
        for case in cases:
            events.clear()
            x, y, yaw = case.camera[:3]
            cam.view(x - cam.m.ox, cam.m.oy - y, yaw, VIEW_SHARED, opened=case.opened)
            inputs = []
            depths = []
            draws = 0
            for phase, entry, cells, depth in events:
                if entry:
                    assert phase == len(inputs) < passes, (width, case.name, phase)
                    inputs.append(cells)
                    depths.append(depth)
                    continue
                assert phase == passes - 1 and len(inputs) == passes
                expected = reduce(inputs, lookup, output, stats)
                if not np.array_equal(cells, expected):
                    row, col = np.argwhere(cells != expected)[0]
                    raise AssertionError(
                        (
                            width,
                            case.name,
                            draws,
                            (int(row), int(col)),
                            [hex(p[row, col]) for p in inputs],
                            hex(expected[row, col]),
                            hex(cells[row, col]),
                        )
                    )
                # The foreground compositor inherits the two sampled depths
                # at the right edge of each half-cell.
                assert np.array_equal(depth[:, :2], depths[passes // 2 - 1][:, :2])
                assert np.array_equal(depth[:, 2:], depths[-1][:, 2:])
                stats["cells"] += cells.size
                stats["depth_lanes"] += 40
                draws += 1
                inputs.clear()
                depths.clear()
            assert draws > 0 and not inputs, (width, case.name, draws, len(inputs))
            stats["draws"] += draws
            stats["poses"] += 1
    finally:
        gb.stop(save=False)
    assert stats["cells"] == stats["draws"] * 280
    assert stats["joins"] + stats["bypasses"] == stats["cells"] * (passes - 1)
    assert stats["joins"] and stats["bypasses"] and stats["attr_only"]
    return dict(stats)


def run(args):
    widths = [int(arg.removeprefix("w")) for arg in args] or list(WIDTHS)
    with experiment():
        rows = []
        for width in widths:
            if width not in WIDTHS:
                raise ValueError("Use 40, 80 or 160")
            tag = f"w{width}"
            rom = ROMS[tag].read_bytes()
            stats = exercise(rom, width)
            assert ROMS[tag].read_bytes() == rom
            row = dict(
                build=tag,
                width=width,
                passes=width // 20,
                **stats,
                sha256=sha256(rom).hexdigest(),
            )
            print(row, flush=True)
            rows.append(row)
        if sorted(widths) == list(WIDTHS):
            save("check-fold", rows)


if __name__ == "__main__":
    run(sys.argv[1:])
