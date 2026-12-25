"""Compare the first uncached frame immediately following each cached one."""

import struct
from concurrent.futures import ProcessPoolExecutor

from bench import game, rom
from scene import hook, output, points


def sample(tag, name):
    # At each camera alternate the exact key with a one-unit lateral offset.
    # Override at draw entry only, leaving the cold kernel restore path intact.
    x, _ = points[name]
    gb = game(rom(tag), name, 0, hidden=True)
    gb.button_press("right")
    gb.tick(14, False)
    frames = []
    states = []
    pending = False
    errors = []

    def begin(r):
        nonlocal pending
        i = len(frames)
        if i < 128:
            r[0xC197] = (i // 2) * 4
            r[0xC182:0xC184] = list(struct.pack("<H", x + (i & 1)))
            pending = True

    def live(r):
        if pending:
            states.append(len(frames))

    def end(r):
        nonlocal pending
        if pending:
            pending = False
            try:
                frames.append(output(r))
            except Exception as exc:
                errors.append(repr(exc))

    hook(gb, "_draw_performance", begin)
    hook(gb, "_render_source_bsp", live)
    hook(gb, "_project_masked_faces", end)
    try:
        for _ in range(160):
            gb.tick(10, False)
            if errors or len(frames) == 128:
                break
        assert not errors and len(frames) == 128, (name, errors[:1], len(frames))
        assert states == list(range(128) if tag == "v84" else range(1, 128, 2)), (
            name,
            len(states),
            states[:10],
        )
        return frames
    finally:
        gb.stop(save=False)


def check(name):
    ref = sample("v84", name)
    for tag in ["direct", "atlas"]:
        frames = sample(tag, name)
        misses = [i for i in range(1, 128, 2) if frames[i] != ref[i]]
        bad_depth = [
            i for i in range(0, 128, 2) if any(c[28:] != d[28:] for c, d in zip(frames[i], ref[i]))
        ]
        print(
            name,
            tag,
            "miss differences",
            len(misses),
            "hit depth errors",
            len(bad_depth),
            flush=True,
        )
        assert not misses and not bad_depth, (name, misses[:3], bad_depth[:3])


if __name__ == "__main__":
    with ProcessPoolExecutor(max_workers=4) as pool:
        list(pool.map(check, [n for n in points if n != "walk"]))
