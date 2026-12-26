"""Check rise markers against the old rasterizer's actual portal windows."""

from collections import Counter
from pathlib import Path
import sys

import numpy as np

from check92 import DEFAULT, PREVIOUS
from compile_relay import PAGE
from depth import snapshot
import expand
from measure90 import VIEW_SHARED, camera, shots


def capture(path, cases):
    rom = path.read_bytes()
    c = camera(rom)
    gb, m = c.gb, c.gb.memory
    # Exercise the grid for every pose, including those with an exact view.
    m[expand.BANK, expand.DIRECTORY : expand.DIRECTORY + 512] = bytes(512)
    rises, draws, errors = [], [], []

    def near(_):
        # Upper limit of this crossing's near-floor paint, before retirement.
        rises.append([m[0xFFA8], m[0xFFA1], m[0xC505 + 8 * m[0xFFA4]]])

    def far(_):
        rises[-1].extend([m[0xFFA0], m[0xFFA1], m[0xFF9C]])

    pairs = {}

    def writer(_):
        try:
            raw = []
            for i in range(0xD480, 0xD4A8, 2):
                p = m[i] + 256 * m[i + 1]
                raw.append(m[1 if p & 0x1000 else 3, p : p + 28])
            # Drop tile IDs and attributes. Keep active clip triples, depth
            # samples, material and lighting, ignoring retired scratch bytes.
            key, sectors, light, body = snapshot(gb, wide=True, individual=True)
            tags = np.array(m[0xD000:0xD1C0]).reshape(14, 32)[:, :20].T
            # A join stores the pair number in the attribute plane until
            # Writer converts it into a resident tile ID and CGB attribute.
            pairs.clear()
            for x, y in zip(*np.where(tags == 142), strict=True):
                offset = int(32 * y + x)
                a, b = raw[x][2 * y : 2 * y + 2]
                pair = rom[115 * PAGE + 0x6000 + 64 * a + b]
                assert m[0xD200 + offset] == pair
                p = 117 * PAGE + 0x4600 + 2 * pair
                pairs[offset] = tuple(rom[p : p + 2])
            draws.append(
                ((key, sectors, light, body[:-560]), rises.copy(), np.array(raw), tags)
            )
            rises.clear()
        except Exception as exc:  # PyBoy callbacks can suppress failures.
            errors.append(exc)

    def finished(_):
        try:
            for off, value in pairs.items():
                assert (m[0xD000 + off], m[0xD200 + off]) == value, (off, value)
        except Exception as exc:
            errors.append(exc)

    result = {}
    try:
        gb.hook_register(115, 0x421B, near, None)
        gb.hook_register(115, 0x424F, far, None)
        gb.hook_register(118, 0x4000, writer, None)
        gb.hook_register(118, 0x4430, finished, None)
        for case in cases:
            draws.clear()
            rises.clear()
            x, y, yaw = case.camera[:3]
            c.view(x - c.m.ox, c.m.oy - y, yaw, VIEW_SHARED, opened=case.opened)
            if errors:
                raise errors[0]
            assert draws, case.name
            result[case.name] = draws[-1]
    finally:
        gb.stop(save=False)
    return result


def run(path=DEFAULT):
    if not __debug__:
        raise RuntimeError("Checks require assertions")
    cases = [s for s in shots()[0] if s.background]
    before, after = (capture(p, cases) for p in (PREVIOUS, path))
    totals = Counter(poses=len(cases))
    for name, (geometry, rises, old, _) in before.items():
        state, events, raw, tags = after[name]
        assert state == geometry and events == rises, (name, "geometry or clipping")
        assert old.max() < 16 and raw.max() < 64, name
        visible = np.zeros_like(raw, bool)
        slivers = np.zeros_like(raw, bool)
        center = {9: [], 10: []}
        for x, prior, floor, lo, hi, q in rises:
            if floor == 6:
                totals["shore"] += 1
                continue
            start = max(lo, q)
            if start < hi:
                totals["visible"] += 1
                visible[x, start:hi] = True
                if x in center:
                    center[x].append((start, hi))
            elif lo < q == hi < prior:
                totals["recovered"] += 1
                slivers[x, q] = True
            else:
                totals["clipped"] += 1
        marked = visible | slivers
        assert np.array_equal(raw >= 16, marked), (name, "marker extent")
        assert np.array_equal(raw[~marked], old[~marked]), (name, "untouched bands")
        assert np.array_equal((raw >= 16) & (raw % 8 == 6), slivers), (name, "slivers")
        assert np.array_equal(tags == 142, marked.reshape(20, 14, 2).any(2)), (
            name,
            "pack",
        )
        totals["marked_bands"] += int(marked.sum())
        totals["unchanged_bands"] += int((~marked).sum())
        if name == "stairs-bottom":
            assert center[9] == center[10] and len(center[9]) == 7, center
            for x, spans in center.items():
                assert all(raw[x, top] % 8 in (1, 2, 3, 4, 7) for top, _ in spans)
            print(
                name,
                "both center columns [top, bottom) in pixels",
                [(4 * a, 4 * b) for a, b in center[9]],
            )
    assert totals["visible"] and totals["recovered"] and totals["clipped"]
    print("rise verification", dict(totals))


if __name__ == "__main__":
    run(Path(sys.argv[1]) if len(sys.argv) > 1 else DEFAULT)
