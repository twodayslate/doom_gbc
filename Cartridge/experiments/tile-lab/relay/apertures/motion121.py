"""Stage active door coverage and optional moving-frame sampling."""

from build_columns90 import angles
from compile_relay import PAGE
from rgb102 import assemble


def apply(data, *, single=False):
    code, labels = assemble(__file__)

    def put(bank, pc, new, old):
        i = (bank - 1) * PAGE + pc
        assert data[i : i + len(new)] == old, (
            bank,
            hex(pc),
            data[i : i + len(new)].hex(),
        )
        data[i : i + len(new)] = new

    for bank, name in (
        (20, "Dispatch"),
        (20, "Nearby"),
        (234, "Reset"),
        (116, "Merge"),
    ):
        pc = labels[name]
        chunk = code[pc : labels[name + "End"]]
        old = bytes.fromhex("3e01122100551e6ec3a73e") if name == "Merge" else b""
        put(bank, pc, chunk, old.ljust(len(chunk), b"\xff"))
    put(
        234,
        0x79B0,
        bytes.fromhex("cd8770 18 09") + bytes(9),
        bytes.fromhex("21004036032130b83600afea0040"),
    )
    put(115, 0x4570, bytes.fromhex("c380d7"), bytes.fromhex("26d97e"))
    put(20, 0x419B, bytes.fromhex("c39b44"), bytes.fromhex("c30044"))
    put(20, 0x4427, b"\xd0", b"\xc8")
    put(20, 0x46C0, angles(20), b"\xff" * 40)
    table = approach_table()
    put(20, 0x4700, table, b"\xff" * len(table))
    if not single:
        p = labels["Gate"]
        put(20, p, bytes.fromhex("c30044"), code[p : p + 3])


def approach_table():
    """Derive the near side, far side, and normals of rectangular leaves."""
    import struct
    from collections import defaultdict

    import studio
    from precompute import BASE, WAD
    from test_episode_consistency import Mission, Wad

    wad = Wad(WAD)
    m = Mission(BASE.read_bytes(), wad, 1)
    _, sides, walls, _ = studio.geometry(m, wad, aligned=True)
    leaves = defaultdict(list)
    for x, y, dx, dy, a, b in walls.tolist():
        if b < 0 or sides[a, 1] not in (9, 19, 22):
            continue
        assert (dx == 0) != (dy == 0)
        sector = int(sides[b, 0])
        leaves[sector].append(
            (0x82, x, min(y, y + dy), abs(dy), 0)
            if dy
            else (0x84, y, min(x, x + dx), abs(dx), 64)
        )
    entries = bytearray(128)
    assert set(leaves) == {4, 68, 76, 81}
    for sector, faces in sorted(leaves.items()):
        (addr, lo, span, width, yaw), (addr2, hi, span2, width2, yaw2) = sorted(faces)
        assert (addr, span, width, yaw) == (addr2, span2, width2, yaw2) and lo < hi
        entries[sector] = len(entries)
        entries.extend(struct.pack("<BHHHBB", addr, lo, hi, span, width, yaw))
    assert len(entries) <= 256
    return entries


def verify(rom):
    """Run the compiled approach selector, including wraparound headings."""
    from io import BytesIO
    from struct import pack
    from unittest.mock import patch

    import verify95
    from pyboy import PyBoy

    boot = verify95.BOOT.replace("ld a,118", "ld a,20").replace(
        "call $4000",
        "ld a,[$c002]\n    ld c,a\n    call $4650\n    ld a,0\n    adc 0\n    ld [$c003],a",
    )
    with patch.object(verify95, "BOOT", boot):
        shim = verify95.shim()
    image = bytearray(rom)
    for lo, hi in ((0x100, 0x103), (0x150, 0x190)):
        image[lo:hi] = shim[lo:hi]
    g = PyBoy(BytesIO(image), window="null", sound_emulated=False)
    total = short = 0

    def one(sector, x, y, yaw, want):
        nonlocal total, short
        m[0xC002] = sector
        m[0xC182:0xC186] = pack("<HH", x, y)
        m[0xC197] = yaw % 256
        m[0xC000] = 1
        g.tick(1, False)
        if m[0xC000]:
            g.tick(1, False)
        assert not m[0xC000] and g.register_file.SP == 0xFFFE
        assert m[0xC003] == want, (sector, x, y, yaw, want, m[0xC003])
        total += 1
        short += int(want)

    try:
        g.set_emulation_speed(0)
        g.tick(120, False)
        m = g.memory
        assert m[0xC001] == 165
        # Independent map boundaries, including the two ends of the secret.
        for sector, x, y, half, thickness, yaw in (
            (4, 2344, 496, 64, 8, 0),
            (68, 3728, 1840, 64, 16, 0),
            (81, 2640, 3808, 32, 8, 64),
            (76, 2024, 3808, 64, 8, 64),
        ):
            for sign in (-1, 1):

                def test(r, s, a):
                    p = x + sign * (thickness + r), y + s
                    if yaw:
                        p = p[::-1]
                    one(
                        sector,
                        *p,
                        yaw + (128 if sign == 1 else 0) + a,
                        1 <= r <= 80 and -half <= s < half and abs(a) <= 32,
                    )

                for angle in range(-128, 128):
                    test(43, 0, angle)
                for r in (0, 1, 80, 81, 256, 1024):
                    for s in (-half - 1, -half, half - 1, half):
                        test(r, s, 0)
        for sector in (0, 5, 75, 82, 127, 128, 255):
            one(sector, 2292, 496, 0, False)
    finally:
        g.stop(save=False)
    return dict(cases=total, single=short, dual=total - short)
