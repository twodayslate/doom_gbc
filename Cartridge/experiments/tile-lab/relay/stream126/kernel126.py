"""Select camera fractional correction once per axis before tracing the fan."""

from hashlib import sha256

from compile_relay import PAGE, checksum
from rgb102 import assemble

BASE = 19 * PAGE
BANK = slice(20 * PAGE, 21 * PAGE)
PIN = "f8c0fe699fa1afd7f66c08547ba122ee87fe22814152bf026f868ba7f7646197"


def apply(data):
    assert sha256(data[BANK]).hexdigest() == PIN
    code, labels = assemble(__file__)
    # D62A..D62B were dead after v125's JP $4200. Slide the copy loop
    # two bytes into that hole. Its branches are all relative and internal.
    assert data[BASE + 0x4327 : BASE + 0x432A] == bytes.fromhex("c30042")
    assert labels["ProjectEnd"] == 0x43D3
    data[BASE + 0x432A : BASE + 0x4370] = data[BASE + 0x432C : BASE + 0x4372]
    a, b = labels["Column"], labels["ColumnEnd"]
    assert labels["Ray"] == 0x40CE and b <= 0x40D4
    assert data[114 * PAGE + a : 114 * PAGE + b] == bytes([0xF0, 0xA8]) + code[
        a + 3 : labels["Ray"]
    ] + bytes.fromhex("c300d6c0")
    data[114 * PAGE + a : 114 * PAGE + b] = code[a:b]
    # Shift the tail one byte earlier after replacing LDH with LD A,L.
    data[BASE + 0x4207 : BASE + 0x4223] = data[BASE + 0x4208 : BASE + 0x4224]
    for name in ("Address", "Yaw", "X", "Y", "PatchX", "PatchY", "Entry", "Project"):
        a, b = labels[name], labels[name + "End"]
        if name.startswith("Patch"):
            assert data[BASE + a : BASE + b] == bytes(b - a)
        data[BASE + a : BASE + b] = code[a:b]


def _sample(rom, ray_pc):
    """Time the new camera setup as well as the v125 hot path."""
    from unittest.mock import patch

    import measure90
    import ray125

    camera = measure90.camera
    elapsed = []

    def timed(*args, **kwargs):
        cam = camera(*args, **kwargs)
        gb = cam.gb

        def stamp(start):
            if start:
                elapsed.append(gb._cycles())
            else:
                elapsed[-1] = gb._cycles() - elapsed[-1]

        gb.hook_register(20, 0x4165, stamp, True)
        gb.hook_register(20, 0x4196, stamp, False)
        return cam

    with patch.object(measure90, "camera", timed):
        rays, hot = ray125._sample(rom, ray_pc=ray_pc)
    assert len(elapsed) == 246 and all(0 < t < 50000 for t in elapsed)
    return rays, hot, sum(elapsed) / len(elapsed)


def _distances(rom):
    """Run both axis paths over every signed byte, toggling the correction."""
    import io
    from unittest.mock import patch

    import verify95
    from pyboy import PyBoy

    # The probe returns immediately after camera setup. WRAM traps at both
    # table lookups publish the calculated distance, including modulo wrap.
    image = bytearray(rom)
    entry = verify95.BOOT.replace("ld a,118", "ld a,20").replace(
        "call $4000", "call $c010"
    )
    with patch.object(verify95, "BOOT", entry):
        boot = verify95.shim()
    for a, b in ((0x100, 0x103), (0x150, 0x190)):
        image[a:b] = boot[a:b]
    image[BASE + 0x4196] = 0xC9
    _, labels = assemble(__file__)
    gb = PyBoy(io.BytesIO(image), window="null", sound_emulated=False)
    cases = 0
    try:
        gb.set_emulation_speed(0)
        gb.tick(120, False)
        m = gb.memory
        assert m[0xC001] == 0xA5
        m[0xFF70] = 1
        m[0xD600:0xD6D3] = image[BASE + 0x4300 : BASE + 0x43D3]
        for axis in (0, 1):
            pc = labels[f"Frac{axis}.ready"] + 0x9300
            m[pc : pc + 4] = bytes.fromhex("ea05c0c9")  # LD [$c005],A / RET
        # CALL $4149 / LD HL,$d700 / JP Project
        pc = labels["Project"] + 0x9300
        m[0xC010:0xC019] = bytes.fromhex("cd49412100d7c3") + pc.to_bytes(2, "little")
        for fraction in (0, 1, 0):
            for origin in (1, 2):
                position = origin * 8 + fraction * 4 - 2
                m[0xC182:0xC186] = bytes([position, 0]) * 2
                for value in range(256):
                    delta = ((value & 254) - origin + 128) % 256 - 128
                    expected = abs(2 * delta - fraction) % 256
                    m[0xD700] = value
                    m[0xC005] = expected ^ 255
                    m[0xC000] = 1
                    gb.tick(1, False)
                    if m[0xC000]:
                        gb.tick(1, False)
                    assert m[0xC000] == 0 and m[0xC005] == expected
                    cases += 1
    finally:
        gb.stop(save=False)
    return cases


def verify(rom):
    import build125

    reference = bytearray(rom)
    old = build125.TARGET.read_bytes()
    reference[BANK] = old[BANK]
    _, labels = assemble(__file__)
    col = slice(114 * PAGE + labels["Column"], 114 * PAGE + labels["ColumnEnd"])
    reference[col] = old[col]
    trial = reference.copy()
    apply(trial)
    assert checksum(trial) == rom
    rays, old_hot, old_setup = _sample(checksum(reference), 0x40CD)
    final, hot, setup = _sample(rom, labels["Ray"])
    before, after = old_hot + old_setup, hot + setup
    assert rays == final and after < before
    return dict(
        draws=len(rays) // 40,
        axis_checks=_distances(rom),
        rays=len(rays),
        crossings=sum(len(r) // 4 for r, _ in rays),
        hot_before=round(old_hot, 2),
        hot_after=round(hot, 2),
        setup_before=round(old_setup, 2),
        setup_after=round(setup, 2),
        before_mean=round(before, 2),
        after_mean=round(after, 2),
    )
