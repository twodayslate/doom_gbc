"""Integer 64-unit use rays. Derive the slope table from the installed sine."""

from compile_relay import PAGE
from rgb102 import assemble


def apply(data):
    image, labels = assemble(__file__)
    start = labels["Aim"]
    assert start == 0x4144
    offset = 96 * PAGE
    assert not any(data[offset + start : offset + 0x5886])
    sine = data[253 * PAGE + 0x4091 : 253 * PAGE + 0x4191]
    data[offset + start : offset + labels["AimEnd"]] = image[start : labels["AimEnd"]]
    data[offset + 0x4800 : offset + 0x4900] = sine
    ptr = 0x4B00
    slopes = {}

    def mag(a):
        return min(a, 256 - a)

    for yaw in range(256):
        n = mag(sine[(yaw + 64) % 256])
        m = mag(sine[yaw])
        if (n, m) not in slopes:
            slopes[n, m] = ptr
            values = [n]
            for d in range(n + 1 if n else 0):
                q, r = divmod(d * m, n)
                values.append(2 * q + int(bool(r)))
            data[offset + ptr : offset + ptr + len(values)] = bytes(values)
            ptr += len(values)
        addr = slopes[n, m]
        data[offset + 0x4900 + yaw] = addr & 255
        data[offset + 0x4A00 + yaw] = addr >> 8
    assert ptr <= 0x5886
    call = 237 * PAGE + 0x65D4
    assert data[call : call + 5] == bytes.fromhex("1efe219141")
    data[call : call + 5] = bytes((0x1E, 97, 0x21, 0x44, 0x41))


def cases(sine):
    """Both axes and both edges at every heading, plus ties and fallbacks."""
    for yaw in range(256):
        dx, dy = sine[(yaw + 64) % 256], sine[yaw]
        for horizontal in (0, 1):
            n, t = (dy, dx) if horizontal else (dx, dy)
            extent = (32 if yaw % 2 else 64) * (-1 if n < 0 else 1)
            # Test on and to either side of the exact endpoint, at zero
            # distance and at the 64-unit limit (plus one outside).
            for d, offset in [
                (0, 0),
                (abs(n), 0),
                (abs(n) + 1, 0),
                (abs(n) * 2 // 3, 0),
                (abs(n) * 2 // 3, -1),
                (abs(n) * 2 // 3, 1),
                (abs(n) // 2, -2 * abs(extent)),
                (abs(n) // 2, -2 * abs(extent) - 1),
            ]:
                u = d if n >= 0 else -d
                v = d * t // max(abs(n), 1) + abs(extent) + offset
                line = (v, u, -extent, 0) if horizontal else (u, v, 0, extent)
                yield yaw, [line], True, False, 0, 9
    for line in ((44, 0, 0, 64), (44, 0, 0, -64), (16, 0, 0, 32), (0, 0, 0, 64)):
        for visible in (False, True):
            yield 0, [(60, 0, 0, 64), line, line], visible, False, 0, 9
    for line in ((23, 0, 1, 32), (26, 0, 0, 65), (30, 1, 0, -130)):
        yield 0, [line], True, True, 0, 9
    yield 0, [], True, False, 0, 9
    yield 0, [(50, 0, 0, 64)], True, True, 1, 9
    yield 0, [(50, 0, 0, 64)], True, True, 0, 8
    yield 0, [(2, -32767, 0, 64)], True, False, 0, 9


def verify(rom):
    """Exercise the linked use ray on the SM83 against the source cross products.

    Replace clear_to_action with an endpoint recorder and a controlled
    visibility decision. The door controller tests retain real visibility.
    """
    from io import BytesIO
    from struct import pack, unpack
    from unittest.mock import patch

    import verify95
    from pyboy import PyBoy

    call = 237 * PAGE + 0x65D4
    assert rom[call : call + 5] == bytes.fromhex("1e61214441")
    boot = verify95.BOOT.replace("ld a,118", "ld a,97").replace(
        "call $4000", "call $4144\n    ld [$c003],a"
    )
    with patch.object(verify95, "BOOT", boot):
        shim = verify95.shim()
    image = bytearray(rom)
    for lo, hi in ((0x100, 0x103), (0x150, 0x190)):
        image[lo:hi] = shim[lo:hi]
    hook = 237 * PAGE + 0x4F3B
    image[hook : hook + 4] = bytes.fromhex("fa05c0 c9")
    gb = PyBoy(BytesIO(image), window="null", sound_emulated=False)
    m = gb.memory
    sine = unpack("256b", rom[253 * PAGE + 0x4091 : 253 * PAGE + 0x4191])
    traced = []
    slow = []

    def observe(_):
        p = gb.register_file.SP + 6
        traced.append(unpack("<hh", bytes(m[p : p + 4])))

    def expected(yaw, lines, visible):
        dx, dy = sine[(yaw + 64) % 256], sine[yaw]
        reach, found = 64, 255
        ends = []
        for i, (x, y, hx, hy) in enumerate(lines):
            den = dx * hy - dy * hx
            delta = 64 * (x * hy - y * hx)
            if den <= 0 or abs(x * dy - y * dx) > den or not 0 <= delta <= reach * den:
                continue
            z = delta // den
            if z > 16:
                ends.append(
                    (2048 + int((z - 12) * dx / 64), 2048 + int((z - 12) * dy / 64))
                )
                if not visible:
                    continue
            if found == 255 or z < reach:
                reach, found = z, i
        return found, ends

    total = hits = checks = fallbacks = 0
    try:
        gb.set_emulation_speed(0)
        gb.tick(120, False)
        assert m[0xC001] == 165
        gb.hook_register(238, 0x4F3B, observe, None)
        gb.hook_register(254, 0x4191, slow.append, True)
        m[0xC182:0xC186] = pack("<HH", 2048, 2048)
        m[0xFF90] = 97
        m[7, 0xD700:0xD703] = bytes(range(3))
        for yaw, lines, visible, legacy, level, mode in cases(sine):
            slow.clear()
            traced.clear()
            m[0xC196] = level
            m[0xC2FF] = mode
            m[0xC005] = int(visible)
            m[0xC197] = yaw
            m[0xC280] = len(lines)
            for i, (x, y, hx, hy) in enumerate(lines):
                m[7, 0xD000 + i * 8 : 0xD004 + i * 8] = pack("<hh", 2048 + x, 2048 + y)
                m[7, 0xD400 + i * 4 : 0xD404 + i * 4] = pack("<hh", hx, hy)
            m[0xC000] = 1
            for _ in range(5):
                gb.tick(1, False)
                if not m[0xC000]:
                    break
            assert not m[0xC000] and gb.register_file.SP == 0xFFFE, (
                total,
                hex(gb.register_file.PC),
                hex(gb.register_file.SP),
                m[0xC000],
            )
            line, ends = expected(yaw, lines, visible)
            assert m[0xC003] == line and bool(slow) == legacy, (
                yaw,
                lines,
                line,
                m[0xC003],
                slow,
            )
            # A losing tie can skip its line-of-sight query.
            assert traced == ends[: len(traced)] and (
                len(lines) > 1 or traced == ends
            ), (yaw, lines, ends, traced)
            total += 1
            hits += int(line != 255)
            checks += len(traced)
            fallbacks += int(bool(slow))
    finally:
        gb.stop(save=False)
    return dict(
        rays=total,
        headings=256,
        selected=hits,
        sight_checks=checks,
        fallbacks=fallbacks,
    )
