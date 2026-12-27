"""Run the native 64x64 collision refill with guarded, synthetic map data."""

from collections import defaultdict
from hashlib import sha256
from io import BytesIO
from struct import pack

from pyboy import PyBoy

from build115 import BEFORE, OUT, PIN
from compile_relay import checksum, PAGE
from columns102 import save

SP = 0xCF00


def cases():
    for width in (1, 5, 39, 72):
        for i, x in enumerate(
            (
                -9,
                -8,
                -7,
                -3,
                -1,
                0,
                1,
                width - 8,
                width - 3,
                width - 1,
                width,
                width + 1,
            )
        ):
            for y in (-7, 0, 4, 10, 13):
                yield width, x, y, (0, 1, 7, 8, 0)[(y + i) % 5], i % 2


def sample(width, x, y, prefix, reverse):
    # Alternating 8 KiB descriptors in low and high ROM, plus empty slots.
    def key(x, y):
        if 0 <= x < width and 0 <= y < 13:
            return (x * 17 + y * 53) % 256
        return 65535

    index = b"".join(pack("<H", key(i, j)) for j in range(13) for i in range(width))

    def select(i, j):
        if j < prefix:
            return (37 + i * 9 + j * 41) % 256
        return key(x + i, y + j)

    ids = [select(i, j) for j in range(8) for i in range(8)]
    table = pack("<64H", *ids)
    cells = bytes(
        255
        if ids[(j // 8) * 8 + i // 8] == 65535
        else value(ids[(j // 8) * 8 + i // 8], j % 8 * 8 + i % 8)
        for j in range(64)
        for i in range(64)
    )
    return index, table, cells


def value(block, i):
    return (block + i * 7) & 255


def run(rom, queries):
    data = bytearray(rom)
    # Reset with IRQ sources disabled and no queued screen. Only the test
    # harness bypasses the poll. The original loop and scatter both execute.
    data[0x100:0x103] = bytes.fromhex("c3 50 01")
    init = bytes.fromhex(
        "f3 af ea ff ff ea 00 30 ea 00 40 3e 0a ea 00 00 3e 01 ea 00 20 e0 90 3e 07 e0 70 31 00 cf"
    )
    data[0x150 : 0x150 + len(init)] = init
    enter = 0x150 + len(init)
    data[enter : enter + 4] = bytes.fromhex("00 c3 e9 72")
    data[0x730F:0x7312] = bytes.fromhex("c3 d8 73")
    data[0x758F:0x7592] = bytes([195, enter & 255, enter >> 8])
    data[0x15F6] = 201
    for bank, first in ((32, 0), (288, 128)):
        data[bank * PAGE : bank * PAGE + 8192] = bytes(
            value(k, i) for k in range(first, first + 128) for i in range(64)
        )
    # One synthetic directory per width. Half reside above the 4 MiB mark.
    inputs = [sample(*q) for q in queries]
    banks = {1: 33, 5: 289, 39: 34, 72: 290}
    for (w, *_), (index, _, _) in zip(queries, inputs):
        at = banks[w] * PAGE
        data[at : at + len(index)] = index
    gb = PyBoy(BytesIO(checksum(data)), window="null", sound_emulated=False)
    m = gb.memory
    results = []
    errors = []
    start = 0

    def hook(begin):
        nonlocal start
        if errors or len(results) == len(inputs):
            return
        try:
            k = len(results)
            w, x, y, prefix, reverse = queries[k]
            _, table, cells = inputs[k]
            assert gb.register_file.SP == SP and m[0xFF90] == 1 and m[0xFF70] & 7 == 7
            if begin:
                m[0xC100:0xC102] = bytes([w, 13])
                bank = banks[w]
                m[0xC110:0xC113] = pack(
                    "<BH", bank % 256, 0xC000 if bank >= 256 else 0x4000
                )
                m[0xC122:0xC128] = pack("<BHBH", 32, 0x4000, 32, 0xC000)
                m[SP : SP + 25] = (
                    pack("<hhBhB", x, -1 if reverse else 1, 1, y, prefix)
                    + pack("<Bh", x < 0, -x)
                    + bytes(14)
                )
                m[0xD780:0xD800] = table[: prefix * 16] + bytes([99]) * (
                    128 - prefix * 16
                )
                m[0xD8E0:0xD8E3] = bytes([0, 32, (k // 5) & 1])
                m[0xD900:0xD980] = bytes([254]) * 128
                m[0xD980] = 0x67
                m[0xA000:0xB000] = bytes([205]) * 4096
                m[0xB000] = 0x76
                start = gb._cycles()
            else:
                assert m[0xD980] == 0x67 and m[0xB000] == 0x76
                assert bytes(m[0xD900:0xD980]) == table, (
                    "IDs",
                    queries[k],
                    bytes(m[0xD900:0xD980]).hex(),
                    table.hex(),
                )
                assert bytes(m[0xA000:0xB000]) == cells, ("cells", queries[k])
                results.append(gb._cycles() - start)
        except Exception as exc:
            errors.append(exc)

    try:
        gb.set_emulation_speed(0)
        gb.hook_register(0, enter, hook, True)
        gb.hook_register(1, 0x758F, hook, False)
        for _ in range(140):
            gb.tick(20, False)
            if errors:
                raise errors[0]
            if len(results) == len(inputs):
                break
        assert len(results) == len(inputs), (len(results), hex(gb.register_file.PC))
    finally:
        gb.stop(save=False)
    return results


def main():
    a = BEFORE.read_bytes()
    b = (OUT / "both.gbc").read_bytes()
    assert __debug__ and sha256(a).hexdigest() == PIN
    queries = list(cases())
    times = defaultdict(list)
    for (width, _, _, forecast, reverse), t, u in zip(
        queries, run(a, queries), run(b, queries), strict=True
    ):
        times[width, forecast, reverse].append((t, u))
    rows = [
        dict(
            width=w,
            forecast=f,
            reverse=r,
            matched=len(ts),
            before_cycles=sum(t for t, u in ts),
            after_cycles=sum(u for t, u in ts),
            sha256=sha256(b).hexdigest(),
        )
        for (w, f, r), ts in sorted(times.items())
    ]
    save(OUT / "row-guards.csv", rows)
    print(len(queries), "refills matched the independent model")


if __name__ == "__main__":
    main()
