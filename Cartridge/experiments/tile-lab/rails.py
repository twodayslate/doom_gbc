"""Reserve a small shape budget for repeated linework. No room or object guards."""

from encode import GROUPS, inputs, train, assign, PALETTE
from motion import dictionary, emit
from route import selected
import numpy as np


def build():
    rgb, groups = inputs(GROUPS)
    test, names = inputs(["audit"])
    pal = PALETTE[:5].copy()
    _, z = assign(rgb[::3], pal, 0.14)
    lib = train(z, 196, 12)
    # Thin seams and rails at any sub-tile position.
    candidates = []
    for outer, inside in [(1, 0), (2, 1), (2, 0), (1, 2), (0, 1), (2, 3)]:
        for j in range(1, 4):
            ledge = np.full(8, outer, dtype="u1")
            ledge[j] = inside
            candidates.extend([np.repeat(ledge, 8), np.tile(ledge, 8)])
    for a, b in [(2, 0), (2, 1), (1, 0), (0, 2), (0, 1), (1, 2), (1, 3), (2, 3)]:
        candidates.append(np.repeat([a, b, a, a, a, b, a, a], 8))
    lib = np.vstack([lib, candidates]).astype("u1")
    assert len(lib) == 240
    cache = dictionary(lib, pal)
    emit(test, names, lib, pal, cache, "rails", "audit")
    emit(rgb, groups, lib, pal, cache, "rails-live", "steady")
    selected("rails")


if __name__ == "__main__":
    build()
