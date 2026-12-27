"""Upper-edge clipping for hardware actors in moving apertures."""

from compile_relay import PAGE
from rgb102 import assemble


def apply(data):
    code, labels = assemble(__file__)
    for name, expected in (
        (
            "Cover",
            "f83177b72006f8417ec3e753f8377e4f87814f5e16002170dd19e57df83a77e17cf839775916002160dd19e57df83c77e17cf83b77",
        ),
        ("SmallGate", "ff" * 15),
        ("Small", "4fd6022004afc3144e2156dd3600f8297e8787ea54dd79b720053e01c3144e"),
        (
            "Stage",
            "3e05e070f8252a666f3601f8245e16002174dd194d44f8222a23025e16002178dd194d44f8237e027eb7282d237e878787f83b775e1600217cdd19e57df83c77e17cf83b77",
        ),
    ):
        old = bytes.fromhex(expected)
        start, end = labels[name], labels[name + "End"]
        off = 240 * PAGE + start
        assert data[off : off + len(old)] == old
        data[off : off + len(old)] = code[start:end].ljust(len(old), b"\0")
    start, end = labels["Sprites"], labels["SpritesEnd"]
    off = 108 * PAGE
    assert not any(data[off + start : off + end])
    assert (
        data[off + 0x4D00 : off + 0x4E00]
        == data[114 * PAGE + 0x6900 : 114 * PAGE + 0x6A00]
    )
    data[off + start : off + end] = code[start:end]


def verify(rom):
    """Compare real SM83 staging to a per-pixel model of the door overlap."""
    from io import BytesIO
    from random import Random
    from struct import pack
    from unittest.mock import patch

    import verify95
    from pyboy import PyBoy

    code, labels = assemble(__file__)
    for name, bank in (
        ("Small", 241),
        ("SmallGate", 241),
        ("Cover", 241),
        ("Stage", 241),
        ("Sprites", 109),
    ):
        lo, hi = labels[name], labels[name + "End"]
        base = (bank - 1) * PAGE
        assert rom[base + lo : base + hi] == code[lo:hi]
    boot = (
        verify95.BOOT.replace("$0190", "$0210")
        .replace("ld sp,$fffe", "ld sp,$c400")
        .replace(
            "ld a,118", "ld a,10\n    ld [$0000],a\n    ld a,109\n    ldh [$ff90],a"
        )
        .replace(
            "call $4000",
            f"""
    ld a,5
    ldh [$ff70],a
    ld b,1
    ld hl,${labels["TrySmall"]:04x}
    ld e,109
    call $3ea7
    ld [$c002],a
    ld a,[$c003]
    ld b,a
    ld hl,${labels["Try"]:04x}
    ld e,109
    call $3ea7
    ld [$c004],a
    and a
    jr z,.done
    ld a,1
    ldh [$ff70],a
    ld hl,${labels["Upload"]:04x}
    ld e,109
    call $3ea7
.done""",
        )
    )
    with patch.object(verify95, "BOOT", boot):
        shim = verify95.shim()
    test = bytearray(rom)
    for lo, hi in ((0x100, 0x103), (0x150, 0x210)):
        test[lo:hi] = shim[lo:hi]
    g = PyBoy(BytesIO(test), window="null", sound_emulated=False)
    m = g.memory
    rng = Random(121)
    depth = 114 * PAGE + 0x6900
    distances = [
        int.from_bytes(rom[depth + 2 * i : depth + 2 * i + 2], "little")
        for i in range(128)
    ]
    counts = [0, 0, 0]
    try:
        g.set_emulation_speed(0)
        g.tick(120, False)
        assert m[0xC001] == 165
        for i in range(384):
            slot = 1 + (i % 3)
            cols, rows = rng.choice(
                [(1, 1), (1, 3), (2, 3), (3, 4), (5, 1), (6, 3), (8, 2)]
            )
            center = rng.randint(1 - cols * 4, 158 + cols * 4)
            foot = rng.randint(1, 111 + rows * 16)
            top = foot - rows * 16
            left = center - cols * 4
            limit = rng.randint(max(1, top + 1), 112)
            z = rng.randint(1, 1200)
            active = i % 9 > 1
            mode = 9 if i % 9 else 2
            m[0xC2FF] = mode
            m[0xC196] = 0
            m[0xCE09] = limit
            m[1, 0xB329] = int(active or mode != 9)
            m[0xC420:0xC422] = bytes([cols, rows])
            m[0xC424:0xC427] = pack("<BH", slot, 0xDD70 + slot)
            m[0xC42A:0xC42C] = pack("<H", 0xC500)
            m[0xC503:0xC50F] = pack(
                "<hhHHHBB", center, foot, cols * 8, rows * 16, z, cols, rows
            )
            m[0xC433:0xC435] = pack("<h", center)
            m[0xC437] = slot
            m[0xC43E:0xC440] = pack("<h", foot)
            m[0xC443:0xC445] = pack("<H", z)
            cut = bytes(rng.randrange(29) if i % 4 else 28 for _ in range(40))
            ix = bytes(rng.randrange(128) if i % 4 else 0 for _ in range(40))
            m[1, 0xB300:0xB328] = cut
            m[1, 0xB330:0xB358] = ix
            cover = 1 + i % 2
            m[0xC003] = cover
            m[5, 0xDD70 + slot] = 1
            dest = 0xD000 + slot * 1024
            original = rng.randbytes(1023)
            m[1, dest : dest + 1023] = original
            cuts = [
                v * 4 if active and z > distances[j] else 0
                for v, j in zip(cut, ix, strict=True)
            ]
            visible = cuts[max(0, left) // 4 : (min(160, left + cols * 8) + 3) // 4]
            kind = (
                0
                if min(visible) >= min(limit, foot)
                else 2
                if max(visible) > max(0, top)
                else 1
            )
            expected = bytearray(original)
            if kind == 2:
                for x in range(cols * 8):
                    if 0 <= left + x < 160:
                        upper = cuts[(left + x) // 4]
                        if not upper:
                            continue
                        j = (x // 8) * rows * 32
                        for k in range(j, j + 2 * min(rows * 16, max(0, upper - top))):
                            expected[k] &= ~(128 >> (x % 8))
            m[0xC000] = 1
            for _ in range(4):
                g.tick(1, False)
                if not m[0xC000]:
                    break
            assert not m[0xC000] and g.register_file.SP == 0xC400 and m[0xFF70] & 7 == 5
            assert m[0xC002] == kind and m[0xC004] == (cover if kind else 0), (
                i,
                kind,
                m[0xC002:0xC005],
            )
            assert m[5, 0xDD70 + slot] == int(kind != 2)
            actual = bytes(m[1, dest : dest + 1023])
            assert actual == expected, (
                i,
                kind,
                center,
                foot,
                rows,
                cols,
                z,
                visible,
                next(k for k in range(1023) if actual[k] != expected[k]),
            )
            counts[kind] += 1
    finally:
        g.stop(save=False)
    assert all(counts)
    return dict(hidden=counts[0], unchanged=counts[1], partial=counts[2])
