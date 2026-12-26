"""Bake final CGB tile/attribute pairs for the reachable projected materials."""

import numpy as np


def pack(table, fast, edges, angles, floor, materials):
    # Each half page is indexed by shape * 2. The carry subtracts one
    # from the palette page, folding bank-zero 128..255 into free slots.
    pairs = np.zeros((17, 128, 2), "u1")
    assigned = {}

    def put(page, slot, palette, tile, flips=0):
        key = (page, slot)
        src = (palette, tile, flips)
        if assigned.setdefault(key, src) != src:
            raise ValueError(f"shared slot {key} aliases {assigned[key]} and {src}")
        pairs[key] = table[:, palette - (2 if palette >= 8 else 0), tile]
        pairs[page, slot, 1] ^= flips

    def raw(palette, tile):
        put(palette + 1 - (tile >> 7), tile & 127, palette, tile)

    # Four tile/attribute combinations in the seven two-row pack steps.
    # Use the runtime strip assignments. The final two padding bytes
    # of the last material are omitted from the cartridge.
    assert len(materials) == 5 * len(fast) - 2
    material_bases = [
        materials[i : i + 3].tolist() for i in range(0, len(materials), 5)
    ]
    assert set(angles.tolist()) == {0, 4, 8, 12}
    for mat, layer in enumerate(fast):
        for t, p in ((0, 1), (2, 1), (2, 3), (4, 3)):
            for code in range(256):
                shape, attr = int(layer[t, code]), int(layer[p, code])
                raw(attr, shape)
                if shape == 148:
                    assert attr == 5
                if shape == 144:
                    assert attr == 1
                if (code >> 4) in (1, 3, 4, 5) and (code & 15) in (4, 5):
                    for base in material_bases[mat]:
                        if base:
                            for wall in range(base, base + 16):
                                raw(attr & 7, wall)
    # Water transitions replace only the pattern for the two dry caps
    # and solid liquid. All other edge shapes use palette zero.
    for code, tile in enumerate(edges.tolist()):
        if tile == 144:
            assert code & 3 == 0
            continue
        raw(1 if tile in (151, 152) else 0, tile)
    for palette in (1, 5):
        # The dry bank can receive the same plain slab (148) as the
        # neutral deck. Include all six rows of each travel phase.
        for tile in set(floor.reshape(4, 6, 32)[:, :, :20].ravel().tolist()):
            raw(palette, tile)
        # The outer four rows use the live deck code including both
        # reflections. No intermediate deck tile ever goes to WRAM.
        for code in range(128):
            if code & 31 < 29:
                put(
                    15 + (palette >> 2), code, palette + 8, 227 + (code & 31), code & 96
                )
    return pairs
