"""Bake 3x20 projection selectors and adjacent slope/texture-direction pages."""

import build123
from build_columns90 import angles
from compile_relay import PAGE, checksum
from rgb102 import assemble

BASE = 19 * PAGE
TRIPLE = 0x7000


def apply(data):
    code, labels = assemble(__file__)
    prev = bytes(data[BASE : BASE + 2 * PAGE])
    assert prev[0x440D:0x4413] == bytes.fromhex("11e9d6cd5e44")
    assert prev[0x4600:0x4650] == angles(40)
    assert prev[0x46C0:0x46E8] == angles(20)
    assert prev[0x7D00:0x8000] == b"\xff" * 768
    for name in ("Select", "Skip"):
        a = labels[name]
        b = labels[name + "End"]
        data[BASE + a : BASE + b] = code[a:b]
    for f in range(4):
        old = 0x7400 + 512 * f
        delta = 0x6E00 + 256 * f
        dest = BASE + TRIPLE + 768 * f
        data[dest : dest + 768] = prev[old : old + 512] + prev[delta : delta + 256]
    for p, offset in enumerate((0x4614, 0x463C, 0x46D4)):
        dest = BASE + 0x7D00 + p * 256
        data[dest : dest + 20] = bytes(
            (TRIPLE >> 8) + 3 * ((i - 0x74) // 2) for i in prev[offset : offset + 20]
        )


def _sample(rom):
    import expand
    from measure90 import VIEW_SHARED, camera, shots

    c = camera(rom)
    gb = c.gb
    m = gb.memory
    rays, kernel, setup = [], [], []

    def probe(t):
        if t == 0:
            kernel.append(gb._cycles())
        elif t == 1:
            kernel[-1] = gb._cycles() - kernel[-1]
            rec = bytes(m[0xD700 : 0xD704 + m[0xFF9C]])
            rays.append((rec, m[0xFF9D] if rec[-1] == 253 else None))
        elif t == 2:
            setup.append(gb._cycles())
        else:
            setup[-1] = gb._cycles() - setup[-1]

    try:
        m[expand.BANK, expand.DIRECTORY : expand.DIRECTORY + 512] = bytes(512)
        for i, (bank, pc) in enumerate(
            [(20, 0x4200), (115, 0x418D), (20, 0x4407), (115, 0x4098)]
        ):
            gb.hook_register(bank, pc, probe, i)
        for s in shots()[0]:
            if s.background:
                x, y, yaw = s.camera[:3]
                c.view(x - c.m.ox, c.m.oy - y, yaw, VIEW_SHARED, opened=s.opened)
    finally:
        gb.stop(save=False)
    assert len(rays) == len(kernel) == 9840 and len(setup) == 492
    return rays, (sum(kernel) + sum(setup)) / 246


def verify(rom):
    previous = bytearray(rom)
    original = build123.TARGET.read_bytes()
    for start, end in [
        (0x4200, 0x4243),
        (0x440D, 0x4413),
        (0x7000, 0x7C00),
        (0x7D00, 0x8000),
    ]:
        section = slice(BASE + start, BASE + end)
        previous[section] = original[section]
    trial = previous.copy()
    apply(trial)
    assert checksum(trial) == rom
    old = previous[BASE : BASE + 2 * PAGE]
    new = rom[BASE : BASE + 2 * PAGE]
    for p, offset in enumerate((0x4614, 0x463C, 0x46D4)):
        for i in range(20):
            slope = old[offset + i]
            assert slope in (0x74, 0x76, 0x78, 0x7A)
            assert new[0x7D00 + 256 * p + i] == 0x70 + 3 * ((slope - 0x74) // 2)
    for page in range(0x50, 0x69):
        for yaw in range(256):
            shift = old[page * 256 + yaw]
            for f in range(4):
                dest = TRIPLE + 768 * f
                src = 0x7400 + 512 * f
                assert (
                    new[dest + yaw] == old[src + yaw]
                    and new[dest + 256 + yaw] == old[src + 256 + yaw]
                )
                assert new[dest + 512 + shift] == old[0x6E00 + 256 * f + shift]
    a, before = _sample(checksum(previous))
    b, after = _sample(rom)
    assert a == b and after < before
    return dict(
        selectors=60,
        heading_tests=25 * 256 * 4,
        rays=len(a),
        draws=len(a) // 40,
        before_mean=round(before, 2),
        after_mean=round(after, 2),
    )
