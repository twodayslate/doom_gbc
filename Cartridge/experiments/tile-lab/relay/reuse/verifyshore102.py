"""Compare complete relief buffers on clipped, scattered and solid shorelines."""

import numpy as np
from hashlib import sha256
from bench102 import BEFORE, OUT, PIN
from columns102 import save
import verify_relief92 as v


def panels():
    yield from v.panels()
    rng = np.random.default_rng(102)
    for i in range(128):
        panel = rng.integers(0, 256, size=(33, 32), dtype="u1")
        floor = panel[8:14, :20]
        floor[:] = rng.choice([144, 147], size=(6, 1))
        # Include interrupted histories, missing neighbors, plain fills on
        # either side of an attribute flip, and alternating dry and wet runs.
        floor[:, i % 20 :] = rng.choice([144, 147], size=(6, 1))
        floor[i % 6, :] = 142
        floor[rng.integers(0, 6, 14), rng.integers(0, 20, 14)] = rng.integers(
            142, 150, 14
        )
        yield ("interrupted", i), panel.tobytes()


def run():
    if not __debug__:
        raise RuntimeError("Enable assertions")
    assert sha256(BEFORE.read_bytes()).hexdigest() == PIN
    cases = list(panels())
    old, new = (v.exercise(p, cases) for p in (BEFORE, OUT / "both.gbc"))
    assert old["dry", 0, 0][0x400:0x414] == bytes(range(192, 212))
    assert old["wet", 0, 0][0x400:0x414] == bytes(range(193, 213))
    assert old["plain", 0, 0] != old["plain", 0, 1]
    assert len(old) == len(new) == 4 * len(cases)
    rows = []
    for (kind, i, phase), expected in old.items():
        assert len(expected) == 0x420 and new[kind, i, phase] == expected, (
            kind,
            i,
            phase,
        )
        rows.append(
            dict(
                case=kind,
                index=i,
                phase=phase,
                page=2 + i % 2,
                matched_bytes=len(expected),
            )
        )
    save(OUT / "shore-check.csv", rows)
    print(len(rows), "matched relief buffers")


if __name__ == "__main__":
    run()
