"""Call bank 250 monster_footing with forced proof-map bytes and live openings."""

from argparse import ArgumentParser
from hashlib import sha256
from io import BytesIO
from pathlib import Path

from pyboy import PyBoy
from columns102 import save
from compile_relay import checksum
from verifyfoot105 import BACK, FRONT, PREV, SP, ZONE, Case, line, prepare


def cases():
    for radius in (16, 19, 20, 25, 30, 31):
        mapped = 20 <= radius <= 30
        for proof in (0, 1, 2):
            for flags in (0, 1, 2, 4):
                ok = (proof == 1) if mapped and proof else not (flags & 3)
                yield Case("proof", ok, (line(flags=flags),)), radius, 7, proof
        for d in range(-2 * radius - 1, 2 * radius + 2):
            # A tangent is outside. An intersecting one-sided line blocks.
            for sign in (1, -1):
                yield (
                    Case(
                        "diagonal",
                        abs(d) >= 2 * radius,
                        (line(diag=(256, sign * 256, d), back=255),),
                    ),
                    radius,
                    7,
                    0,
                )
        for p in (96 - radius, 97 - radius, 95 + radius, 96 + radius):
            for horizontal in (False, True):
                yield (
                    Case(
                        "edge", abs(p - 96) >= radius, (line(p, horizontal, flags=2),)
                    ),
                    radius,
                    7,
                    0,
                )
    for floor in (-128, -124, -8, -1, 0, 32, 119, 120, 127):
        for delta in (-7, 0, 3, 4):
            if not -128 <= floor - delta <= 127:
                continue
            for height in (7, 8, 255):
                for gap in (-1, 0, 6, 7, 8, 255):
                    ceil = floor + gap
                    if not -128 <= ceil <= 127:
                        continue
                    levels = ((PREV, floor - delta, 127), (ZONE, floor, ceil))
                    ok = gap >= height and delta <= 3
                    for proof in (0, 1):
                        # A forced clear skips the line records, never live heights.
                        yield (
                            Case(
                                "clear" if proof else "fallback",
                                ok,
                                (line(flags=1),) if proof else (),
                                levels,
                            ),
                            20,
                            height,
                            proof,
                        )
                    if height == 255:
                        continue
                    for drop in (3, 4):
                        if floor - drop < -128:
                            continue
                        limits = levels + (
                            (FRONT, floor - drop, 127),
                            (BACK, floor, ceil),
                        )
                        yield (
                            Case(
                                "drop",
                                ok and drop <= 3,
                                (line(), line(front=BACK, back=FRONT)),
                                limits,
                            ),
                            30,
                            height,
                            0,
                        )
    for x, y in ((0, 0), (127, 128), (32768, 32768), (65535, 65535)):
        yield Case("coordinates", True, x=x, y=y), 19, 7, 0


def run(rom, queries):
    data = bytearray(rom)
    data[0x100:0x103] = bytes.fromhex("c3 50 01")
    code = bytes.fromhex(
        "f3 af ea ff ff ea 00 30 3e 0a ea 00 00 3e fa ea 00 20 e0 90 3e 04 e0 70 31 00 cf"
    )
    start = 0x150 + len(code)
    # monster_footing pops the four argument bytes.
    code += bytes.fromhex("00 cd c2 42 00 e8 fc 18 f7")
    data[0x150 : 0x150 + len(code)] = code
    gb = PyBoy(BytesIO(checksum(data)), window="null", sound_emulated=False)
    gb.set_emulation_speed(0)
    m, r = gb.memory, gb.register_file
    result = []
    errors = []
    t0 = None

    def stamp(enter):
        nonlocal t0
        if errors or len(result) == len(queries):
            return
        try:
            q, radius, height, proof = queries[len(result)]
            assert (
                r.SP == SP + (0 if enter else 4)
                and m[0xFF90] == 0xFA
                and m[0xFF70] & 7 == 4
            )
            if enter:
                prepare(m, q)
                m[0x4000] = 3
                # Only stub the WRAM7 directory read. All 4 packed
                # entries give the same answer via native combat_lookup.
                m[7, 0xD9A0:0xD9A3] = bytes([0x1E, 0x55 * proof, 0xC9])
                m[SP : SP + 4] = bytes([radius, height, ZONE, PREV])
                r.D, r.E = divmod(q.x, 256)
                r.B, r.C = divmod(q.y, 256)
                t0 = gb._cycles()
            else:
                assert m[0xA000] == 3 and r.A == q.expected, (
                    len(result),
                    r.A,
                    queries[len(result)],
                )
                result.append((r.A, gb._cycles() - t0 - 28))
        except Exception as e:
            errors.append(e)

    try:
        gb.hook_register(0, start, stamp, True)
        gb.hook_register(0, start + 4, stamp, False)
        for _ in range(100):
            gb.tick(25, False)
            if errors:
                raise errors[0]
            if len(result) == len(queries):
                break
        assert len(result) == len(queries), (len(result), hex(r.PC))
    finally:
        gb.stop(save=False)
    return result


def main():
    ap = ArgumentParser()
    for name in ("before", "after", "output"):
        ap.add_argument(name, type=Path)
    args = ap.parse_args()
    old, new = args.before.read_bytes(), args.after.read_bytes()
    queries = list(cases())
    a, b = run(old, queries), run(new, queries)
    rows = []
    hashes = dict(
        before_sha256=sha256(old).hexdigest(), after_sha256=sha256(new).hexdigest()
    )
    for kind in sorted({q.kind for q, *_ in queries}):
        ix = [i for i, (q, *_) in enumerate(queries) if q.kind == kind]
        assert all(a[i][0] == b[i][0] for i in ix)
        rows.append(
            dict(
                kind=kind,
                matched=len(ix),
                blocked=sum(not a[i][0] for i in ix),
                before_cycles=sum(a[i][1] for i in ix),
                after_cycles=sum(b[i][1] for i in ix),
                **hashes,
            )
        )
    save(args.output, rows)
    print(len(queries), "actor matches", sum(r["blocked"] for r in rows), "blocked")


if __name__ == "__main__":
    main()
