"""Dense experiment in a standalone Fast Play-only test cartridge."""

import numpy as np
from geometry import OUT, poses
import build
import paint


def prepare():
    z = np.load(OUT / "dense.npz")
    keys, patterns, tables, codes = paint.train(z["buf"], z["ft"], z["lp"], z["ld"])
    np.savez(
        OUT / "room-source.npz",
        profiles=keys,
        patterns=np.frombuffer(patterns, "u1"),
        table=np.frombuffer(tables, "u1"),
        ids=list(poses()),
        raw=paint.streams(codes, z["z"]).reshape(-1, 512),
    )


if __name__ == "__main__":
    prepare()
    build.build("room", 64, False, np.load(OUT / "room-source.npz"), scroll=True, full=True)
    build.build(
        "trim", 64, False, np.load(OUT / "room-source.npz"), scroll=True, full=True, detail=True
    )
    build.build(
        "lit", 64, False, np.load(OUT / "room-source.npz"), scroll=True, full=True, detail=True
    )
