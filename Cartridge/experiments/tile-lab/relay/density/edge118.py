"""Use material-aware corners at intersections of horizontal and vertical edges."""

import numpy as np
from compile_relay import PAGE
from finish116 import BASE
from mix117 import RAMPS, library

# Each class describes the top and bottom four pixels of a half tile.
# The shore and deck painters retain ownership of other special tags.
SHAPES = (
    [(p, i, i) for p in RAMPS[:5] for i in range(4)]
    + [(p, a, b) for p in (0, 1, 2, 5) for a, b in [(0, 1), (1, 0)]]
    + [(1, a, b) for a, b in [(0, 2), (2, 0), (1, 2), (2, 1)]]
)
KEEP = len(SHAPES)
# Private riser labels in the merge scratch buffer are above the highest
# normal material label (207). The KEEP row always preserves the right tile.
FIRST = 208
SLOTS = (240, 241, 242, 246)
# Representative palette and tone for each of the eight wall strip families.
WALL_INKS = ((5, 1), (2, 2), (0, 1), (3, 0), (5, 1), (2, 1), (1, 1), (5, 1))


def tables(rom, threshold=2, quality=7):
    ink, bank, tile, flip, rgb = library(rom)
    rgb = rgb[:, :, :3]
    index = {
        (int(t), int(b | f << 5)): k
        for k, (t, b, f) in enumerate(zip(tile, bank, flip))
    }

    def code(t, a):
        p = a & 7
        if p == 6:
            return KEEP
        mask = ink[index[t, a & 0x68]]
        top, bottom = np.rint(mask.reshape(2, 32).mean(1)).astype(int)
        if (p, top, bottom) in SHAPES:
            return SHAPES.index((p, top, bottom))
        return 4 * RAMPS.index(p) + round(float(mask.mean()))

    r = rom[BASE : BASE + 0x8000]
    tags = np.full(256, KEEP, "u1")
    for k in range(66):
        tags[k] = code(*r[0x4C00 + 2 * k : 0x4C02 + 2 * k])
    # The flat at $4c00 and a projected wall can have unrelated colors at
    # the same tag index. Recover wall family membership from the packer.
    # If families share a tag the later family supplies the representative.
    for family, (palette, tone) in enumerate(WALL_INKS):
        material = SHAPES.index((palette, tone, tone))
        start = 115 * PAGE + 0x5400 + 256 * family
        for k in rom[start : start + 256]:
            if 66 <= k < 121:
                tags[k] = material
    assert not np.any(tags[66:121] == KEEP)
    for k in (148, 156):
        tags[k] = code(*r[0x5000 + 2 * (k - 128) : 0x5002 + 2 * (k - 128)])
    tags[FIRST : FIRST + KEEP] = np.arange(KEEP)
    rises = bytes(FIRST + code(r[0x4600 + i], r[0x4700 + i]) for i in range(134))

    # Precompute the squared error of both half-tiles in each possible
    # palette by summing the RGB values in each of the four quadrants.
    targets = np.array([rgb[p, [a, b]] for p, a, b in SHAPES])
    fits = {}
    for p in RAMPS[:5]:
        color = rgb[p, ink].reshape(len(ink), 2, 4, 2, 4, 3)
        total = color.sum((2, 4))
        energy = (color * color).sum((1, 2, 4, 5))
        cost = (
            energy[None, :, :]
            + 16 * (targets * targets).sum((1, 2))[:, None, None]
            - 2 * np.einsum("ijk,nilk->jnl", targets.transpose(1, 0, 2), total)
        )
        if p == 3:
            cost[:, ink.max((1, 2)) == 3] = 1 << 28
        fits[p] = cost
    pairs = np.zeros((KEEP + 1, KEEP + 1), "u1")
    slots = []
    for i, (x, _, _) in enumerate(SHAPES):
        for j, (y, _, _) in enumerate(SHAPES):
            delta = targets[i] - targets[j]
            if abs(delta).max() < threshold:
                continue
            # A copy of the right half would miss 16 pixels per left
            # quadrant. Require a fit costing less than 7/16 as much.
            best = quality * int((delta * delta).sum())
            winner = None
            for p in dict.fromkeys((y, x)):
                e = fits[p][i, :, 0] + fits[p][j, :, 1]
                k = int(e.argmin())
                if e[k] < best:
                    best = int(e[k])
                    winner = (int(tile[k]), int(bank[k] | p | flip[k] << 5))
            if winner is not None:
                if winner not in slots:
                    slots.append(winner)
                assert len(slots) <= 122
                pairs[i, j] = 134 + slots.index(winner)
    return {
        (110, 0x5A00): rises,
        (110, 0x5B00): (tags + 0x5C).tobytes(),
        (110, 0x5C00): pairs[:, tags].tobytes(),
        (118, 0x4686): bytes(k[0] for k in slots).ljust(122, b"\xff"),
        (118, 0x4786): bytes(k[1] for k in slots).ljust(122, b"\xff"),
    }


def corners(data):
    """Install four exact 4 × 4 corner shapes in mode 9's wall atlas."""
    from finish116 import load91, pack

    ink, bank, tile, flip, _ = library(data)
    counts = [0] * len(SLOTS)
    # Only replace sparse extension patterns used by wall strips. Flat
    # surfaces and height transitions must never point into those slots.
    for i in range(134):
        if data[BASE + 0x4700 + i] & 8:
            assert data[BASE + 0x4600 + i] not in SLOTS
    for addr in range(BASE + 0x4C00, BASE + 0x5400, 2):
        if data[addr + 1] & 8:
            assert data[addr] not in SLOTS
    for addr in range(BASE + 0x6400, BASE + 0x8000, 512):
        for i in range(addr, addr + 251):
            t, a = data[i], data[i + 256]
            if not a & 8 or t not in SLOTS:
                continue
            counts[SLOTS.index(t)] += 1
            target = ink[240 + t - 227]
            cost = ((ink - target) ** 2).sum((1, 2))
            cost[bank == 8] = 1 << 28
            if a & 7 == 3:
                cost[ink.max((1, 2)) == 3] = 1 << 28
            k = int(cost.argmin())
            data[i] = int(tile[k])
            data[i + 256] = int((a ^ flip[k] << 5) & ~8)
    assert counts == [2, 3, 3, 3]
    for slot, (main, corner) in zip(
        SLOTS, [(0, 1), (1, 0), (0, 2), (2, 0)], strict=True
    ):
        mask = np.full((8, 8), main, "u1")
        mask[:4, :4] = corner
        addr = load91.OFFSET + 16 * (slot - 227)
        data[addr : addr + 16] = pack(mask)


def apply(data, **kw):
    corners(data)
    for (b, pc), block in tables(data, **kw).items():
        offset = (b - 1) * PAGE + pc
        data[offset : offset + len(block)] = block


def verify(rom):
    """Check the installed edge patterns against all classes using direct RGB error."""
    from precompute import OUT as WIDE

    primary = np.load(WIDE / "full/maps160.npy")
    assert primary.shape == (1336, 2, 14, 20)
    ids, attrs = primary.transpose(1, 0, 2, 3)
    assert not np.any(((attrs & 8) != 0) & (ids >= 227))
    ink, bank, tile, flip, rgb = library(rom)
    idx = {
        (int(t), int(b | f << 5)): k
        for k, (t, b, f) in enumerate(zip(tile, bank, flip))
    }
    base = 109 * PAGE
    tags = np.frombuffer(rom, "u1", 256, base + 0x5B00) - 0x5C
    edges = np.frombuffer(rom, "u1", (KEEP + 1) * 256, base + 0x5C00).reshape(
        KEEP + 1, 256
    )
    lookup = edges[:, FIRST : FIRST + KEEP + 1]
    assert np.array_equal(edges, lookup[:, tags])
    assert not np.any(lookup[KEEP, :]) and not np.any(lookup[:, KEEP])
    count = corners = 0
    for i, j in zip(*np.nonzero(lookup)):
        k = int(lookup[i, j])
        assert k >= 134 and i != j
        t = rom[BASE + 0x4600 + k]
        a = rom[BASE + 0x4700 + k]
        p = a & 7
        assert not a & 0x90 and p in (SHAPES[i][0], SHAPES[j][0])
        shape = ink[idx[t, a & 0x68]]
        assert p != 3 or shape.max() < 3
        samples = []
        for h in (i, j):
            pal, upper, lower = SHAPES[h]
            samples.append(rgb[pal, [upper, lower], :3])
        target = np.repeat(np.repeat(np.stack(samples, 1), 4, 0), 4, 1)
        full_error = int(((rgb[p, shape, :3] - target) ** 2).sum())
        right_error = int(((target[:, :4] - target[:, 4:]) ** 2).sum())
        assert 2 * full_error < right_error
        count += 1
        corners += int(bool(a & 8) and t in SLOTS)
    assert corners > 0
    return dict(
        primary_views=len(primary),
        primary_cells=ids.size,
        classes=KEEP,
        pairs=count,
        corners=corners,
        used_slots=len(set(lookup.ravel())) - 1,
    )
