"""Check tile IDs, attributes, world geometry and the fallback guards."""

import json
import struct
import sys
from collections import Counter
from concurrent.futures import ProcessPoolExecutor

from scene import Camera, D, hook, load, m, output, points


def sweep(pair):
    tag, name = pair
    image = (D / (tag + ".gbc")).read_bytes()
    frames = load(name)[2]
    if tag != "direct":
        maps = json.loads((D / (tag + ".expected.json")).read_text())[name]
        frames = [list(map(bytes.fromhex, cols)) for cols in maps]
    c = Camera(image, m, 1, sound=True, readiness_refreshes=900)
    gb = c.view(*points[name], 192 if name == "walk" else 0, 5, hidden=range(m.objects))
    gb.button_press("right")
    gb.tick(16, False)
    counts = Counter()
    errors = []
    pending = False

    def begin(r):
        nonlocal pending
        i = counts["drawn"]
        if i < len(frames):
            if name == "walk":
                r[0xC184:0xC186] = list(struct.pack("<H", 1408 + i))
                r[0xC197] = 192
            else:
                r[0xC197] = i
            pending = True

    def live(r):
        if pending:
            counts["live"] += 1

    def routed(r):
        if pending:
            counts["lookup"] += 1

    def end(r):
        nonlocal pending
        if not pending:
            return
        pending = False
        i = counts["drawn"]
        counts["drawn"] += 1
        try:
            actual = output(r)
            expected = frames[i]
            if actual != expected:
                j = next(j for j in range(20) if actual[j] != expected[j])
                errors.append((i, j, actual[j].hex(), expected[j].hex()))
        except Exception as exc:
            errors.append((i, repr(exc)))

    hook(gb, "_draw_performance", begin)
    hook(gb, "_render_source_bsp", live)
    hook(gb, 0xEB7A9C, routed)
    hook(gb, "_project_masked_faces", end)
    try:
        for _ in range(200):
            gb.tick(10, False)
            if errors or counts["drawn"] == len(frames):
                break
        print(tag, name, dict(counts), errors[:1], flush=True)
        assert (
            not errors and counts["drawn"] == counts["lookup"] == len(frames) and not counts["live"]
        ), name
    finally:
        gb.stop(save=False)


def guards(tag):
    name = "entry"
    c = Camera((D / (tag + ".gbc")).read_bytes(), m, 1, sound=True, readiness_refreshes=900)
    gb = c.view(*points[name], 192, 5, hidden=range(m.objects))
    gb.button_press("right")
    gb.tick(16, False)
    checks = [
        ("control", None),
        ("door", 0xC1B1),
        ("lift", 0xCDC8),
        ("ceiling", 0xC521),
        ("floor", 0xC500),
        ("x", 0xC182),
        ("y", 0xC184),
        ("grid", 0xC186),
        ("eye", 0xC2D9),
        ("zone", 0xC1AF),
        ("mission", 0xC196),
        ("quality", 0xC2FF),
        ("geometry", 0xC2FE),
        ("restored", None),
    ]
    log = []
    pending = []
    errors = []

    def start(r):
        if len(log) < len(checks):
            key, addr = checks[len(log)]
            pending.append((key, addr, r[addr] if addr else 0))
            if addr:
                r[addr] ^= 1

    def record(r, live):
        if pending:
            key, addr, v = pending.pop()
            if addr:
                r[addr] = v
            log.append((key, live))
            if bool(addr) != live:
                errors.append(key)

    hook(gb, 0xEB7A9C, start)
    hook(gb, "_render_source_bsp", lambda r: record(r, True))
    hook(gb, "_project_masked_faces", lambda r: record(r, False))
    try:
        gb.tick(130, False)
        print("guards", log, flush=True)
        assert not errors and len(log) == len(checks), errors
    finally:
        gb.stop(save=False)


if __name__ == "__main__":
    tag = sys.argv[1]
    names = sys.argv[2:] or list(
        dict.fromkeys(
            v["name"] for v in json.loads((D / (tag + ".layout.json")).read_text())["groups"]
        )
    )
    with ProcessPoolExecutor(max_workers=4) as pool:
        list(pool.map(sweep, [(tag, n) for n in names]))
    guards(tag)
