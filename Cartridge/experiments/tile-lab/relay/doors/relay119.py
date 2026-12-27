"""Map moving steel doors onto the live Hangar projection in both subray passes."""

from functools import lru_cache

import art119
import edge118
from compile_relay import PAGE
from finish116 import BASE
from rgb102 import assemble

RASTER = 114 * PAGE
PACK = 115 * PAGE
COMBINE = 109 * PAGE
# Each of these tags used to require one or more door-only half bands
# (14,15). No other two-band material can select them in the Hangar.
TAGS = (44, 45, 46, 47, 5, 8, 19, 21, 26, 54, 55, 56)
BROWN = (3, 1)
BROWN_SEAM = (171, 1)


def profiles():
    slots = {
        p: i
        for i, p in enumerate(
            (art119.STRIPE, art119.FLANGE, art119.SEAM, BROWN_SEAM, art119.STEEL, BROWN)
        )
    }
    offsets, columns = bytearray(), {}
    for narrow in (False, True):
        for u in range(4, 64 if narrow else 128, 8):
            row = [art119.select(u, v, narrow) for v in range(4, 128, 8)]
            assert len(set(row[9:])) == 1
            profile = bytes(slots.setdefault(pair, len(slots)) for pair in row[:10])
            offsets.append(columns.setdefault(profile, 0x90 + len(columns) * 10))
    assert len(columns) <= 10 and len(offsets) == 24
    secret = bytes(slots[BROWN_SEAM if i in (2, 6) else BROWN] for i in range(10))
    assert len(slots) <= len(TAGS)
    return offsets, b"".join(columns).ljust(100, b"\0") + secret, slots


@lru_cache
def assembly():
    return assemble(__file__)


def apply(data):
    """Patch v118 after art119.apply. No actor, occlusion, or map-state changes."""
    offsets, values, slots = profiles()
    code, labels = assembly()
    # The v117 double-pass kernel enters at $40be and returns to $418d
    # unconditionally. Only this grid uses the old turn-cache holes.
    assert data[RASTER + 0x40D1 : RASTER + 0x40D4] == bytes.fromhex("c300d6")
    assert data[RASTER + 0x4573 : RASTER + 0x4578] == bytes.fromhex("f5c52120d4")
    for name, end in (
        ("Select", "SelectEnd"),
        ("Loop", "LoopEnd"),
        ("Across", "AcrossEnd"),
        ("Entry", "EntryEnd"),
        ("Thin", "ThinEnd"),
        ("Picked", "ProjectEnd"),
    ):
        a, b = labels[name], labels[end]
        data[RASTER + a : RASTER + b] = code[a:b]
    for branch in (0x42B2, 0x42B9):
        assert data[RASTER + branch : RASTER + branch + 2] == bytes(
            [0x30, 0x42BC - branch - 2]
        )
        data[RASTER + branch + 1] = 0x42F4 - branch - 2
    data[RASTER + 0x4578 : RASTER + 0x4590] = offsets
    data[RASTER + 0x4590 : RASTER + 0x45FE] = values

    # High nibble F plus an index is one complete door tile. A four-pixel
    # aperture fragment uses ordinary gray ink instead. Keep the marked
    # riser lookup, the wet/dry pass and all non-door pairs untouched.
    tags = bytes(TAGS[: len(slots)])
    for start in (0x5400, 0x7400):
        for addr in range(PACK + start, PACK + start + 2048, 256):
            assert all(
                data[addr + i] not in TAGS
                for i in range(256)
                if i >> 4 < 14 and i & 15 < 14
            )
            data[addr + 240 : addr + 240 + len(tags)] = tags
    for (tile, attr), k in slots.items():
        tag = tags[k]
        for page in range(0x4C00, 0x5000, 256):
            p = BASE + page + tag * 2
            data[p : p + 2] = bytes([tile, attr])
        # The 40-ray edge fitter uses only approximate neutral ramps.
        # Preserve the detailed right-hand tile at material boundaries.
        data[COMBINE + 0x5B00 + tag] = 0x5C + edge118.KEEP
        for i in range(edge118.KEEP + 1):
            data[COMBINE + 0x5C00 + i * 256 + tag] = 0

    # One unused edge class keeps a narrow lamp when only the left ray
    # hits it. Never merge over a jamb, aperture, or another panel type.
    left = TAGS[slots[art119.LAMP]]
    right = TAGS[slots[art119.STEEL]]
    q = 3
    assert q not in [
        x - 0x5C for x in data[COMBINE + 0x5B00 : COMBINE + 0x5B00 + edge118.FIRST]
    ]
    assert edge118.FIRST + q not in data[COMBINE + 0x5A00 : COMBINE + 0x5A86]
    data[COMBINE + 0x5B00 + left] = 0x5C + q
    p = COMBINE + 0x5C00 + 256 * q
    data[p : p + 256] = bytes(256)
    data[p + right] = 248
    for page, v in zip((0x4600, 0x4700), art119.LAMP):
        addr = BASE + page + 248
        assert data[addr] == 255
        data[addr] = v


def lookup(rom):
    """Expose the installed edge matrix to v117's two-pass split test."""
    return {
        (110, p): rom[COMBINE + p : COMBINE + p + n]
        for p, n in [(0x5A00, 134), (0x5B00, 256), (0x5C00, 256 * (edge118.KEEP + 1))]
    }


def faces():
    """Recover the leaf origins independently from both sides of the mesh."""
    from collections import defaultdict
    from precompute import BASE as CARTRIDGE, WAD
    import studio
    from test_episode_consistency import Mission, Wad

    wad = Wad(WAD)
    m = Mission(CARTRIDGE.read_bytes(), wad, 1)
    _, sides, walls, _ = studio.geometry(m, wad, aligned=True)
    leaves = defaultdict(list)
    for x, y, dx, dy, a, b in walls.tolist():
        if b < 0 or sides[a, 1] not in (9, 19, 22):
            continue
        sector = int(sides[b, 0])
        assert (dx == 0) != (dy == 0)
        width = abs(dx or dy)
        origin = min(x, x + dx) if dx else min(y, y + dy)
        assert sides[a, 4] == 0
        leaves[sector].append((origin, width, dx == 0))
    assert set(leaves) == {4, 68, 76, 81}
    for sector, sides in sorted(leaves.items()):
        assert len(sides) == 2 and sides[0] == sides[1]
        yield sector, *sides[0]


def verify(rom, *, stripe_slot=None, select=art119.select, setup=None):
    """Run bank 115 on the emulated CPU. Check both orientations, all
    distances, clipped apertures and the two quarter-height samples."""
    import io
    from unittest.mock import patch

    from pyboy import PyBoy
    import verify95

    # Reuse the test launcher only. The linked bank and material tables
    # are unchanged. The harness supplies a fractional lift in B and the
    # integer ceiling in A at the shared closed/moving entry point.
    boot = verify95.BOOT.replace("ld a,118", "ld a,115").replace(
        "call $4000",
        "ld hl,$c002\n    ld b,[hl]\n    inc hl\n    ld a,[hl]\n    call $4573",
    )
    with patch.object(verify95, "BOOT", boot):
        shim = verify95.shim()
    image = bytearray(rom)
    for lo, hi in ((0x100, 0x103), (0x150, 0x190)):
        image[lo:hi] = shim[lo:hi]
    gb = PyBoy(io.BytesIO(image), window="null", sound_emulated=False)
    checked = cells = stripes = wrap = 0
    guard = bytes(range(128, 192))
    slots = profiles()[2]
    try:
        gb.set_emulation_speed(0)
        gb.tick(120, False)
        m = gb.memory
        assert m[0xC001] == 165
        for sector, origin, width, vertical in faces():
            for reverse in (False, True):
                for depth in range(128):
                    for lift in (0, (depth % 8 + 1) * 8):
                        frac = (0, 2, 4, 6, -6, -4, -2)[depth % 7] if lift else 0
                        u = (depth * 9 + lift + 3) % width
                        world = origin + (width - 1 - u if reverse else u)
                        # Axis sign and tangent sign are independent.
                        negative = depth % 2
                        dirbits = (
                            int(reverse) + 2 * negative
                            if vertical
                            else 2 * int(not reverse) + negative
                        )
                        tangent = (depth * 23 + 71) % 256
                        source = (world + (tangent + 1 if negative else -tangent)) % 256
                        axis = 0 if vertical else 16
                        top, bottom = (depth % 9, 28 - depth % 4) if lift else (0, 28)
                        m[0xFFA0:0xFFA6] = bytes((top, bottom, 114, depth, 3, 8))
                        m[0xFFAC:0xFFAE] = bytes([source, source])
                        m[0xFFC0] = dirbits
                        # Poison the unused source. A live lift must read
                        # its tangent from the current crossing record.
                        m[0xFFA6:0xFFA8] = bytes([axis, 0 if lift else tangent])
                        m[0xD705:0xD707] = bytes([axis, tangent if lift else 0])
                        m[0xFFAF] = sector if lift else 253
                        m[0xFF9D] = 255 if lift else sector
                        m[0xFFA9:0xFFAB] = bytes([0xF0, 0xC1])
                        m[0xC1E0:0xC220] = guard
                        m[0xC002:0xC004] = bytes((frac % 256, 128 + lift // 8))
                        if setup is not None:
                            setup(m)
                        m[0xC000] = 1
                        gb.tick(1, False)
                        if m[0xC000]:
                            gb.tick(1, False)
                        assert not m[0xC000] and gb.register_file.SP == 0xFFFE
                        step = rom[RASTER + 0x5480 + depth]
                        ref = bytearray(guard)
                        y = top
                        stripe_count = 0
                        while y < bottom:
                            h = 4 * (41 - lift - frac) + (27 * step) // 2 - step * y
                            if h < 0:
                                break
                            if y % 2 or y + 1 == bottom or h < step:
                                ref[16 + y] = 3
                                y += 1
                                continue
                            h -= step
                            row = min(h // 32, 9)
                            if sector == 68:
                                pair = BROWN_SEAM if row in (2, 6) else BROWN
                            else:
                                pair = select(u, row * 8, sector == 81)
                            if stripe_slot is not None and pair == art119.STRIPE:
                                slot = stripe_slot(h, step)
                                stripe_count += int(slot != slots[art119.STEEL])
                            else:
                                if h % 32 >= 2 * step:
                                    if pair in (
                                        art119.FLANGE,
                                        art119.SEAM,
                                        art119.STRIPE,
                                    ):
                                        pair = art119.STEEL
                                    elif pair == BROWN_SEAM:
                                        pair = BROWN
                                stripe_count += int(pair == art119.STRIPE)
                                slot = slots[pair]
                            ref[16 + y : 18 + y] = bytes((15, slot))
                            cells += 1
                            y += 2
                        actual = bytes(m[0xC1E0:0xC220])
                        assert (
                            actual == ref and m[0xFFA0] == y and m[0xFFA1] == bottom
                        ), (
                            sector,
                            reverse,
                            depth,
                            lift,
                            u,
                            top,
                            bottom,
                            y,
                            ref.hex(),
                            actual.hex(),
                        )
                        assert stripe_count <= 1
                        stripes += stripe_count
                        wrap += int(y > 16)
                        checked += 1
    finally:
        gb.stop(save=False)
    assert stripes and wrap
    return dict(spans=checked, tiles=cells, stripes=stripes, page_crossings=wrap)
