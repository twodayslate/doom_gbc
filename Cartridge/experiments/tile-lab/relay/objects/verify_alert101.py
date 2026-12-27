"""Exercise the banked monster hearing flood against v100 and a graph oracle.

Real adjacency lists from all nine cartridge maps, synthetic sector heights.
Include the active queue, distance scratch, persistent hearing bits, cache
invalidation and restored mapper state in the comparison.
"""

import argparse
import csv
from hashlib import sha256
from io import BytesIO
from pathlib import Path
from struct import pack, unpack_from

from pyboy import PyBoy

from bench101 import BEFORE, OUT, PIN
from compile_relay import PAGE, checksum


def graph(rom, mission):
    t = (440 + mission) * PAGE
    count = rom[0x5A3D + mission * 130 + 6]
    offsets = unpack_from(f"<{count}H", rom, t + 128)
    assert offsets[0] == 128 + 2 * count
    neighbors = []
    for offset in offsets:
        p = t + offset
        assert p + 1 + 2 * rom[p] <= t + PAGE
        edges = tuple(unpack_from("<BB", rom, p + 1 + 2 * j) for j in range(rom[p]))
        assert all(to < count and barrier < 2 for to, barrier in edges)
        neighbors.append(edges)
    return neighbors


def flood(edges, heights, source, heard):
    queue = [source]
    dist = bytearray([255] * len(edges))
    dist[source] = 0
    areas = bytearray(32)
    for phase in (0, 1):
        boundary = len(queue) if phase else 0
        # Enumerating the growing queue also visits new ordinary neighbors.
        for j, sec in enumerate(queue):
            for to, barrier in edges[sec]:
                if dist[to] != 255 or barrier != (j < boundary):
                    continue
                lo, hi = heights[sec]
                floor, ceil = heights[to]
                if max(lo, floor) < min(hi, ceil):
                    queue.append(to)
                    dist[to] = phase
    for sec in queue:
        mask = 1 << (sec % 8)
        heard[sec // 8] |= mask
        if dist[sec] == 0:
            areas[sec // 8] |= mask
    return bytes(areas), bytes(queue), bytes(dist)


def cases(rom):
    for mission in range(9):
        edges = graph(rom, mission)
        n = len(edges)
        barrier = next(
            (i for i, row in enumerate(edges) if any(b for _, b in row)), n // 2
        )
        high = max(range(n), key=lambda i: len(edges[i]))
        opened = [(-128, 127)] * n
        mixed = [
            ((-128, -10), (-10, 40), (-44, 16), (0, 0), (0, 127))[i % 5]
            for i in range(n)
        ]
        for name, source, heights, noise, valid, cached in (
            ("open", 0, opened, 255, 0, False),
            ("barrier", barrier, opened, 255, 1, True),
            ("closed", high, [(0, 0)] * n, 255, 0, False),
            ("negative", n - 1, [(-128, -1)] * n, 254, 1, True),
            ("mixed", high, mixed, 0, 1, False),
            ("invalidated", n // 2, mixed, 0, 0, True),
            ("hit", n - 1, opened, 0, 1, True),
            ("none", 255, opened, 3, 1, True),
        ):
            areas = bytearray([0xA5] * 32)
            bit = 1 << (source % 8)
            areas[source // 8] = (areas[source // 8] & ~bit) | (bit if cached else 0)
            heard = bytearray(32) if name == "open" else bytearray(range(32))
            sectors = b"".join(pack("<bb6s", lo, hi, b"sector") for lo, hi in heights)
            initial = (
                noise,
                b"\x34\x12",
                valid,
                bytes(areas),
                bytes(heard),
                bytes([0x5A]) * 256,
                bytes([0xAB]) * 256,
            )
            if name in ("hit", "none"):
                expected = (source if name == "hit" else noise, *initial[1:])
            else:
                opened_bits, queue, dist = flood(edges, heights, source, heard)
                expected = (source, bytes(2), 1, opened_bits, bytes(heard), queue, dist)
            yield (mission, name, source, n), sectors, initial, expected


def controlled(rom, tests):
    data = bytearray(rom)
    data[0x100:0x104] = bytes.fromhex("c3 50 01 00")
    # Disable interrupt sources, enable SRAM bank 0, and mirror bank 247 in FF90.
    code = bytes.fromhex(
        "f3 af ea ff ff ea 00 40 3e 0a ea 00 00 31 00 cf 3e 04 e0 70 3e f7 e0 90 ea 00 20"
    )
    setup = 0x150 + len(code)
    code += bytes.fromhex("00 cd b2 44")
    done = 0x150 + len(code)
    code += bytes([0, 0x18, (setup - done - 3) % 256])
    data[0x150 : 0x150 + len(code)] = code
    gb = PyBoy(BytesIO(checksum(data)), window="null", sound_emulated=False)
    m = gb.memory
    results, errors = [], []
    finished = False
    start = 0

    def stamp(enter):
        nonlocal finished, start
        if finished or errors:
            return
        try:
            assert gb.register_file.SP == 0xCF00
            assert m[0xFF70] & 7 == 4 and m[0xFF90] == 247
            if len(results) == len(tests):
                finished = True
                return
            (mission, name, source, n), sectors, initial, expected = tests[len(results)]
            if enter:
                noise, aim, valid, areas, heard, queue, dist = initial
                m[0xC106], m[0xC196], m[0xCCF8] = n, mission, source
                m[0xC500 : 0xC500 + len(sectors)] = sectors
                m[0xCD39], m[0xCE8E:0xCE90] = noise, aim
                m[5, 0xDDDC:0xDDFC], m[5, 0xDDFC] = areas, valid
                m[0, 0xA000], m[3, 0xA000] = 0x5A, 0xA5
                m[3, 0xBF90:0xBFB0] = heard
                m[3, 0xA400:0xA500], m[3, 0xA500:0xA600] = queue, dist
                start = gb._cycles()
                return
            elapsed = gb._cycles() - start
            assert m[0xA000] == 0x5A and m[3, 0xA000] == 0xA5
            assert (
                m[0xCCF8] == source
                and bytes(m[0xC500 : 0xC500 + len(sectors)]) == sectors
            )
            snap = (
                m[0xCD39],
                bytes(m[0xCE8E:0xCE90]),
                m[5, 0xDDFC],
                bytes(m[5, 0xDDDC:0xDDFC]),
                bytes(m[3, 0xBF90:0xBFB0]),
                bytes(m[3, 0xA400 : 0xA400 + len(expected[5])]),
                bytes(m[3, 0xA500 : 0xA500 + len(expected[6])]),
            )
            for field, actual, target in zip(
                ("noise", "aim", "valid", "open", "heard", "queue", "dist"),
                snap,
                expected,
                strict=True,
            ):
                assert actual == target, (field, actual, target)
            results.append(elapsed)
        except Exception as exc:
            errors.append(exc)

    try:
        gb.set_emulation_speed(0)
        gb.hook_register(0, setup, stamp, True)
        gb.hook_register(0, done, stamp, False)
        for _ in range(1400):
            gb.tick(40, False)
            if errors:
                raise AssertionError(tests[len(results)][0]) from errors[0]
            if finished:
                return results
        raise AssertionError(("alert check timed out", len(results)))
    finally:
        gb.stop(save=False)


def run(path):
    if not __debug__:
        raise RuntimeError("Enable assertions to check alert propagation")
    old, new = BEFORE.read_bytes(), path.read_bytes()
    assert sha256(old).hexdigest() == PIN
    tests = list(cases(old))
    before, after = controlled(old, tests), controlled(new, tests)
    with (path.parent / "alert-checks.csv").open("w", newline="") as out:
        writer = csv.writer(out)
        writer.writerow(
            ("mission", "case", "source", "sectors", "before_ticks", "after_ticks")
        )
        for (key, *_), a, b in zip(tests, before, after, strict=True):
            writer.writerow((*key, a, b))
    print(
        f"{len(tests)} monster alerts matched in 9 missions. Total ticks {sum(before)} -> {sum(after)}"
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("candidate", type=Path, nargs="?", default=OUT / "both.gbc")
    run(parser.parse_args().candidate)
