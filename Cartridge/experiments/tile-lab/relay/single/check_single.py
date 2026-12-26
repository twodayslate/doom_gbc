"""Exhaustive cached maps, guard recovery, mode changes and nine gunfire tests.

Run with the same Python environment as replay_single.py. These are emulator
assertion runs. Use the separate, uninstrumented controller runs for timing.
"""

from hashlib import sha256
from unittest.mock import patch

import numpy as np

import check_link
import linker
from measure90 import camera
from precompute import BASE, OUT as WIDE, load
from replay_relay import save

OUT = WIDE.parent / "single"
SOURCE = OUT / "single.gbc"


def run(path=SOURCE, out=OUT):
    if not __debug__:
        raise RuntimeError("Run the validation with Python assertions enabled")
    data = path.read_bytes()
    check_link.check_identity()
    linker.verify_base(BASE.read_bytes())
    check_link.check_padding(data)
    atlas = 498 * linker.PAGE
    assert data[atlas : atlas + 3880] == BASE.read_bytes()[atlas : atlas + 3880]
    out.mkdir(exist_ok=True, parents=True)
    rows = load(WIDE / "full")
    planes = np.load(WIDE / "full/maps160.npy")
    assert len(rows) == 1336 and planes.shape == (1336, 2, 14, 20)

    # The decoder test already checks every returned camera, each active
    # clip, depth, tile and attribute, and the neutral light ramp. Also
    # enforce that a hit never invokes the live traversal during this loop.
    unexpected = []

    def observe(rom):
        c = camera(rom)
        c.gb.hook_register(*linker.BSP, unexpected.append, "bsp")
        return c

    with patch.object(check_link, "camera", observe):
        record = check_link.check_entries(data, rows, planes)
    assert not unexpected, ("Live traversal on cache hit", len(unexpected))
    record["bsp_on_hit"] = len(unexpected)
    print(record, flush=True)

    record.update(check_link.check_transitions(data, rows))
    assert record["guard_misses"] >= 11 and record["restorations"] >= 11
    assert record["untied_writes"] == 0
    record.update(check_link.check_modes(data))
    record["sha256"] = sha256(data).hexdigest()
    print(record, flush=True)

    # The existing mission tests watch cache dispatch and live BSP calls,
    # including the requirement that missions 2–9 cannot hit the cache.
    missions = list(check_link.missions(data))
    assert len(missions) == 9 and all(
        r["shots"] and not r["overflow"] for r in missions
    )
    assert data == path.read_bytes(), "Build changed during validation"
    save(out / "cache-check.csv", [record])
    save(out / "mission-check.csv", missions)
    print(missions, flush=True)


if __name__ == "__main__":
    run()
