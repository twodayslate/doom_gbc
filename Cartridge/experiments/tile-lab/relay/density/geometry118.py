"""Compare cache lookups with unquantized line tracing on the optical grid."""

import math
from collections import Counter

from build118 import BEFORE, OUT, PAGE, fan
from check118 import path_at, words
from check_grid90 import decode, stream
from check_rays90 import bearing
from columns102 import save


def picks(rom, phase, dense, rays):
    """Read the installed parallax table at the 40 actual sample centers."""
    indexes = []
    for u in rays:
        yaw = ((u + 2) // 4) % 256
        k = rom[20 * PAGE + 0x1000 + phase * 256 + yaw]
        offset = rom[20 * PAGE + 0x2E00 + (u % 4) * 256 + k]
        code = (offset + yaw) % 256 if dense else offset
        assert code % 2 == 0
        indexes.append(code // 2)
    return indexes


def run():
    old = BEFORE.read_bytes()
    new = (OUT / "dense.gbc").read_bytes()
    # Four cardinal views per optical cell. These are map samples, with
    # no fixture selection or replacement of the actual PC score.
    rays = [
        bearing(yaw, col, phase, 2)
        for yaw in (0, 64, 128, 192)
        for col in range(20)
        for phase in range(2)
    ]
    angles = [(u + 0.5) * math.tau / 1024 for u in rays]
    m = fan.level()
    g = fan.optical(m)
    assert len(set(angles)) == 160
    table = {
        i: (picks(old, i, False, rays), picks(new, i, True, rays)) for i in range(25)
    }
    results = {"all": Counter(), "at_origin": Counter(), "offset": Counter()}
    for x0, y0, _, cells in fan.cameras(m, 3):
        b, s, *_ = decode(old, x0, y0)
        coarse = [stream(old, b, s, i) for i in range(64)]
        b, s, *_ = decode(new, x0, y0)
        fine = [path_at(new, a) for a in words(new, b, s)]
        for r, c in cells:
            x, y = c * 16 + 8, r * 16 + 8
            phase = (2 + (y - y0) // 8) * 5 + 2 + (x - x0) // 8
            before, after = table[phase]
            actual = fan.trace_angles(g, x, y, angles)
            stats = Counter(cells=1, rays=len(actual))
            for ref, u, v in zip(actual, before, after, strict=True):
                a, b = coarse[u], fine[v]
                stats["before"] += a == ref
                stats["after"] += b == ref
                stats["improved"] += a != ref and b == ref
                stats["regressed"] += a == ref and b != ref
                stats["first_before"] += a[:2] == ref[:2]
                stats["first_after"] += b[:2] == ref[:2]
            results["all"].update(stats)
            results["at_origin" if (x, y) == (x0, y0) else "offset"].update(stats)
    rows = []
    for label, data in results.items():
        assert data["after"] - data["before"] == data["improved"] - data["regressed"]
        row = dict(group=label, **data)
        for k in ("before", "after", "first_before", "first_after"):
            row[k + "_pct"] = round(100 * data[k] / data["rays"], 4)
        print(row, flush=True)
        rows.append(row)
    assert rows[0]["rays"] == 17395 * 160
    save(OUT / "geometry.csv", rows)


if __name__ == "__main__":
    run()
