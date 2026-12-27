"""Reuse identical door prefixes within a single Relay fan."""

from rgb102 import assemble
from compile_relay import PAGE


def apply(data, redraw=True):
    code, labels = assemble(__file__)
    base = 114 * PAGE
    assert data[base + 0x5EE6 : base + 0x5F00] == bytes([255]) * 26
    assert data[base + 0x428F : base + 0x429A] == bytes.fromhex(
        "f09d6f26d97e0600cd7345"
    )
    for name in ("Reset", "Probe", "Initial"):
        a, b = labels[name], labels[name + "End"]
        data[base + a : base + b] = code[a:b]
    for pc, old, branch, name in (
        (0x4098, "cd0056", 0xCD, "Reset"),
        (0x460E, "5f879f", 0xC3, "Probe"),
    ):
        addr = base + pc
        assert data[addr : addr + 3] == bytes.fromhex(old)
        data[addr : addr + 3] = bytes([branch]) + labels[name].to_bytes(2, "little")
    if redraw:
        a, b = labels["Redraw"], labels["RedrawEnd"]
        start = 247 * PAGE + a
        old = bytes.fromhex(
            "fafe c2b7 2812 f810 7ed6 0430 0bfa a6c1 b720 0521 a6c1 3602 f810 4e7e"
        )
        assert data[start : start + len(old)] == old
        data[start : start + len(old)] = code[a:b].ljust(len(old), b"\x00")
        a, b = labels["Enabled"], labels["EnabledEnd"]
        start = 247 * PAGE + a
        assert data[start : start + b - a] == bytes([255]) * (b - a)
        data[start : start + b - a] = code[a:b]


def verify(rom):
    """Compare actual CGB strip hits, misses and clipped spans with the uncached painter."""
    import io
    from unittest.mock import patch

    from pyboy import PyBoy
    import verify95

    _, labels = assemble(__file__)
    # The harness executes the same linked v120 painter with A = signed
    # height above the leaf, either directly or via the normal lookup.
    boot = verify95.BOOT.replace("ld a,118", "ld a,115").replace(
        "call $4000",
        f"""cp 3
    jr z,.reset
    cp 2
    ld a,[$c002]
    ld e,a
    jr z,.raw
    call $460e
    jr .done
.raw
    call ${labels["Probe.paint"]:04x}
    jr .done
.reset
    call ${labels["Reset"]:04x}
.done""",
    )
    with patch.object(verify95, "BOOT", boot):
        shim = verify95.shim()
    image = bytearray(rom)
    for lo, hi in ((0x100, 0x103), (0x150, 0x190)):
        image[lo:hi] = shim[lo:hi]
    gb = PyBoy(io.BytesIO(image), window="null", sound_emulated=False)
    m = gb.memory
    paints = []

    def run(command):
        m[0xC000] = command
        gb.tick(1, False)
        if m[0xC000]:
            gb.tick(1, False)
        assert not m[0xC000] and gb.register_file.SP == 0xFFFE

    def draw(ptr, command, height, depth, profile, clip):
        top, bottom = clip
        m[0xC002] = height % 256
        m[0xFFA0:0xFFA4] = bytes((top, bottom, 0, depth))
        m[0xFFB4] = 0x90 + profile * 10
        m[0xFFA9:0xFFAB] = ptr.to_bytes(2, "little")
        m[ptr - 1 : ptr + 29] = guard
        run(command)
        assert m[0xFFA1] == bottom
        return m[0xFFA0], bytes(m[ptr - 1 : ptr + 29])

    guard = bytes(range(190, 220))
    hits = misses = clipped = resets = 0
    try:
        gb.set_emulation_speed(0)
        gb.tick(120, False)
        gb.hook_register(115, labels["Probe.paint"], lambda _: paints.append(1), None)
        for profile in range(11):
            for height, depth in [(41, 11), (8, 31), (-18, 5), (34, 123)]:
                run(3)
                assert bytes(m[0xD444:0xD47B])[4::5] == bytes([255]) * 11
                resets += 1
                # Include a repeated profile after invalidating the old fan,
                # a change to each individual key, and vertical clipping.
                full = (0, 28)
                cases = [
                    (height, depth, full, False),
                    (height, depth, full, True),
                    (height, depth + 1, full, False),
                    (height, depth + 1, full, True),
                    (height - 2, depth + 1, full, False),
                    (height - 2, depth + 1, (1, 28), False),
                    (height - 2, depth + 1, (0, 27), False),
                    (height - 2, depth + 1, full, True),
                ]
                for i, (z, d, clip, hit) in enumerate(cases):
                    expected = draw(0xC500, 2, z, d, profile, clip)
                    paints.clear()
                    actual = draw(0xC1D0 + 32 * i, 1, z, d, profile, clip)
                    assert actual == expected, (profile, z, d, clip, expected, actual)
                    assert len(paints) == int(not hit), (profile, z, d, clip, hit)
                    hits += hit
                    misses += not hit
                    clipped += clip != full
    finally:
        gb.stop(save=False)
    return dict(hits=hits, misses=misses, clipped=clipped, fans=resets)
