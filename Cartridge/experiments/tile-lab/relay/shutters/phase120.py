"""Sub-tile phase for live warning bands. Preserve the two aperture samples."""

from functools import lru_cache

import art119
import edge118
import relay119
from relay119 import RASTER, BASE, PACK, COMBINE
from rgb102 import assemble

HIGH = art119.STRIPE
LOW = HIGH[0], HIGH[1] | 96
SLOT = 11
TAG = relay119.TAGS[SLOT]


@lru_cache
def assembly():
    return assemble(__file__)


def apply(data):
    code, labels = assembly()
    old, entries = relay119.assembly()
    assert entries["Emit"] == 0x417F
    start = labels["Thin"]
    assert start == entries["Thin"]
    end = entries["ThinEnd"]
    assert data[RASTER + start : RASTER + end] == old[start:end]
    assert relay119.profiles()[2][HIGH] == 0
    assert len(relay119.profiles()[2]) == SLOT
    stop = labels["ThinEnd"]
    data[RASTER + start : RASTER + stop] = code[start:stop]
    # 0xFB is a complete pair on both subrays. Do not consume half-tiles
    # at the edge of the open space, or introduce a new color palette.
    assert TAG == 56
    for start in (0x5400, 0x7400):
        for base in range(PACK + start, PACK + start + 2048, 256):
            assert data[base + 240 + SLOT] == 59
            data[base + 240 + SLOT] = TAG
    for base in range(0x4C00, 0x5000, 256):
        p = BASE + base + 2 * TAG
        data[p : p + 2] = bytes(LOW)
    data[COMBINE + 0x5B00 + TAG] = 0x5C + edge118.KEEP
    for row in range(edge118.KEEP + 1):
        data[COMBINE + 0x5C00 + row * 256 + TAG] = 0


def stripe_slot(h, step):
    """Reference calculation on the lower sample, independent of SM83 flags."""
    assert 0 <= h < 32
    if h + 2 * step < 32:
        return relay119.profiles()[2][art119.STEEL]
    return SLOT if h + step >= 32 else 0


def trials():
    """Sweep fixed phase offsets in otherwise identical v119 cartridges."""
    from tempfile import TemporaryDirectory
    from pathlib import Path
    from bench120 import slopes, OUT
    from build119 import TARGET, checksum
    from columns102 import save

    d = bytearray(TARGET.read_bytes())
    apply(d)
    pos = d.index(bytes([0xEE, 31, 129]), RASTER + 0x44DC, RASTER + 0x4503)
    rows = []
    with TemporaryDirectory() as tmp:
        path = Path(tmp) / "trial.gbc"
        for v in [0, 12, 14, 16, 18, 19, 20, 21, 22, 23, 24, 25, 26, 28]:
            if v:
                # Replace XOR 31 / ADD C with CP threshold / NOP.
                d[pos : pos + 3] = bytes([0xFE, v, 0])
            path.write_bytes(checksum(d))
            name = f"split-{v}" if v else "adaptive"
            row, _ = slopes(path, name)
            rows.append(row)
    save(OUT / "phase-trials.csv", rows)


if __name__ == "__main__":
    trials()
