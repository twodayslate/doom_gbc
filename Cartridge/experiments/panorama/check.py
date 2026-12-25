"""Check the native room lookup against the independent compiled records."""

from measure import init, hook
from geometry import OUT, poses
from scene import output
from concurrent.futures import ProcessPoolExecutor
import numpy as np
import sys
import struct


def installed(tag):
    rec = np.load(OUT / f"{tag}.npz")
    return (
        dict(zip(rec["ids"], rec["data"])),
        rec["patterns"].reshape(256, 16),
        rec["table"].reshape(2, 256),
    )


def view(reference, cell, yaw):
    maps, patterns, table = reference
    ring = maps[cell].reshape(64, 2)
    result = []
    for j in range(20):
        k, z = ring[(yaw // 4 - 10 + j) % 64]
        i = min(j, 19 - j)
        z = int(z)
        z = z // 2 + z // 8 if i < 2 else z - z // 4 if i < 4 else z - z // 8 if i < 7 else z
        data = patterns[k]
        cap, edge = map(int, data[14:])
        c = table[:, data[:14]].tobytes() + bytes([z, int(bool(cap))])
        if cap:
            c += bytes([127 + (cap >> 7), edge, cap & 127])
        result.append(c)
    return result


from light import table as lighting

lights = lighting()


def finish(c, j, yaw, tag):
    if tag not in ("lit", "trim"):
        return c
    idx = (yaw // 4 - 10 + j) % 8
    result = bytearray(c)
    for i, (y, src) in enumerate(
        [(2, 110), (4, 16), (9, 16), (10, 17), (11, 16), (12, 119), (13, 16)]
    ):
        val = lights[i * 8 + idx]
        if val and c[y] == src and c[14 + y] == 13:
            result[y] = val & 127
            result[14 + y] = (10 if y < 5 else 13) | ((val & 128) >> 2)
    return bytes(result)


def sweep(args):
    tag, worker = args
    ref = installed(tag)
    g, _ = init(tag, "turn")
    g.button_press("right")
    g.tick(12, False)
    cases = []
    for i, (x, y, s) in poses().items():
        if i % 4 != worker:
            continue
        for j in range(4):
            cases.append(
                (x - 4 + 8 * (j & 1), y - 4 + 8 * (j >> 1), s, i * 4 + j, ((i * 43 + j * 73) & 255))
            )
    if not worker:
        cases.extend((1856, 1616, 38, (46 * 40 + 22) * 4, yaw) for yaw in range(256))
    done = 0
    errors = []
    pending = False

    def before(r):
        nonlocal pending
        if done >= len(cases) or errors:
            return
        x, y, zone, i, yaw = cases[done]
        r[0xC182:0xC186] = list(struct.pack("<HH", x, y))
        r[0xC197] = yaw
        r[0xC1AF] = zone
        pending = True

    def fail(r):
        if pending:
            errors.append(("live", cases[done]))

    def after(r):
        nonlocal done, pending
        if not pending:
            return
        pending = False
        x, y, zone, key, yaw = cases[done]
        try:
            a = output(r)
            b = [finish(c, j, yaw, tag) for j, c in enumerate(view(ref, key, yaw))]
            if a != b:
                t = next(i for i in range(20) if a[i] != b[i])
                errors.append((cases[done], t, a[t].hex(), b[t].hex()))
            assert r[0xFF4B] == (yaw & 3) * 2
            d = ref[1][ref[0][key][2 * ((yaw // 4 + 10) % 64)]]
            spare = finish(ref[2][:, d[:14]].tobytes(), 20, yaw, tag)
            assert bytes(r[0xD014:0xD1C0])[::32] == spare[:14]
            assert bytes(r[0xD214:0xD3C0])[::32] == spare[14:]
        except Exception as e:
            errors.append((cases[done], repr(e)))
        done += 1

    hook(g, "_draw_performance", before)
    hook(g, "_render_source_bsp", fail)
    hook(g, "_project_masked_faces", after)
    try:
        for _ in range(900):
            g.tick(12, False)
            if done == len(cases) or errors:
                break
        print(tag, worker, done, "of", len(cases), "errors", errors[:2], flush=True)
        assert done == len(cases) and not errors
    finally:
        g.stop(save=False)


if __name__ == "__main__":
    with ProcessPoolExecutor(max_workers=4) as pool:
        list(pool.map(sweep, [(tag, j) for tag in (sys.argv[1:] or ["room"]) for j in range(4)]))
