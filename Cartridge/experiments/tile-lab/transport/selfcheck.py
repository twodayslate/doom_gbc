"""Self-test the CGB transport with abstract data, independent of project art."""

from pathlib import Path
import json
import numpy as np

from bench import run


def test(count, scratch, repeated=False, stall=False):
    suffix = "-pyboy-stall" if stall else ""
    work = Path("build/tile-lab/transport") / f"test-{count}-{scratch}{suffix}"
    work.mkdir(parents=True, exist_ok=True)
    rng = np.random.default_rng(1208 + count)
    maps = rng.integers(0, 256, (count, 2, 14, 20), "u1")
    maps[:, 1] &= 0x6F
    if repeated:
        maps[1::2] = maps[::2]
    if scratch == 56:
        # Deliberately reference every scratch slot on every frame and
        # keep resident slot 455 adjacent as an overwrite sentinel.
        maps[:, 0, :3, :].reshape(count, 60)[:, :57] = np.arange(199, 256)
        maps[:, 1, :3, :] |= 8
    if count > 256:
        # Keep the long test small on disk. The two bytes of the frame
        # number still address distinct tiles across bank boundaries.
        maps.fill(0)
        maps[:, 0, 5, 6:8] = np.arange(count, dtype="<u2").view("u1").reshape(-1, 2)
        maps[:, 1, 5, 6:8] = 8
        maps[:, 0, 6, 10] = 255
        maps[:, 1, 6, 10] = 8
    data = dict(
        maps=maps,
        palette=rng.integers(0, 32768, (8, 4), "<u2"),
        tiles=rng.integers(0, 256, (512 - scratch, 16), "u1"),
    )
    if scratch:
        data["extra"] = rng.integers(0, 256, (count, scratch, 16), "u1")
    path = work / "sample.npz"
    np.savez_compressed(path, **data)
    run(path, work, emulate_stall=stall)
    result = json.loads((work / "summary.json").read_text())
    assert result["frames"] == result["refreshes"] == count
    assert result["changes"] == (count // 2 if repeated else count if count > 1 else 0)
    assert not result["wrong_pixels"]


if __name__ == "__main__":
    test(1, 0)
    test(127, 0)
    test(127, 32)
    test(127, 56)
    test(127, 56, stall=True)
    test(256, 0, repeated=True)
    test(2818, 32)
