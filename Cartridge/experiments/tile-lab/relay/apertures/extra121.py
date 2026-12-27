"""Keep depth transitions out of the grille projector on moving leaves."""

from functools import lru_cache
from pathlib import Path
from tempfile import TemporaryDirectory

import project121
from compile_relay import PAGE
from rgb102 import assemble


@lru_cache
def asm():
    code, p = project121.asm()
    tag = code.index(bytes.fromhex("3cea dca7 ea0040"), p["Trim"], p["Trim.have"])
    symbols = {
        "ProjectCheck": p["Check"],
        "ProjectClipHit": p["ClipHit"],
        "ProjectAfter": p["After"],
        "ProjectTagged": tag + 7,
        "ProjectHidden": p["Layer.hidden"],
        "ProjectShow": p["Layer.show"],
        "ProjectLayer": p["Layer"],
    }
    definitions = "".join(f"DEF {k} EQU {v}\n" for k, v in symbols.items())
    with TemporaryDirectory() as temp:
        path = Path(temp) / "extra121.asm"
        path.write_text(definitions + Path(__file__).with_suffix(".asm").read_text())
        image, labels = assemble(path)
    hooks = {
        "Reuse": p["Clear"] - 3,
        "Start": p["Clear"],
        "Done": p["After"],
        "Tag": tag,
        "DepthTest": p["Layer"],
    }
    return image, labels, hooks


def apply(data):
    code, labels, hooks = asm()
    base = 108 * PAGE
    start, end = labels["Reuse"], labels["End"]
    assert not any(data[base + start : base + end])
    data[base + start : base + end] = code[start:end]
    original, _ = project121.asm()
    for label, pc in hooks.items():
        assert data[base + pc : base + pc + 3] == original[pc : pc + 3]
        data[base + pc : base + pc + 3] = b"\xc3" + labels[label].to_bytes(2, "little")


def verify(rom, *, extended=False):
    """Replay the observed depths and clips through fresh, depth-tested masks.

    The projection changes timing, so compare the *same* recorded inputs at
    the same station. Never compare frames by index across runs. The probe
    ROM disables the deferred path and clears the key on each replay.
    """
    from collections import Counter, deque

    from lifts120 import POSES, VIEW_SHARED, camera

    offsets = [(0, 0)]
    if extended:
        offsets += [(16, -8), (-16, 8), (0, -20), (0, 20), (-40, 0), (40, 0)]
    poses = [
        (x + dx, y, yaw + turn)
        for sector in (76, 81)
        for x, y, yaw in POSES[sector]
        for dx, turn in offsets
    ]
    records = deque()
    counts = Counter()
    _, labels, hooks = asm()
    assert rom[108 * PAGE + labels["Reuse"]] == 0x21

    def replay(reference):
        data = bytearray(rom)
        if reference:
            original, _ = project121.asm()
            base = 108 * PAGE
            for p in hooks.values():
                data[base + p : base + p + 3] = original[p : p + 3]
        c = camera(bytes(data))
        g = c.gb
        m = g.memory
        pending = None
        armed = False

        def record(begin):
            nonlocal pending
            if begin:
                if not armed or (reference and not records):
                    return
                key = (
                    bytes(m[0xC182:0xC186]),
                    m[0xC197],
                    m[0xC2D9],
                    m[0xC0BA],
                    bytes(m[0xC740:0xC742]),
                    bytes(m[2, 0xA740 : 0xA744 + m[2, 0xA740]]),
                )
                depth = bytes(m[0xC1B8:0xC208])
                clips = bytes(m[1, 0xB300:0xB358])
                if reference:
                    target, new_depth, new_clips, expected = records[0]
                    if target != key:
                        return
                    m[2, 0xA780] = m[2, 0xA7F0] = 0
                    m[0xC1B8:0xC208] = new_depth
                    m[1, 0xB300:0xB358] = new_clips
                pending = key, depth, clips
            elif pending is not None:
                key, depth, clips = pending
                pending = None
                assert m[0xCE02] in (0, 1)
                actual = bytes(m[6, 0xDD00:0xDFD0]) if m[0xCE02] else b""
                if reference:
                    _, _, _, expected = records.popleft()
                    assert actual == expected, (key, actual.hex(), expected.hex())
                    counts["matched"] += 1
                    m[0xC1B8:0xC208] = depth
                    m[1, 0xB300:0xB358] = clips
                    m[1, 0xB328] = 0
                else:
                    assert bytes(m[0xC1B8:0xC208]) == depth
                    if m[2, 0xA780] == 2:
                        counts["deferred"] += 1
                        if m[0xD6FD] != 2:
                            counts["paired"] += 1
                        if actual:
                            counts["visible"] += 1
                    records.append((key, depth, clips, actual))

        try:
            g.hook_register(245, 0x5DF4, record, True)
            g.hook_register(245, 0x6074, record, False)
            for pose in poses:
                pos = (b"".join(v.to_bytes(2, "little") for v in pose[:2]), pose[2])
                for _ in range(5 if reference else 1):
                    c.view(*pose, VIEW_SHARED)
                    armed = True
                    g.button("b", delay=16)
                    g.tick(120, False)
                    armed = False
                    assert pending is None
                    if not records or records[0][0][:2] != pos:
                        break
                if reference:
                    assert not records or records[0][0][:2] != pos, pose
        finally:
            g.stop(save=False)

    replay(False)
    replay(True)
    assert not records and counts["paired"] and counts["visible"]
    return dict(counts)
