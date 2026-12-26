"""Independent coverage probe with the project's completed v89 controller run."""

from pathlib import Path
from tempfile import TemporaryDirectory
import numpy as np
import record_hangar
import delta
from samples import OUT, key_for


def capture():
    keys = []

    def setup(gb):
        def before(_):
            pose, state = delta.snapshot(gb)
            keys.append(key_for(pose, state) + state)

        gb.hook_register(0xF5, 0x5DF4, before, None)

    with TemporaryDirectory(dir=OUT) as tmp:
        record_hangar.capture(
            Path("build/graphics-v89/textured-play-v89.gbc"), Path(tmp), setup=setup
        )
    assert len(keys) == 1734
    np.save(
        OUT / "holdout.npy", np.frombuffer(b"".join(keys), "u1").reshape(len(keys), 178)
    )


def score(rows):
    frames = [v.tobytes() for v in np.load(OUT / "holdout.npy")]
    hits = [r[:8] in rows and rows[r[:8]][0] == r[8:] for r in frames]
    return dict(
        route_hits=sum(hits),
        route_draws=len(hits),
        route_keys=len(set(frames)),
        route_distinct=len({v for v, h in zip(frames, hits) if h}),
    )


if __name__ == "__main__":
    OUT.mkdir(parents=True, exist_ok=True)
    capture()
    from expand import subset

    for count in (324, 757):
        print(count, score(subset(count)[0]))
