"""Compare original_sector in ROM across all nine BSPs, at FB:4408."""

from argparse import ArgumentParser
from hashlib import sha256
from io import BytesIO
from pathlib import Path
from random import Random
from struct import pack, unpack_from

from pyboy import PyBoy

from columns102 import save
from compile_relay import PAGE, checksum

SP = 0xCF00
TABLE = 250 * PAGE + 0x40AB


def cases(rom):
    rng = Random(105)
    for mission in range(9):
        bank, ptr, root = unpack_from("<BHH", rom, TABLE + 5 * mission)
        addr = (bank + 256 * (ptr >> 15)) * PAGE + (ptr & 0x3FFF)
        partitions = [
            unpack_from("<hhhh", rom, addr + i) for i in range(0, root + 1, 12)
        ]
        # Exercise ties and the two sides of each kind of actual partition.
        groups = {
            "vertical": [(x, y) for x, y, dx, dy in partitions if not dx],
            "horizontal": [(x, y) for x, y, dx, dy in partitions if not dy],
            "diagonal": [(x, y) for x, y, dx, dy in partitions if dx and dy],
            "interior": [
                (
                    rng.randrange(1, 1 + max(p[0] for p in partitions)),
                    rng.randrange(1, 1 + max(p[1] for p in partitions)),
                )
                for _ in range(12)
            ],
        }
        for kind, points in groups.items():
            for x, y in rng.sample(points, 12):
                left, top = x & ~127, y & ~127
                # Cold lookup, same-cell corners and edges, both axes about
                # the pivot, then return from the neighboring cell.
                probes = [
                    (x, y),
                    (left, top),
                    (left + 127, top),
                    (left + 127, top + 127),
                    (left, top + 127),
                    (left + 64, top),
                    (left, top + 64),
                    (x - 1, y),
                    (x + 1, y),
                    (x, y - 1),
                    (x, y + 1),
                    (left + 128, top + 128),
                    (x, y),
                ]
                for i, (a, b) in enumerate(probes):
                    yield mission, kind, a, b, i == 0


def run(rom, queries):
    # Only replace startup. Preserve the native CALL, RET, ROM copy,
    # MBC5 bank register and hCurrentBank conventions of the shipped ROM.
    data = bytearray(rom)
    data[0x100:0x103] = bytes.fromhex("c3 50 01")
    code = bytes.fromhex(
        "f3 af ea ff ff ea 00 30 3e fb ea 00 20 e0 90 3e 04 e0 70 31 00 cf"
    )
    start = 0x150 + len(code)
    code += bytes.fromhex("00 cd 08 44 00 18 f9")
    data[0x150 : 0x150 + len(code)] = code
    gb = PyBoy(BytesIO(checksum(data)), window="null", sound_emulated=False)
    gb.set_emulation_speed(0)
    m = gb.memory
    result = []
    errors = []
    t0 = None

    def stamp(enter):
        nonlocal t0
        if errors or len(result) == len(queries):
            return
        try:
            mission, kind, x, y, cold = queries[len(result)]
            assert (
                gb.register_file.SP == SP and m[0xFF90] == 0xFB and m[0xFF70] & 7 == 4
            )
            if enter:
                if cold:
                    m[0xCDF2:0xCDF8] = bytes([255]) * 6
                m[0xC196] = mission
                m[SP + 4 : SP + 8] = pack("<HH", x, y)  # CALL pushes PC, so x at SP+6.
                t0 = gb._cycles()
            else:
                cached = bytes(m[0xCDF2:0xCDF8])
                assert cached[:4] == pack("<HH", x & ~127, y & ~127), (
                    queries[len(result)],
                    cached.hex(),
                )
                # Remove setup NOP and CALL. Count through RET.
                result.append((gb.register_file.A, cached, gb._cycles() - t0 - 28))
        except Exception as e:
            errors.append(e)

    try:
        gb.hook_register(0, start, stamp, True)
        gb.hook_register(0, start + 4, stamp, False)
        for _ in range(400):
            gb.tick(25, False)
            if errors:
                raise errors[0]
            if len(result) == len(queries):
                break
        assert len(result) == len(queries), (len(result), hex(gb.register_file.PC))
    finally:
        gb.stop(save=False)
    return result


def main():
    ap = ArgumentParser()
    for arg in ("before", "after", "output"):
        ap.add_argument(arg, type=Path)
    args = ap.parse_args()
    old = args.before.read_bytes()
    new = args.after.read_bytes()
    queries = list(cases(old))
    a = run(old, queries)
    b = run(new, queries)
    for i, (query, before, after) in enumerate(zip(queries, a, b, strict=True)):
        assert before[:2] == after[:2], (i, query, before, after)
    rows = []
    hashes = dict(
        before_sha256=sha256(old).hexdigest(), after_sha256=sha256(new).hexdigest()
    )
    for mission in range(9):
        indices = [i for i, q in enumerate(queries) if q[0] == mission]
        sectors = len({a[i][0] for i in indices})
        assert sectors > 5
        rows.append(
            dict(
                mission=mission,
                matched=len(indices),
                distinct_sectors=sectors,
                leaf_cache=sum(bool(a[i][1][5] & 128) for i in indices),
                before_cycles=sum(a[i][2] for i in indices),
                after_cycles=sum(b[i][2] for i in indices),
                **hashes,
            )
        )
    save(args.output, rows)
    print(
        len(queries),
        "sector and cache matches",
        sum(r["before_cycles"] for r in rows),
        sum(r["after_cycles"] for r in rows),
    )


if __name__ == "__main__":
    main()
