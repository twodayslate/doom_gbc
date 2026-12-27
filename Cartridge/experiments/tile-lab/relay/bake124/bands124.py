"""Precompute page selection and visibility slots in live projector bank 115."""

from hashlib import sha256

from compile_relay import PAGE, checksum
from rgb102 import assemble

BANK = slice(115 * PAGE, 116 * PAGE)
PIN = "8c869d046547f4e2cb421fa9174d8dd16a2abd7a360df6384b22c28479322913"


def apply(data):
    assert sha256(data[BANK]).hexdigest() == PIN
    code, labels = assemble(__file__)
    start = BANK.start - PAGE
    for name in (
        "Drop",
        "Dry",
        "Roof",
        "Near",
        "Deck",
        "Inner",
        "Far",
        "Lower",
        "Rise",
        "Terminal",
    ):
        a, b = labels[name], labels[name + "End"]
        data[start + a : start + b] = code[a:b]
    # Each sky pointer was stored four times, once per fractional angle.
    old = data[start + 0x4E00 : start + 0x5000]
    ptr = bytes(old[i + j] for i in range(0, 256, 4) for j in (0, 256))
    for i in range(256):
        assert ptr[i // 4 * 2 : i // 4 * 2 + 2] == old[i : i + 257 : 256]
    a, b = labels["Sky"], labels["SkyEnd"]
    copy = data[start + 0x474B : start + 0x476E]
    assert copy[-1] == 0xC9 and b + len(copy) <= 0x4775
    data[start + a : start + b + len(copy)] = code[a:b] + copy
    data[start + 0x4F00 : start + 0x4F80] = ptr
    data[start + 0x4FC0 : start + 0x4FD4] = bytes(0x40 + 8 * i for i in range(20))
    # The level heights fit a signed difference (floor, ceiling and moving
    # ceiling range from -17 to +33). Preserve all 40 rows, saturating
    # off-table heights at row 0 or row 39 before adding depth and parity.
    data[start + 0x4E00 : start + 0x4F00] = bytes(
        0xD4 + min(i, 39) if i < 128 else 0xD4 for i in range(256)
    )


def _sample(rom):
    import expand
    from measure90 import VIEW_SHARED, camera, shots
    from verify96 import read

    c = camera(rom)
    gb = c.gb
    m = gb.memory
    clock, outputs, errors = [], [], []

    def stamp(enter):
        clock.append(gb._cycles())
        if not enter:
            try:
                outputs.append(read(gb))
            except Exception as exc:
                errors.append(exc)

    try:
        m[expand.BANK, expand.DIRECTORY : expand.DIRECTORY + 512] = bytes(512)
        gb.hook_register(115, 0x4098, stamp, True)
        gb.hook_register(115, 0x4503, stamp, False)
        for s in shots()[0]:
            if s.background:
                x, y, yaw = s.camera[:3]
                c.view(x - c.m.ox, c.m.oy - y, yaw, VIEW_SHARED, opened=s.opened)
                if errors:
                    raise errors[0]
    finally:
        gb.stop(save=False)
    assert len(outputs) == 492 and len(clock) == 984
    return outputs, [
        clock[i + 1] - clock[i] + clock[i + 3] - clock[i + 2]
        for i in range(0, len(clock), 4)
    ]


def verify(rom):
    import build123
    import verify110

    import angles124
    import compose124
    import clip124
    import install124

    # The relocated aperture routine requires the compact sky table.
    # Compare the page lookup alone, then also check the linked image.
    old = bytearray(build123.TARGET.read_bytes())
    angles124.apply(old)
    compose124.apply(old)
    trial = old.copy()
    apply(trial)
    projected = checksum(trial)
    clip124.apply(trial)
    install124.apply(trial)
    assert checksum(trial) == rom
    previous = checksum(old)
    # Exercise every depth and a range of clipped openings, including full
    # clip lists, clamped heights, sky transitions and both wet and dry risers.
    cases = list(verify110.cases())
    assert verify110.draw(previous, cases) == verify110.draw(rom, cases)
    a, before = _sample(previous)
    b, after = _sample(projected)
    final, _ = _sample(rom)
    assert final == b
    for i, (x, y) in enumerate(zip(a, b, strict=True)):
        assert x == y, (i, [k for k in x[0] if x[0][k] != y[0][k]])
    assert sum(after) < sum(before)
    return dict(
        transitions=len(cases),
        draws=len(after),
        left_right_results=len(a),
        before_mean=round(sum(before) / len(before), 2),
        after_mean=round(sum(after) / len(after), 2),
    )
