"""Replay the same B and walking inputs with alternate projection strategies."""

from hashlib import sha256

import behind121
import bench121
import extra121
import mask121
import motion121
import numpy as np
import project121
import sprite121
import view121
import walk121
from build121 import OUT, TARGET, link, source
from columns102 import save
from compile_relay import checksum


def variants():
    yield "paired-40", link(single=False)
    d = source()
    view121.apply(d)
    yield "use-only", checksum(d)
    mask121.apply(d)
    behind121.apply(d)
    project121.apply(d, clip=True)
    motion121.apply(d, single=True)
    sprite121.apply(d)
    yield "stationary", checksum(d)
    extra121.apply(d)
    deferred = checksum(d)
    stats = extra121.verify(deferred)
    save(OUT / "deferred.csv", [dict(sha256=sha256(deferred).hexdigest(), **stats)])
    yield "deferred", deferred
    assert link() == TARGET.read_bytes()
    yield "center-20", TARGET.read_bytes()


def run():
    rows = []
    for name, rom in variants():
        digest = sha256(rom).hexdigest()
        walk = {(x["sector"], x["side"]): x for x in walk121.walk(rom, name)}
        for (mode, sector, side), (flips, frames, h) in bench121.poses(
            rom, "after", True
        ):
            if mode != "actors":
                break
            last = h.index(64)
            pix = (frames[1 : last + 1, :112] != frames[:last, :112]).any((1, 2, 3))
            updates = int((pix & (np.diff(h[: last + 1]) > 0)).sum())
            rate = round(updates * bench121.HZ / flips[last - 1], 3)
            rows.append(
                dict(
                    variant=name,
                    sector=sector,
                    side=side,
                    visible=updates,
                    flip=flips[last - 1],
                    open_fps=rate,
                    walk_fps=walk[sector, side]["fps"],
                    sha256=digest,
                )
            )
            print(name, sector, side, rate, rows[-1]["walk_fps"], flush=True)
    save(OUT / "trials.csv", rows)


if __name__ == "__main__":
    run()
