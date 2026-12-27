"""Reuse native masked-wall projection across a stationary Hangar view."""

import re
from functools import lru_cache
from pathlib import Path

from compile_relay import PAGE
from rgb102 import assemble


@lru_cache
def asm():
    return assemble(__file__)


def apply(data, clip=False):
    # The actual face lists of the current game fit under the reserved key.
    faces = (
        Path(__file__).resolve().parents[4]
        / "plugins/phobos/engine/include/masked_walls.inc"
    ).read_text()
    counts = re.search(r"first\[\]=\{([0-9,]+)\}", faces).group(1).split(",")
    assert counts[:2] == ["0", "6"] and int(counts[-1]) <= 0xA780 - 0xA744
    for record in faces.split("MaskFace faces[]={\n")[1].splitlines()[:6]:
        assert record.count(",72,") == 2
    code, labels = asm()
    for name, bank, expected in [
        ("Invalidate", 245, "21 f0 a7 36 00 2e 40 36 00 21 02 ce 36 00"),
        ("Dispatch", 245, "21 02 ce 36 00 fa 40 a7 b7 20 06 ea 00 40 c3 74 60"),
        ("Check", 109, None),
    ]:
        start, end = labels[name], labels[name + "End"]
        off = (bank - 1) * PAGE
        old = bytes.fromhex(expected) if expected else bytes(end - start)
        assert data[off + start : off + end] == old
        data[off + start : off + end] = code[start:end]

    if clip:
        base = 108 * PAGE
        tail = 244 * PAGE + labels["Tail"]
        assert data[tail : tail + 12] == bytes.fromhex("fa02ce d602 2005 2102ce 3600")
        data[tail : tail + 12] = code[labels["Tail"] : labels["TailEnd"]]
        p = 244 * PAGE + labels["Dispatch"] + 1
        data[p : p + 2] = labels["Before"].to_bytes(2, "little")
        a, b = labels["Before"], labels["BeforeEnd"]
        assert not any(data[base + a : base + 0x4F00])
        data[base + a : base + b] = code[a:b]
        for src, dst in (("Hit", "ClipHit"), ("Reproject", "Clear")):
            p = base + labels[src]
            data[p : p + 3] = b"\xc3" + labels[dst].to_bytes(2, "little")
        depth = 114 * PAGE + 0x6900
        data[base + 0x4D00 : base + 0x4E00] = data[depth : depth + 256]
        # One pair of ink bits for each four-pixel sample.
        data[base + 0x4E00 : base + 0x4F00] = bytes(
            (255 << max(0, 2 * (cut - 4 * row))) & 255
            for cut in range(32)
            for row in range(8)
        )


def key_checks(rom, labels):
    """Warm the actual SM83 key, mutate one field and demand a clean miss."""
    from io import BytesIO
    from unittest.mock import patch

    import verify95
    from pyboy import PyBoy

    # The SRAM must first be enabled. Dispatch normally selects its bank.
    boot = verify95.BOOT.replace(
        "ld a,118", "ld a,10\n    ld [$0000],a\n    ld a,109"
    ).replace(
        "call $4000", "ld a,2\n    ld [$4000],a\n    call $4200\n    ld [$c002],a"
    )
    with patch.object(verify95, "BOOT", boot):
        shim = verify95.shim()
    test = bytearray(rom)
    for lo, hi in ((0x100, 0x103), (0x150, 0x190)):
        test[lo:hi] = shim[lo:hi]
    g = PyBoy(BytesIO(test), window="null", sound_emulated=False)
    m = g.memory

    def run(expect):
        m[0xCE02] = 1
        m[0xC000] = 1
        g.tick(1, False)
        if m[0xC000]:
            g.tick(1, False)
        assert not m[0xC000] and g.register_file.SP == 0xFFFE
        assert m[0xC002] == m[0xCE02] == int(expect)

    try:
        g.set_emulation_speed(0)
        g.tick(120, False)
        assert m[0xC001] == 165
        m[0xC196] = 0
        m[2, 0xA740] = 6
        m[2, 0xA780] = 0
        fields = [
            *range(0xC182, 0xC186),
            0xC197,
            0xC2D9,
            0xC0BA,
            0xC740,
            0xC741,
            *range(0xC1B8, 0xC208),
        ]
        run(False)
        for p in fields:
            run(True)
            m[p] ^= 1
            run(False)
            m[p] ^= 1
            run(False)
        for p in (0xC196, 0xC2FF):
            run(True)
            m[p] ^= 1
            run(False)
            m[p] ^= 1
            run(False)
        m[2, 0xA740] = 5
        run(False)
        run(True)
        return len(fields) + 3
    finally:
        g.stop(save=False)


def verify(rom):
    """On every would-be hit, compare retained masks to full reprojection.

    A temporary probe cartridge still computes eligibility in the original
    code. Only the successful return is redirected to compute the reference.
    """
    from lifts120 import POSES
    from measure90 import VIEW_SHARED, camera

    code, labels = asm()
    image = bytearray(rom)
    base = 108 * PAGE
    start, end = labels["Check"], labels["CheckEnd"]
    clipped = image[base + labels["Hit"]] == 0xC3
    cases = clip_checks(rom, labels) if clipped else 0
    if clipped:
        # Compare the retained untrimmed cache first. Restore the three
        # untrimmed call sites only in this temporary test cartridge.
        for src in ("Hit", "Reproject"):
            p = base + labels[src]
            image[p : p + 3] = code[labels[src] : labels[src] + 3]
        p = 244 * PAGE + labels["Dispatch"] + 1
        image[p : p + 2] = labels["Check"].to_bytes(2, "little")
        p = 244 * PAGE + labels["Tail"]
        image[p : p + 12] = bytes.fromhex("fa02ce d602 2005 2102ce 3600")
    assert image[base + start : base + end] == code[start:end]
    # The empty-list fast return also goes through Hit. Branch on Count
    # before testing so an empty list remains untouched.
    fields = key_checks(image, labels)
    hit = base + labels["Hit"]
    assert end < 0x4FE0
    image[hit : hit + 3] = bytes.fromhex("c3e04f")
    ptr = labels["Reproject"].to_bytes(2, "little")
    ref = bytes.fromhex("fa40a7 b7 c2") + ptr + bytes.fromhex("af ea0040 3c c9")
    assert not any(image[base + 0x4FE0 : base + 0x4FE0 + len(ref)])
    image[base + 0x4FE0 : base + 0x4FE0 + len(ref)] = ref
    c = camera(bytes(image))
    g = c.gb
    m = g.memory
    previous = []
    active = cleared = 0

    def snapshot():
        assert m[0xCE02] in (0, 1)
        return (m[0xCE02], bytes(m[6, 0xDD00:0xDFD0]) if m[0xCE02] else b"")

    def compare(begin):
        nonlocal active, cleared
        if begin:
            if m[2, 0xA740]:
                assert not previous
                previous.append(snapshot())
        elif previous:
            old = previous.pop()
            assert old == snapshot()
            if old[0]:
                active += 1
            else:
                cleared += 1

    try:
        g.hook_register(109, labels["Hit"], compare, True)
        g.hook_register(245, 0x6074, compare, False)
        for sector in (76, 81):
            for pose in POSES[sector]:
                c.view(
                    *pose, VIEW_SHARED, opened=tuple(i for i in POSES if i != sector)
                )
                g.button("b", delay=16)
                g.tick(120, True)
                g.button("a", delay=24)
                g.tick(300, True)
        assert active and cleared and not previous
    finally:
        g.stop(save=False)
    return dict(active=active, inactive=cleared, fields=fields, clip_lanes=cases)


def clip_checks(rom, labels):
    """Exercise two physical layers per lane and restoration after opening."""
    from io import BytesIO
    from random import Random
    from unittest.mock import patch

    import verify95
    from pyboy import PyBoy

    boot = verify95.BOOT.replace(
        "ld a,118", "ld a,10\n    ld [$0000],a\n    ld a,109"
    ).replace(
        "call $4000", f"ld a,2\n    ld [$4000],a\n    call ${labels['ClipHit']:04x}"
    )
    with patch.object(verify95, "BOOT", boot):
        shim = verify95.shim()
    test = bytearray(rom)
    for lo, hi in ((0x100, 0x103), (0x150, 0x190)):
        test[lo:hi] = shim[lo:hi]
    g = PyBoy(BytesIO(test), window="null", sound_emulated=False)
    m = g.memory
    rng = Random(121)
    depth = 114 * PAGE + 0x6900
    distances = [
        int.from_bytes(rom[depth + 2 * i : depth + 2 * i + 2], "little")
        for i in range(128)
    ]
    cases = 0
    try:
        g.set_emulation_speed(0)
        g.tick(120, False)
        assert m[0xC001] == 165
        m[2, 0xA780] = 1
        m[0xFF70] = 3
        for mode in range(4):
            layers = []
            for i in range(40):
                count = mode if mode < 3 else i % 3
                lane = []
                for j in range(count):
                    row = bytes(
                        rng.randrange(256) if j else (1 << (i % 8)) for _ in range(7)
                    )
                    lane.append((rng.randrange(5, 1024), int.from_bytes(row, "little")))
                layers.append(lane)

            def picture(cuts, z):
                rendered = bytearray()
                for lane, clip, x in zip(layers, cuts, z, strict=True):
                    row = bytearray()
                    for d, ink in lane:
                        if d > distances[x]:
                            ink &= ~((1 << (2 * clip)) - 1)
                        if ink:
                            row += d.to_bytes(2, "little") + ink.to_bytes(7, "little")
                    rendered += row.ljust(18, b"\0")
                return rendered

            original = picture(bytes(40), bytes(40))
            m[6, 0xDD00:0xDFD0] = original
            m[0xCE02] = int(any(original))
            m[2, 0xA7DC] = 0
            for n in [28, *range(28), 0, 28]:
                arming = n != 0
                cuts = [n] * 40
                z = [0 if n == 28 else rng.randrange(128) for _ in range(40)]
                m[1, 0xB300:0xB328] = cuts
                m[1, 0xB330:0xB358] = z
                m[2, 0xA7DB] = int(arming)
                m[0xC000] = 1
                for _ in range(4):
                    g.tick(1, False)
                    if not m[0xC000]:
                        break
                assert (
                    not m[0xC000]
                    and g.register_file.SP == 0xFFFE
                    and m[0xFF70] & 7 == 3
                )
                expected = picture(cuts, z)
                out = bytes(m[6, 0xDD00:0xDFD0])
                assert out == expected, (
                    mode,
                    n,
                    next(i for i in range(720) if out[i] != expected[i]),
                )
                assert m[0xCE02] == int(any(expected))
                cases += 40
    finally:
        g.stop(save=False)
    return cases
