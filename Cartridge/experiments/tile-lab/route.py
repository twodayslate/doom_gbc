"""Matched, background-only camera sweeps. Output cadence is independent of FPS tests."""

from pathlib import Path
from hashlib import sha256
import numpy as np
from encode import D, GROUPS


def route():
    # 48 contiguous views per segment. One angle unit or four world units per step.
    order = [
        ("walk", 208, -4),
        ("entry", 169, 1),
        ("stairs", 105, 1),
        ("computer", 180, 1),
        ("zigzag", 5, 1),
    ]
    return np.stack(
        [GROUPS.index(name) * 256 + k + np.arange(48) * step for name, k, step in order]
    ).ravel()


def baseline():
    from scene import m, Camera

    rom = Path("build/split-view/Glide.gbc").read_bytes()
    assert (
        sha256(rom).hexdigest()
        == "9a5d6f358e2af4d5c1638492df40f70bf4ecc78c45250d95e6b4b6789a37c317"
    )
    poses = np.concatenate([np.load(D / f"{g}-source.npz")["poses"] for g in GROUPS])[
        route()
    ]
    pics = []
    cam = Camera(rom, m, 1, sound=False, readiness_refreshes=900)
    try:
        for x, y, yaw, sec, eye in poses.tolist():
            gb = cam.view(x, y, yaw, 5, hidden=range(m.objects))
            gb.tick(6, True)
            r = gb.memory
            assert (r[0xC197], r[0xC1AF], r[0xC2D9]) == (
                yaw,
                sec,
                ((eye - 41) // 8) % 256,
            )
            before = gb.screen.ndarray[:112, :, :3].copy()
            r[0xFF40] &= ~2
            gb.tick(1, True)
            p = gb.screen.ndarray[:112, :, :3].copy()
            assert np.any(before != p, axis=2).sum() == 460
            pics.append(p)
    finally:
        cam.gb.stop(save=False)
    np.savez_compressed(D / "before-move.npz", frames=pics, poses=poses)


def selected(tag):
    v = dict(np.load(D / (tag + "-live.npz")))
    for k in ["groups", "maps"]:
        v[k] = v[k][route()]
    v["palette"] = np.pad(v["palette"], ((0, 3), (0, 0)))
    np.savez(D / (tag + "-move.npz"), **v)


if __name__ == "__main__":
    selected("calm")
    selected("joint")
    selected("mixed")
    baseline()
