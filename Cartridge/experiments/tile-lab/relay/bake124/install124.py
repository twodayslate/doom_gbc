"""Compile the WRAM installation paths in existing bank 20 gaps."""

from clip124 import SOURCE
from rgb102 import assemble


def apply(data):
    code, labels = assemble(__file__)

    def put(pc, block, expected=None):
        pos = SOURCE + pc
        before = bytes.fromhex(expected) if expected else b"\xff" * len(block)
        assert len(before) == len(block) and data[pos : pos + len(block)] == before
        data[pos : pos + len(block)] = block

    def jump(label):
        return b"\xc3" + labels[label].to_bytes(2, "little")

    assert data[SOURCE + 0x455D : SOURCE + 0x4566] == bytes.fromhex(
        "26d97ec37345c3d44f"
    )
    assert data[SOURCE + 0x4059 : SOURCE + 0x4062] == bytes.fromhex(
        "06d32a121c0520fac1"
    )
    put(0x4059, b"\x06\x03" + jump("Transfer"), "06d32a121c")
    put(0x44E2, jump("Install"), "216345")
    put(0x44A2, jump("Plain"), "215d45")
    for name in ("Transfer", "Install"):
        a, b = labels[name], labels[name + "End"]
        put(a, code[a:b])


def _measure(rom, *, resident):
    """Time just the three installation blocks with interrupts disabled."""
    import io
    from unittest.mock import patch

    import verify95
    from pyboy import PyBoy

    entry = verify95.BOOT.replace("ld a,118", "ld a,20").replace(
        "call $4000", "call $c010"
    )
    with patch.object(verify95, "BOOT", entry):
        boot = verify95.shim()
    image = bytearray(rom)
    for start, end in ((0x100, 0x103), (0x150, 0x190)):
        image[start:end] = boot[start:end]
    plain = rom[SOURCE + 0x455D : SOURCE + 0x4563]
    active = rom[SOURCE + 0x4563 : SOURCE + 0x4563 + (3 if resident else 69)]
    blocks = (
        ("cold", 0x4053, 0x4061, 0xD600, rom[SOURCE + 0x4300 : SOURCE + 0x43D3]),
        ("plain", 0x44A2, 0x4400, 0xD780, plain),
        ("active", 0x44E2, 0x44EC, 0xD780, active),
    )
    for _, _, stop, _, _ in blocks:
        image[SOURCE + stop] = 0xC9
    gb = PyBoy(io.BytesIO(image), window="null", sound_emulated=False)
    times = {}
    try:
        gb.set_emulation_speed(0)
        gb.tick(120, False)
        m = gb.memory
        assert m[0xC001] == 0xA5
        ticks = []

        def stamp(_):
            ticks.append(gb._cycles())

        for label, start, stop, dest, expected in blocks:
            gb.hook_register(20, start, stamp, 0)
            gb.hook_register(20, stop, stamp, 0)
            for bank in range(1, 8):
                m[0xFF70] = bank
                guard = bytes([0xA0 + bank]) * 4096
                m[0xD000:0xE000] = guard
                ticks.clear()
                m[0xC010:0xC013] = b"\xc3" + start.to_bytes(2, "little")
                m[0xC000] = 1
                for _ in range(2):
                    gb.tick(1, False)
                    if m[0xC000] == 0:
                        break
                assert (
                    m[0xC000] == 0 and gb.register_file.SP == 0xFFFE and len(ticks) == 2
                )
                begin = dest - 0xD000
                assert (
                    bytes(m[0xD000:0xE000])
                    == guard[:begin] + expected + guard[begin + len(expected) :]
                )
                elapsed = ticks[1] - ticks[0]
                assert times.setdefault(label, elapsed) == elapsed
    finally:
        gb.stop(save=False)
    return times


def verify(rom):
    import build123
    from clip124 import PROJECT

    base = build123.TARGET.read_bytes()
    original = base[SOURCE + 0x4563 : SOURCE + 0x45A8]
    assert rom[SOURCE + 0x4563 : SOURCE + 0x4566] == bytes.fromhex("c3d44f")
    assert rom[PROJECT + 0x4FD4 : PROJECT + 0x4FDD] == original[:6] + bytes.fromhex(
        "c3804f"
    )
    assert rom[PROJECT + 0x4F80 : PROJECT + 0x4FBF] == original[6:]
    old = _measure(base, resident=False)
    new = _measure(rom, resident=True)
    assert all(new[k] < old[k] for k in old)
    return dict(
        banks=7,
        kernel_bytes=211,
        active_before_bytes=69,
        active_after_bytes=3,
        **{
            f"{k}_{timing}": cycles
            for timing, stats in (("before", old), ("after", new))
            for k, cycles in stats.items()
        },
    )
