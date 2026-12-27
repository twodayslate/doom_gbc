"""Build the improved Hangar doors from the same clean base as v119."""

from hashlib import sha256

import numpy as np

import art119
import build119
from columns102 import save
from compile_relay import PAGE, checksum
import phase120
import primary120
import relay119
import speed120
import rails120

OUT = build119.OUT.parent / "shutters"
TARGET = OUT / "shutters.gbc"
PIN = "8c710d6055f7c05688db1261f3a8011b31874074e583541fb88b2869e0fb0c4f"


def build():
    if sha256(build119.TARGET.read_bytes()).hexdigest() != PIN:
        raise ValueError("Expected the v119 cartridge. Rebuild doors first.")
    OUT.mkdir(parents=True, exist_ok=True)
    data = build119.source()
    art119.apply(data)
    stats = primary120.apply(data)
    old = np.load(build119.OUT / "maps160.npy")
    new = np.load(OUT / "maps160.npy")
    changed = (old != new).any(1)
    stats.update(
        revised_views=changed.any((1, 2)).sum(),
        revised_cells=changed.sum(),
    )
    print("primary", stats, flush=True)
    relay119.apply(data)
    phase120.apply(data)
    rails120.apply(data)
    speed120.apply(data)
    result = checksum(data)
    assert len(result) == 512 * PAGE
    key = sha256(result).hexdigest()
    save(OUT / "cache.csv", [dict(sha256=key, **stats)])
    TARGET.write_bytes(result)
    print(TARGET, key, flush=True)


if __name__ == "__main__":
    build()
