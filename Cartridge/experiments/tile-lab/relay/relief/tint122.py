"""Resident material colors for both paths. These RGB555 values cost no draw time."""

import finish116 as old

# Same bank order as the atlas loader. Keep the steel status frame, door
# stripe, switch, lava, shared digit and top of the bronze ramp untouched.
RAMP = [
    [(2, 2, 2), (4, 4, 4), (6, 6, 6), (10, 10, 10)],
    old.RAMP[1],
    [(3, 3, 2), (6, 5, 3), (10, 8, 5), (13, 11, 10)],
    [(2, 2, 2), (3, 4, 3), (5, 6, 4), (9, 11, 5)],
    [(2, 2, 8), (0, 0, 9), (4, 4, 4), old.RAMP[4][3]],
]
LIGHTS = [
    RAMP[0],
    [(4, 4, 4), (9, 9, 9), (11, 11, 11), (14, 12, 10)],
    [(4, 4, 4), (5, 5, 5), (11, 11, 11), (15, 15, 15)],
]


def apply(data):
    """Change the boot and sector copies together, before the final checksum."""
    start = old.ATLAS + 240 * 16
    for offset, before, after in (
        (start, old.RAMP, RAMP),
        (old.LIGHT, old.LIGHTS, LIGHTS),
    ):
        end = offset + len(before) * 8
        assert data[offset:end] == old.colors(before)
        data[offset:end] = old.colors(after)
    assert data[start : start + 8] == data[old.LIGHT : old.LIGHT + 8]
