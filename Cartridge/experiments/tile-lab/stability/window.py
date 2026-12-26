"""Guard the v90 paired cache against a different resident ray grid."""

import re
import struct
import subprocess
from functools import cache
from pathlib import Path
from tempfile import TemporaryDirectory

import depth
import expand

BASE = (expand.BANK - 1) * expand.PAGE


@cache
def _shifts():
    # Mirror ledge_window for mission 1 only. A fresh camera calls fill_cache
    # at the requested point. A walking camera may still use the prior grid.
    text = Path("plugins/phobos/engine/include/ledge_windows.inc").read_text()
    start, end = map(int, text.split("[]={", 1)[1].split(",")[:2])
    shifts = re.findall(r"{(\d+),(-?\d+),(-?\d+)}", text)
    return {int(k): (int(dx), int(dy)) for k, dx, dy in shifts[start:end]}


def origin(x, y):
    """Return the signed fine-cell origin at a fresh E1M1 camera."""
    ax, ay = x >> 7, y >> 7
    dx, dy = _shifts().get((ay << 8) | ax, (0, 0))
    return (ax + dx - 4) * 8, (ay + dy - 4) * 8


def read_origin(gb):
    """Read G.cx and G.cy from the running v90 renderer."""
    return struct.unpack("<hh", bytes(gb.memory[0xC186:0xC18A]))


def guard(cx, cy):
    # Origins are multiples of eight. Given the same exact XY, the travel
    # anchor can differ by at most two blocks per axis. The E1M1 window
    # bias changes this by at most two more. The low four bits distinguish
    # every possible X block. Once X agrees, the high four distinguish Y.
    assert not (cx & 7 or cy & 7)
    return ((cx & 255) >> 3) ^ ((cy << 1) & 255)


@cache
def _checked_guard(x, y, grid=None):
    # fill_cache runs when the player leaves [-12, 11] fine cells from
    # the travel anchor. Include all anchors up to two full blocks away.
    grids = {
        origin(x + dx, y + dy)
        for dx in range(-256, 257, 128)
        for dy in range(-256, 257, 128)
        if x + dx >= 0 and y + dy >= 0
    }
    assert len(grids) == len({guard(*grid) for grid in grids})
    if grid is None:
        grid = origin(x, y)
    assert grid in grids
    return guard(*grid)


# The bucket hash includes sector 4's ceiling. The subsequent 85-sector
# comparison also checks it. Reuse its redundant key byte for the grid.
_COMPARE = """
            ld a,[$c188]
            add a
            ld d,a
            ld a,[$c186]
            rrca
            rrca
            rrca
            xor d
"""


@cache
def _search():
    # Reassemble both versions to let RGBDS recalculate branch offsets and
    # check the pinned reader before changing any bytes in the input ROM.
    text = Path(depth.__file__).with_suffix(".asm").read_text()
    body = text[text.index("Search:") : text.index("SearchEnd:")]
    old = "            ld a,[$c521]"
    assert body.count(old) == 1
    prefix = f"""
DEF DIRECTORY EQU ${expand.DIRECTORY:x}
DEF FIELDS EQU 6
SECTION "Window test", ROMX[${expand.SEARCH:x}], BANK[1]
"""
    with TemporaryDirectory() as tmp:
        obj, binary = Path(tmp) / "reader.o", Path(tmp) / "reader.bin"

        def assemble(source):
            subprocess.run(
                ["rgbasm", "-Werror", "-o", obj, "-"],
                input=(prefix + source).encode(),
                check=True,
            )
            subprocess.run(["rgblink", "-p", "255", "-o", binary, obj], check=True)
            return binary.read_bytes()[expand.SEARCH : 0x8000]

        return assemble(body), assemble(body.replace(old, _COMPARE))


def patch(buf):
    """Update only Search and the per-pose guard in an expanded ROM bytearray.

    The caller updates the global checksum after all other patches.
    """
    before, after = _search()
    start = BASE + expand.SEARCH
    assert buf[start : start + len(before)] == before
    changes = {}
    for slot in range(256):
        ptr = struct.unpack_from("<H", buf, BASE + expand.DIRECTORY + 2 * slot)[0]
        if not ptr:
            continue
        assert expand.DIRECTORY + 512 <= ptr < expand.GUARDS
        count = buf[BASE + ptr]
        assert count and ptr + 1 + count * 16 <= expand.GUARDS
        for i in range(count):
            pos = BASE + ptr + 1 + 16 * i
            x, y, yaw = struct.unpack_from("<HHB", buf, pos)
            assert ((x ^ y ^ yaw ^ buf[pos + 7]) & 255) == slot
            assert pos not in changes
            changes[pos] = _checked_guard(x, y)
    assert changes
    for pos, value in changes.items():
        buf[pos + 7] = value
    buf[start : start + len(after)] = after


def verify_motion(data, rows, extras=None):
    """Check the running reader against full origin coordinates on two walks."""
    import delta
    from measure90 import VIEW_SHARED, camera
    from samples import key_for

    counts = {"hits": 0, "misses": 0, "rejected": 0}
    for start in [(1856, 1616, 192), (1205, 1232, 128)]:
        c = camera(data)
        try:
            gb = c.view(*start, VIEW_SHARED)
            expected = []
            actual = []

            def begin(_, gb=gb, expected=expected):
                pose, state = delta.snapshot(gb)
                key = key_for(pose, state)
                tag = (key, read_origin(gb))
                if extras is not None and tag in extras and extras[tag][0] == state:
                    expected.append("hits")
                elif key not in rows or rows[key][0] != state:
                    expected.append("misses")
                elif tag[1] != origin(*pose[:2]):
                    expected.append("rejected")
                else:
                    expected.append("hits")

            gb.hook_register(*depth.ENTRY, begin, None)
            gb.hook_register(*depth.BSP, actual.append, False)
            gb.hook_register(*depth.HIT, actual.append, True)
            gb.button_press("up")
            gb.tick(300, True)
            # A search in progress at the last VBlank has no outcome yet.
            assert 0 <= len(expected) - len(actual) <= 1
            for i, hit in enumerate(actual):
                assert hit == (expected[i] == "hits"), (start, i, hit, expected[i])
                counts[expected[i]] += 1
        finally:
            c.gb.stop(save=False)
    assert all(counts.values()), counts
    return counts
