"""Check the native shore pass against its original ROM and a tile-level model.

Run with relay/shore/run.sh stress after building both cartridges.
"""

from collections import Counter, defaultdict
from hashlib import sha256
from random import Random

from bench108 import BEFORE, OUT, PIN
from columns102 import save
from compile_relay import PAGE
from verify_relief92 import exercise


def panels():
    rng = Random(108)
    for key in range(256):
        for page in range(2):
            panel = bytearray(rng.randbytes(0x420))
            # Exercise the same contour on either side of the attribute flip.
            # Store the lower bit in the tile above and upper bit below.
            row = 9 + key % 4
            for col in (4, 15):
                i = 32 * row + col
                panel[i] = 144 + (key & 3)
                panel[i - 1] = 144 + ((key >> 2) & 3)
                panel[i + 1] = 144 + ((key >> 4) & 3)
                panel[i - 32] = 144 + ((key >> 6) & 1)
                panel[i + 32] = 144 + ((key >> 6) & 2)
            yield ("keys", 2 * key + page), bytes(panel)

    for n in range(128):
        panel = bytearray(rng.randbytes(0x420))
        # First/last columns and the flip boundary get live tiles. Supply
        # plausible but conflicting neighbors in the row and column padding.
        for row in range(8, 14):
            j = 32 * row
            panel[j : j + 20] = rng.choices(
                (0, 142, 143, 144, 145, 146, 147, 148, 149, 255), k=20
            )
            for x in (0, 9, 10, 19):
                panel[j + x] = 144 + ((n // 2 + row + x) % 4)
            # The floor phase tables cross pages in the 12 bytes skipped
            # between rows. Force reads on both sides of every such carry.
            panel[j + 1] = panel[j + 18] = 148
            panel[j + 20] = panel[j + 19] ^ (n // 8 & 3)
        panel[448:468] = rng.choices(range(144, 148), k=20)
        yield ("clipped", n), bytes(panel)

    for n in range(128):
        panel = bytearray(rng.randbytes(0x420))
        # The north bit must expire after a skipped row. Revisit every
        # column after one to four blank rows, including a bottom-row restart.
        start = 9 + (n // 2 % 4)
        for row in range(8, 14):
            j = row * 32
            if 8 < row <= start:
                panel[j : j + 20] = rng.choices((0, 127, 142, 143, 149, 255), k=20)
            else:
                panel[j : j + 20] = rng.choices(range(144, 148), k=20)
        yield ("resume", n), bytes(panel)


def model(rom, panel, phase, keys):
    """Use unmodified neighbors, independent of traversal order and history."""

    def side(j, visible, default):
        return panel[j] - 144 if visible and 144 <= panel[j] < 148 else default

    result = bytearray(panel)
    bank = (236 - 1) * PAGE  # Translate addresses in $4000..$7fff.
    floor = bank + 0x59CB + 192 * phase
    for row in range(2):
        for x in range(20):
            i = 32 * row + x
            if panel[i] == 148:
                result[i] = rom[bank + 0x598B + i]
    result[0x400:0x414] = bytes([255]) * 20
    for row in range(6):
        for x in range(20):
            offset = row * 32 + x
            i = 0x100 + offset
            if not 144 <= panel[i] <= 148:
                continue
            if panel[i] == 148:
                tile = 144
            else:
                center = panel[i] - 144
                west = side(i - 1, x > 0, center)
                east = side(i + 1, x < 19, center)
                # Each tile has two bits. Missing vertical neighbors repeat
                # the nearest bit of the center tile at the shared edge.
                north = side(i - 32, row > 0, center >> 1) & 1
                south = side(i + 32, row < 5, (center & 1) << 1) >> 1
                key = center | west << 2 | east << 4 | north << 6 | south << 7
                keys[x >= 10].add(key)
                tile = rom[bank + 0x5CCB + key]
                result[0x400 + x] = offset + 32 + (center & 1)
            if tile == 144:
                result[i] = rom[floor + offset]
                if x >= 10:
                    result[i + 0x200] |= 32
            else:
                result[i] = tile
                if tile not in (147, 151, 152):
                    result[i + 0x200] = 0
    return bytes(result)


def main():
    if not __debug__:
        raise RuntimeError("Enable assertions")
    old = BEFORE.read_bytes()
    assert sha256(old).hexdigest() == PIN
    after = OUT / "both.gbc"
    digest = sha256(after.read_bytes()).hexdigest()
    cases = list(panels())
    ref, actual = (exercise(p, cases) for p in (BEFORE, after))
    assert len(ref) == len(actual) == len(cases) * 4
    counts = Counter()
    coverage = defaultdict(lambda: (set(), set()))
    for (group, n), panel in cases:
        for phase in range(4):
            key = group, n, phase
            bucket = group, 2 + n % 2, phase
            expected = model(old, panel, phase, coverage[bucket])
            for label, image in (("before", ref[key]), ("after", actual[key])):
                if image != expected:
                    i = next(
                        j
                        for j, (a, b) in enumerate(zip(image, expected, strict=True))
                        if a != b
                    )
                    raise AssertionError(
                        (label, key, hex(0xD000 + i), image[i], expected[i])
                    )
            counts[bucket] += 1
    rows = []
    for bucket, count in sorted(counts.items()):
        group, page, phase = bucket
        left, right = coverage[bucket]
        if group == "keys":
            assert len(left) == len(right) == 256
        rows.append(
            dict(
                group=group,
                page=page,
                phase=phase,
                panels=count,
                left_keys=len(left),
                right_keys=len(right),
                matched_bytes=count * 0x420,
                sha256=digest,
            )
        )
    print(len(ref), "panels matched both cartridges and reference model")
    save(OUT / "shore-stress.csv", rows)


if __name__ == "__main__":
    main()
