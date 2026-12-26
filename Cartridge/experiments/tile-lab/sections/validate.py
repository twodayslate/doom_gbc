"""Check all native pairs, including stair clips, and inspect hazard coverage."""

import hashlib
import numpy as np
from checks import verify
from encode import variants
from native import pixels
from shared import SLOTS
from trial import OUT, save, expanded
from expand import subset
import samples
import liquid


def hazards():
    rows, groups, frames = samples.load()
    poses = samples.poses(rows)
    tags = liquid.coverage(poses)
    wet = tags[..., 0] + tags[..., 2] >= 2
    after = liquid.apply(frames, poses)
    dry = ~(tags[..., 0] + tags[..., 2]).any((1, 2))
    assert not np.any((frames[:, 1] & 7) == 6)
    np.testing.assert_array_equal(after[dry], frames[dry])
    pat = variants(pixels(liquid._atlas()))
    slots = np.full((2, 256), -1, "i4")
    for i, (bank, tile) in enumerate(SLOTS):
        slots[bank >> 3, tile] = i
    t, a = after[:, 0].reshape(-1, 1), after[:, 1].reshape(-1, 1)
    idx = slots[(a & 8) >> 3, t]
    assert idx.min() >= 0
    idx += ((a.astype("i4") >> 5) & 3) * 240
    drawn = (
        (((a & 7) == 6) & (pat[idx.ravel()] >= 2))
        .reshape(-1, 14, 20, 8, 8)
        .transpose(0, 1, 3, 2, 4)
        .reshape(-1, 112, 160)
    )
    assert not np.any(drawn[:, :56])
    path = np.array([p[:2] == (3824, 1278) for p, s in poses])
    assert path.sum() == 256 and drawn[path].any((1, 2)).all()
    pose, state = poses[np.flatnonzero(path)[0]]
    closed = np.frombuffer(state, "i1").reshape(-1, 2).copy()
    sectors = liquid._projection()[1][:, 2] == 1
    closed[sectors, 1] = closed[sectors, 0]
    assert not liquid.coverage([(pose, closed.tobytes())])[..., 0].any()
    results = []
    for tag, ix in [("pool", slice(None)), ("walkway", path), ("dry", dry)]:
        truth, found = wet[ix], drawn[ix]
        both = (truth & found).sum()
        results.append(
            dict(
                group=tag,
                views=len(truth),
                with_hazard=truth.any((1, 2)).sum(),
                with_green=found.any((1, 2)).sum(),
                hazard_pixels=truth.sum(),
                green_pixels=found.sum(),
                intersection=both,
                union=(truth | found).sum(),
            )
        )
    save(results, "hazards.csv")
    print(results, flush=True)


def run():
    hazards()
    records = []
    for tag in ("expanded", "strips", "delta", "staged"):
        if tag == "expanded":
            rows, maps = expanded()
        else:
            rows, _, maps = subset(757)
        data = (OUT / (tag + ".gbc")).read_bytes()
        assert len(data) == 8388608 and int.from_bytes(data[334:336], "big") == (
            (sum(data) - sum(data[334:336])) & 65535
        )
        n = verify(data, rows, maps)
        records.append(
            dict(
                trial=tag,
                keys=len(rows),
                verified_draws=n,
                sha256=hashlib.sha256(data).hexdigest(),
            )
        )
        save(records, "checks.csv")


if __name__ == "__main__":
    run()
