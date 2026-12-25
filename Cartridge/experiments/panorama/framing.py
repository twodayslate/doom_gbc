"""Generate dense 90 degree views, independently of the artwork."""

from geometry import OUT, trace, poses
import angle80
import build
import paint
import numpy as np


def sample(shade=False):
    pos = [(x + dx, y + dy, s) for x, y, s in poses().values() for dy in (-4, 4) for dx in (-4, 4)]
    a, z, f, l, d = trace(pos, count=80, focal=116, shade=shade)
    np.savez(
        OUT / ("shaded-rays.npz" if shade else "focal.npz"), buf=a, z=z, ft=f, lp=l, ld=d, poses=pos
    )


def prepare(painter=None):
    z = np.load(OUT / ("shaded-rays.npz" if painter else "focal.npz"))
    keys, patterns, tables, codes = paint.train(z["buf"], z["ft"], z["lp"], z["ld"], painter)
    packed, table, patterns2, remap = angle80.pack(codes, z["z"], patterns)
    np.savez(
        OUT / ("shaded-source.npz" if painter else "framing-source.npz"),
        profiles=keys[remap],
        patterns=patterns2.ravel(),
        table=np.frombuffer(tables, "u1"),
        ids=list(poses()),
        raw=packed,
        ranges=table,
    )


if __name__ == "__main__":
    sample()
    prepare()
    build.build("framing", 80, False, np.load(OUT / "framing-source.npz"), scroll=True, full=True)
