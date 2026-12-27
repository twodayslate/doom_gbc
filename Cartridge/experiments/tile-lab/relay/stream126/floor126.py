"""Skip the second projection of floor rises that cover the entire open bottom."""

from compile_relay import PAGE
from rgb102 import assemble


def apply(data):
    code, labels = assemble(__file__)
    base = 114 * PAGE
    for name in ("Skip", "Drop", "Rise", "Guard", "Bucket"):
        a, b = labels[name], labels[name + "End"]
        data[base + a : base + b] = code[a:b]
    bank = memoryview(data)[base : base + 0x8000]

    def row(height, z):
        return bank[0x6A00 + 256 * (height // 2) + z * 2 + height % 2]

    # Bank 115 has 85 sectors. Its three dry face tables distinguish
    # rises of 1..2, 3..6 and 7+ units. Mark the latter two in bit 6.
    materials = set()
    for page in (0x5700, 0x5800, 0x5900):
        tall = page != 0x5700
        for sector in range(85):
            i = page + sector
            assert 1 < bank[i] < 62
            materials.add((bank[i], tall))
            if tall:
                bank[i] |= 64

    # The far row is exact for heights 12..19. Negative near heights
    # saturate at 0, so check every possible near row including 0.
    # Only mark a crest when the entire range projects below the view.
    for height in range(12, 20):
        for z in range(128):
            i = 0x5A00 + 256 * ((height - 12) // 2) + z * 2 + height % 2
            correction = bank[i] if bank[i] != 255 else -1
            assert -1 <= correction <= 2
            hidden = all(row(h, z) == 28 for h in range(height - 2))
            bank[i] = (correction + 64 * hidden) & 255
            # The original face and its signed correction fit in six
            # bits together. Only two flags can carry into bit 7.
            for material, tall in materials:
                result = (bank[i] + material + 64 * tall) & 255
                assert (result & 63) == material + correction
                assert (result >= 128) == (tall and hidden)


def cases():
    """Exercise each crest entry, including the unmodified final page."""
    for height in range(12, 22):
        for z in range(128):
            # Test both sides of each material boundary and heights that
            # saturate to zero. Vary the far sector for different styles.
            for far, rise in (
                (1, 1),
                (5, 2),
                (24, 3),
                (38, 4),
                (31, 6),
                (12, 7),
                (11, 25),
            ):
                for top in (0, z % 29):
                    yield "crest", 0, far, top, 28, z, height - rise, height, 27, 27
