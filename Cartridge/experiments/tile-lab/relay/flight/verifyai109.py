"""Compare native AI decisions, state transfers and banked call arguments."""

from argparse import ArgumentParser
from hashlib import sha256
from io import BytesIO
from pathlib import Path
from random import Random
from statistics import mean
from struct import pack

from pyboy import PyBoy
from columns102 import save
from compile_relay import PAGE, checksum

SP = 0xCE00
BASE = 246 * PAGE
# Original entry, initial stack offset, continuation PCs.
PROBES = {
    "schedule": (0x58AA, 15, [0x5B99, 0x5A80, 0x528D]),
    "read": (0x528D, 45, [0x530F]),
    "commit": (0x57F0, 0, [0x582A]),
}


def cases(name):
    if name != "schedule":
        for k in range(128):
            yield k, (k * 203) % 384
        return
    rng = Random(109)
    for n in (*range(121), 121, 255):
        delay = n if n < 5 else n + n // 3
        # Crowd gating, delay boundaries, stale indices, allocation and
        # cursor wrap. One actor and stale indices enter the full loop.
        for mode, pending, tick, elapsed, active_delta, offset, kind, alive, fresh in (
            (5, 0, 1, 0, 0, 0, 0, 1, 0),
            (5, 0, 1, 1, 0, -1, 1, 1, 0),
            (5, 0, 1, 1, 0, 0, 2, 1, 0),
            (9, 0, 1, 1, 0, 1, 3, 1, 0),
            (9, 0, 0, 1, 0, -1, 4, 1, 0),
            (9, 0, 1, 1, 0, 0, 6, 1, 0),
            (9, 0, 1, 1, 0, 0, 5, 0, 0),
            (9, 0, 1, 1, 0, 0, 5, 1, 1),
            (9, 0, 1, 1, 0, 0, 5, 1, 2),
            (4, 7, 1, 1, 0, 0, 2, 1, 0),
            (4, 8, 1, 1, 0, 0, 2, 1, 0),
            (4, 8, 0, 1, 0, 1, 2, 1, 0),
            (5, 0, 1, 1, 1, 0, 2, 1, 0),
            (9, 0, 1, 1, 256, 0, 2, 1, 0),
        ):
            for cursor in (max(n - 1, 0), 255):
                yield (
                    n,
                    mode,
                    pending,
                    tick,
                    elapsed,
                    active_delta,
                    (delay + offset) & 255,
                    kind,
                    alive,
                    fresh,
                    cursor,
                    rng.randrange(384),
                    rng.randrange(128),
                )


def addresses(k):
    return tuple(base + 3 * k for base in (0xD680, 0xDA80, 0xDE80))


def prepare(m, r, name, q):
    m[SP : SP + 48] = bytes([0xCC]) * 48
    if name == "schedule":
        (
            n,
            mode,
            pending,
            tick,
            elapsed,
            delta,
            delay,
            kind,
            alive,
            fresh,
            cursor,
            actor,
            k,
        ) = q
        m[0xFF70] = 4
        m[0xC2FF] = mode
        m[0xC18A] = tick
        m[0xC000] = pending
        m[0xC271:0xC273] = pack("<H", 321)
        m[SP + 21] = elapsed
        m[0xCD38] = 128 if fresh == 2 else k
        m[0xD8F8] = n
        m[0xD8FA:0xD8FC] = pack("<H", 321 + delta)
        m[0xD8FE] = cursor
        i = 0xDE10 + 2 * (cursor if cursor < n <= 120 else 0)
        m[i : i + 2] = pack("<H", actor)
        m[0xD004 + 6 * actor] = kind
        m[0xD005 + 6 * actor] = alive
        m[0xFF70] = 1
        m[0xD280 + actor] = 255 if fresh else k
        m[0xDA81 + 3 * k] = delay
        m[0xFF70] = 4
        return
    k, actor = q
    r.A = k
    r.D, r.E = divmod(actor, 256)
    m[0xFF70] = 1
    m[SP : SP + 9] = bytes((5 * k + i) & 255 for i in range(9))
    if name == "commit":
        m[SP + 9 : SP + 15] = pack("<3H", *addresses(k))
    for j, p in enumerate(addresses(k)):
        m[p : p + 3] = bytes((k + i * 29 + j) & 255 for i in range(3))
    m[0xFF70] = 1 if name == "read" else 4


def capture(m, r, name, q, pc):
    page = m[0xFF70] & 7
    m[0xFF70] = 4
    cursor = m[0xD8FE]
    m[0xFF70] = 1
    if name == "schedule":
        actor, k = q[-2:]
        assert r.SP == SP - (4 if pc == 0x528D else 0)
        extra = ()
        if pc == 0x528D:
            extra = (r.A, r.D, r.E, bytes(m[SP - 2 : SP]))
        elif pc == 0x5A80:
            # The full loop has checked its count. Compare pointer,
            # flags, length and the initialized elapsed==1 local.
            extra = (bytes(m[SP : SP + 8]),)
        return (
            pc,
            page,
            cursor,
            m[0xCD38],
            m[0xD280 + actor],
            m[(0xDA40 + k if k < 64 else 0xDE40 + k - 64)],
            *(bytes(m[i : i + 3]) for i in addresses(k)),
            *extra,
        )
    assert r.SP == SP
    k, actor = q
    if name == "read":
        out = bytes(m[SP : SP + 45])
        assert out[:9] == b"".join(bytes(m[p : p + 3]) for p in addresses(k))
        assert out[9:15] == pack("<3H", *addresses(k))
        assert out[40:] == pack("<HBH", 3 * k, k, actor)
    else:
        out = tuple(bytes(m[p : p + 3]) for p in addresses(k))
        assert b"".join(out) == bytes(m[SP : SP + 9])
    return pc, page, out


def run(rom, name, queries):
    entry, offset, ends = PROBES[name]
    data = bytearray(rom)
    data[0x100:0x103] = bytes.fromhex("c3 50 01")
    code = bytes.fromhex("f3 af ea ff ff ea 00 30 3e f7 ea 00 20 e0 90")
    reset = 0x150 + len(code)
    code += b"\x31" + pack("<H", SP + offset)
    start = 0x150 + len(code)
    code += b"\x00\xc3" + pack("<H", entry)
    exits = {}
    for pc in ends:
        stop = 0x150 + len(code)
        exits[stop] = pc
        data[BASE + pc : BASE + pc + 3] = b"\xc3" + pack("<H", stop)
        code += b"\x00\xc3" + pack("<H", reset)
    data[0x150 : 0x150 + len(code)] = code
    # The scheduled branch can read pending_commands. Supply its return
    # value in BC while preserving the actual comparison and call path.
    if name == "schedule":
        data[0x3EA7:0x3EAE] = bytes.fromhex("fa 00 c0 4f 06 00 c9")
    gb = PyBoy(BytesIO(checksum(data)), window="null", sound_emulated=False)
    gb.set_emulation_speed(0)
    m, r = gb.memory, gb.register_file
    results = []
    errors = []
    stamp = 0

    def hook(pc):
        nonlocal stamp
        if errors or len(results) == len(queries):
            return
        try:
            q = queries[len(results)]
            if pc is None:
                prepare(m, r, name, q)
                stamp = gb._cycles()
            else:
                results.append((capture(m, r, name, q, pc), gb._cycles() - stamp - 36))
        except Exception as error:
            errors.append(error)

    try:
        gb.hook_register(0, start, hook, None)
        for addr, pc in exits.items():
            gb.hook_register(0, addr, hook, pc)
        for _ in range(500):
            gb.tick(2, False)
            if errors:
                raise errors[0]
            if len(results) == len(queries):
                break
        assert len(results) == len(queries), (name, len(results), hex(r.PC))
        return results
    finally:
        gb.stop(save=False)


def main():
    if not __debug__:
        raise RuntimeError("Enable assertions")
    ap = ArgumentParser()
    for arg in ("before", "after", "output"):
        ap.add_argument(arg, type=Path)
    args = ap.parse_args()
    images = (args.before.read_bytes(), args.after.read_bytes())
    rows = []
    for name in PROBES:
        queries = list(cases(name))
        ref, trial = (run(rom, name, queries) for rom in images)
        for q, a, b in zip(queries, ref, trial, strict=True):
            assert a[0] == b[0], (name, q, a, b)
        for tag, rom, results in zip(("before", "after"), images, (ref, trial)):
            for pc in PROBES[name][2]:
                cycles = [t for state, t in results if state[0] == pc]
                row = dict(
                    build=tag,
                    group=name,
                    exit_pc=hex(pc),
                    cases=len(cycles),
                    mean_cycles=round(mean(cycles), 1),
                    max_cycles=max(cycles),
                    sha256=sha256(rom).hexdigest(),
                )
                print(row, flush=True)
                rows.append(row)
    save(args.output, rows)


if __name__ == "__main__":
    main()
