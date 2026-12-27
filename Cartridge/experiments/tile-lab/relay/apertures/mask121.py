"""Speed up two-layer grille rasterization and double-buffer tile reservation."""

from hashlib import sha256
from io import BytesIO
from random import Random
from struct import pack

from compile_relay import PAGE, checksum
from pyboy import PyBoy
from rgb102 import assemble

BASE = 234 * PAGE


def apply(data):
    code, labels = assemble(__file__)
    # Reuse the old routine bodies only. The atlas alias fallback, stock
    # grille hit path and general DMA upload are still the original code.
    for a, b, pin in (
        (
            0x525B,
            0x5382,
            "05205bad32bac979a752b8e5495a3e2c28152f829017bfb42798f58cbc89e525",
        ),
        (
            0x6985,
            0x6D95,
            "2513e0b0163ccdddada752fa92dd49f523bbf012376aea16f67c27d25f070412",
        ),
    ):
        assert sha256(data[BASE + a : BASE + b]).hexdigest() == pin
    spans = []
    for name in (
        "New",
        "Nibbles",
        "Paint",
        "Quads",
        "Allocate",
        "Reserve",
        "Prepare",
        "Back",
    ):
        a, b = labels[name], labels[name + "End"]
        assert all(b <= u or a >= v for u, v in spans)
        spans.append((a, b))
        data[BASE + a : BASE + b] = code[a:b]


def _launcher(data, func, clocks):
    """Execute the unchanged linked function with SRAM bank 3 and LCD off."""
    d = bytearray(data)
    d[0x100:0x103] = bytes.fromhex("c35001")
    # Keep the far-call bank shadow at FF90 in sync with MBC5 bank 235.
    code = bytes.fromhex(
        "f3 af ea ffff e040 31 00cf 3eeb e090 ea0020 3e0a ea0000 "
        "3e03 ea0040 af ea00c0 3ea5 ea01c0"
    )
    code += bytes.fromhex("fa00c0 b7 28fa cd") + pack("<H", func)
    done = 0x150 + len(code)
    code += bytes.fromhex("af ea00c0 18f1")
    d[0x150 : 0x150 + len(code)] = code
    gb = PyBoy(BytesIO(checksum(d)), window="null", sound_emulated=False)
    gb.set_emulation_speed(0)
    gb.tick(120, False)
    assert gb.memory[0xC001] == 165

    def stamp(_):
        clocks.append(gb._cycles())

    gb.hook_register(235, func, stamp, None)
    gb.hook_register(0, done, stamp, None)
    return gb


def _launch(g):
    m = g.memory
    m[0xC000] = 1
    for _ in range(24):
        g.tick(1, False)
        if not m[0xC000]:
            break
    assert not m[0xC000] and g.register_file.SP == 0xCF00
    # Tile bytes in bank zero VRAM, ownership arrays, map aliases,
    # quadrant cache, reserved ids, users, bank selection and footing.
    regions = [
        (0x8800, 0x9800),
        (0xA400, 0xA800),
        (0xAF00, 0xB300),
        (0xB860, 0xBB00),
        (0xFF70, 0xFF71),
        (0xC2F6, 0xC2F8),
    ]
    return (
        [bytes(m[a:b]) for a, b in regions]
        + [bytes(m[v, 0xD000:0xD400]) for v in (2, 3)]
        + [bytes(m[6, 0xDD00:0xDFD0])]
    )


def verify(rom, *, reference=None, candidate="v121"):
    """Run the same generated states in v120 and the actual linked candidate."""
    from build120 import TARGET
    from measure90 import VIEW_SHARED, camera

    old = TARGET.read_bytes() if reference is None else reference
    # Initialize the game data pointers used to repair an atlas alias.
    c = camera(old)
    try:
        c.view(3808, 1972, 64, VIEW_SHARED)
        state = bytes(c.gb.memory[0xC100:0xC300])
    finally:
        c.gb.stop(save=False)
    stats = {}
    count = 72
    for name, func in (("paint", 0x6AFB), ("prepare", 0x52D2)):
        timers = [[], []]
        players = [
            _launcher(r, func, clock)
            for r, clock in zip((old, rom), timers, strict=True)
        ]
        rng = Random(121)
        try:
            for case in range(count):
                lanes = bytearray()
                for _ in range(40):
                    for j in range(2):
                        z = (
                            rng.choice([0, 0, 5, 91, 9, 255, 256, 500, 65535])
                            if j <= case % 2
                            else 0
                        )
                        lanes.extend(
                            pack("<H", z) + (rng.randbytes(7) if z else bytes(7))
                        )
                start = (0, 1, 3, 32, 254, 255, 256)[case % 7]
                if case == 0:
                    lanes[:] = bytes(720)
                salt = rng.randbytes(0x1000)
                allocator = (
                    bytes((v % 6 == 0 for v in salt[:256]))
                    if case % 8
                    else bytes([1]) * 256
                )
                for player in players:
                    m = player.memory
                    m[0xC100:0xC300] = state
                    m[0xFF70] = 2 + case % 2
                    m[0xC2DB] = 3 - case % 2 if case % 3 else 0
                    m[0xC289] = 2 + case % 2
                    m[0xC2DC] = int(case % 3 != 0)
                    m[0xC2FF] = (9, 7, 5)[(case // 3) % 3]
                    m[0xC2FE] = 0
                    m[0xA400:0xA800] = salt[:1024]
                    m[0xAF00:0xB300] = salt[1024:2048]
                    m[0xB860:0xBB00] = salt[:672]
                    m[0xA500:0xA600] = allocator
                    m[0xB2C0:0xB2C2] = pack("<H", start)
                    m[0xB2CE:0xB2D0] = pack("<H", start)
                    m[7, 0xDE00:0xDF00] = (
                        bytes(256)
                        if case % 3 == 1
                        else bytes((x % 2 for x in salt[:256]))
                    )
                    m[6, 0xDD00:0xDFD0] = lanes
                    m[2, 0xD000:0xD400] = salt[2048:3072]
                    m[3, 0xD000:0xD400] = salt[3072:]
                a, b = map(_launch, players)
                for n, (u, v) in enumerate(zip(a, b, strict=True)):
                    assert u == v, (name, case, n)
            stats[name + "_cases"] = count
            for label, clock in zip(("v120", candidate), timers, strict=True):
                assert len(clock) == 2 * count
                stats[name + "_" + label + "_cycles"] = round(
                    (sum(clock[1::2]) - sum(clock[::2])) / count
                )
        finally:
            for player in players:
                player.stop(save=False)
    return stats
