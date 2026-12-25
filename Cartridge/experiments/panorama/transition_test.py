"""Exercise repeated crossovers and compare the uncached draw with v84."""

import struct
import sys
from measure import Camera, rom, hook
from scene import m


def output(r):
    result = [bytes(r[base : base + 448])[x::32] for base in (0xD000, 0xD200) for x in range(20)]
    result.append(bytes(r[0xC1B8:0xC208]))
    result.append(bytes([r[0xCE04]]))
    counts = bytes(r[7, 0xD3C0:0xD3D4])
    result.append(counts)
    assert max(counts) <= 8
    for i, k in enumerate(counts):
        if k:
            b = 0xD540 + 8 * i
            result.append(bytes(r[7, b : b + k]))
            b = 0xD280 + 16 * i
            result.append(bytes(r[7, b : b + 2 * k]))
    return result


def frames(tag):
    bearings = 64 if tag in ("v84", "slide", "trim", "room", "lit") else 80
    cam = Camera(rom(tag), m, 1, sound=True, readiness_refreshes=900)
    g = cam.view(1512, 1232, 192, 5, hidden=range(m.objects))
    g.button_press("right")
    g.tick(12, False)
    frames = []
    live = []
    errors = []
    pending = False
    samples = []
    for y in [1144, 1176, 1208, 1240, 1272, 1304]:
        for angle in range(3, 256, 4):
            samples.extend([(1512, y, angle), (1496, y, angle)])

    def begin(r):
        nonlocal pending
        if len(frames) >= len(samples):
            return
        x, y, yaw = samples[len(frames)]
        r[0xC182:0xC186] = list(struct.pack("<HH", x, y))
        r[0xC197] = yaw
        r[0xC1AF] = int(m.grid[y // 16, x // 16])
        pending = True

    def fallback(r):
        if pending:
            live.append(len(frames))

    def done(r):
        nonlocal pending
        if not pending:
            return
        pending = False
        try:
            if tag != "v84":
                assert r[0xFF4B] == (
                    0 if len(frames) % 2 else (samples[len(frames)][2] * bearings // 32) % 8
                )
            frames.append(output(r))
        except Exception as e:
            errors.append((len(frames), repr(e)))

    hook(g, "_draw_performance", begin)
    hook(g, "_render_source_bsp", fallback)
    hook(g, "_project_masked_faces", done)
    try:
        for _ in range(800):
            g.tick(10, False)
            if errors or len(frames) == len(samples):
                break
        assert len(frames) == len(samples) and not errors, (tag, len(frames), errors[:1])
        assert live == list(range(len(samples)) if tag == "v84" else range(1, len(samples), 2)), (
            tag,
            len(live),
            live[:10],
        )
        return frames[1::2]
    finally:
        g.stop(save=False)


if __name__ == "__main__":
    control = frames("v84")
    for tag in sys.argv[1:] or ["trim", "slide"]:
        test = frames(tag)
        bad = [i for i, (a, b) in enumerate(zip(control, test)) if a != b]
        print(tag, len(test), "fallback draws, differences", len(bad), bad[:5], flush=True)
        assert not bad
