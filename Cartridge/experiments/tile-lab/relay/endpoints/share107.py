"""Replay v106 and count reusable endpoints including clipping context."""

from unittest.mock import patch
from hashlib import sha256

import repeat103
from bench107 import BEFORE, OUT, PIN
from columns102 import save
from frame98 import CASES

# Addresses of the band read after the level and depth have been combined.
# Lower ceilings have a separate far-first path in this revision.
LOADS = {
    0x4014: "drop",
    0x4CAE: "rise",
    0x4679: "sky",
    0x4C7C: "lower",
    0x46E3: "shared",
    0x47FF: "floor",
    0x4871: "ceiling",
    0x48DA: "far_ceiling",
    0x4DA0: "terminal_ceiling",
    0x4DC5: "terminal_floor",
}


def main():
    if not __debug__:
        raise RuntimeError("Enable assertions")
    data = BEFORE.read_bytes()
    assert sha256(data).hexdigest() == PIN
    for pc in LOADS:
        assert data[114 * 16384 + pc] in (0x7E, 0x46, 0x56, 0x5E), hex(pc)
    totals, sites = [], []
    with patch.object(repeat103, "LOAD", LOADS):
        for route in CASES[6:]:
            rays = repeat103.trace(data, route)
            row, details = repeat103.summarize(route, rays)
            print(row, details[0], flush=True)
            totals.append(row)
            sites.extend(details)
    save(OUT / "adjacent.csv", totals)
    save(OUT / "sites.csv", sites)


if __name__ == "__main__":
    main()
