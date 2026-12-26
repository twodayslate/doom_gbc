"""Check the source build independently of the experimental paired cache."""

import math
import hashlib
import numpy as np
from test_episode_consistency import Camera, Mission, Wad, encounter
from capture90 import VIEW_SHARED, WAD, ROM, capture
from measure90 import measure, actor_checks
from score import difference
from matrix import metrics
from trial import OUT, save
import liquid


def run():
    rows = []
    for tag, rom in [
        ("stock", ROM),
        ("live", OUT / "live.gbc"),
        ("expanded", OUT / "expanded.gbc"),
    ]:
        data = rom.read_bytes()
        for n in range(1, 10):
            level = Mission(data, Wad(WAD), n)
            i, j, x, y, _ = encounter(level)
            tx, ty = level.actors[i][:2]
            yaw = round(math.atan2(ty - y, tx - x) * 256 / math.tau) % 256
            view = Camera(data, level, n, sound=True, readiness_refreshes=900)
            try:
                gb = view.view(x, y, yaw, VIEW_SHARED)
                screen = gb.screen.ndarray[:112, :, :3].copy()
                assert np.ptp(screen) > 0
                row = measure(gb, ["right", "a"], 120)
                assert (
                    row["end_mode"] == 1
                    and row["frames"] == 120
                    and not row["overflow"]
                ), (n, row)
                rows.append(dict(trial=tag, mission=n, **row))
            finally:
                view.gb.stop(save=False)
        print("booted", tag, hashlib.sha256(data).hexdigest(), flush=True)
        save(rows, "missions.csv")

    # Check that the source and the overlay agree on every background.
    patched = bytearray(ROM.read_bytes())
    liquid.patch(patched)
    patched[334:336] = bytes(2)
    patched[334:336] = (sum(patched) & 65535).to_bytes(2, "big")
    data = (OUT / "live.gbc").read_bytes()
    d = {k: np.array(v) for k, v in capture(False, data).items()}
    projected = capture(False, bytes(patched))
    np.testing.assert_array_equal(d["lcd"], projected["lcd"])
    actor = actor_checks(data, False)
    np.savez_compressed(OUT / "live.npz", lcd=d["lcd"], actor=actor)
    old = np.load(OUT.parent / "four/stock.npz")["lcd"]
    assert d["lcd"].shape == old.shape
    for tag, image in [("stock", old), ("live", d["lcd"])]:
        print(tag, metrics(image, d["pc"], d["edges"]), flush=True)
    before, after = [
        (difference(k, d["pc"]) <= 2).mean((1, 2)) * 100 for k in (old, d["lcd"])
    ]
    save(
        [
            dict(
                view=name,
                before=round(a, 4),
                after=round(b, 4),
                changed=int((new != prev).any(2).sum()),
            )
            for name, a, b, new, prev in zip(
                d["names"], before, after, d["lcd"], old, strict=True
            )
        ],
        "production.csv",
    )


if __name__ == "__main__":
    run()
