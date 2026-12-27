"""Update the decoder in every installed index bank. Retain all stream bytes."""

import build118
from compile_relay import PAGE
from rgb102 import assemble


def spans(rom):
    *_, (start, before), operand = build118.assembly()
    assert start == PAGE and operand == 0x99
    for bank in build118.BANKS:
        addr = bank * PAGE
        if rom[addr : addr + operand] != before[:operand]:
            continue
        assert rom[addr + operand] in build118.BASES
        assert rom[addr + operand + 1 : addr + len(before)] == before[operand + 1 :]
        yield slice(addr, addr + operand)


def apply(data):
    code, labels = assemble(__file__)
    assert labels["DecodeEnd"] == 0x409E
    blocks = list(spans(data))
    assert len(blocks) == 48, len(blocks)
    for block in blocks:
        data[block] = code[0x4000:0x4099]


def _exercise(rom, keys, cached):
    """Run the real decoder twice for every camera, without interrupts.

    This isolated CPU fixture loops back at the dispatch return, ahead of
    projection. Gameplay and real interrupt timing are tested separately.
    """
    import struct
    from compare_grid90 import ROUTES, camera, VIEW_SHARED
    import check118
    from fan123 import BANK, TAG, FAN

    *_, operand = build118.assembly()
    c = camera(rom)
    try:
        gb = c.view(*ROUTES["offset"][0], VIEW_SHARED)
        m, r = gb.memory, gb.register_file
        # Separate the return and entry hooks with a NOP in the fixture.
        # A direct jump between two PyBoy hooks can stall at a frame edge.
        m[BANK, 0x4114:0x4118] = [0, 0xC3, 0x00, 0x41]
        m[BANK, 0x4214:0x4216] = [0x18, 0xFE]
        m[1, TAG] = 0
        m[0xC1A6] = 1
        gb.button("right", delay=18)
        start = 0
        expected = None
        times = [[], []]
        i = 0

        def enter(_):
            nonlocal start, expected
            assert i < 2 * len(keys)
            b, s = keys[i // 2]
            r.B, r.C, r.D, r.E = b, s, 222, 196
            m[0xD61E] = 0xA5
            if i % 2 == 0:
                base = rom[b * PAGE + operand]
                pointers = check118.words(rom, b, s)
                expected = (
                    base,
                    struct.pack("<128H", *((p - base * PAGE) // 2 for p in pointers)),
                )
            m[0xFFFF] = 0
            start = gb._cycles()

        def leave(_):
            nonlocal i
            assert i < 2 * len(keys)
            b, s = keys[i // 2]
            times[i % 2].append(gb._cycles() - start)
            assert (r.D, r.E) == (222, 196)
            assert (m[0xD61E], bytes(m[1, FAN : FAN + 256])) == expected, (b, s)
            if cached:
                assert m[1, TAG : TAG + 3] == [b, s, expected[0]]
            i += 1
            if i == 2 * len(keys):
                m[BANK, 0x4116:0x4118] = [0x14, 0x42]

        gb.hook_register(BANK, 0x4100, enter, None)
        gb.hook_register(BANK, 0x4114, leave, None)
        for _ in range(240):
            gb.tick(10, False, False)
            if i == 2 * len(keys):
                break
        assert i == 2 * len(keys), (i, hex(r.PC))
        return times
    finally:
        c.gb.stop(save=False)


def verify(rom):
    import build122
    import check_grid90 as grid

    old = build122.TARGET.read_bytes()
    height, width = build118.fan.level().grid.shape
    keys = set()
    for y in range(8, height * 16, 16):
        for x in range(8, width * 16, 16):
            if rom[20 * PAGE + 0x800 + 2 * (y // 128 * 37 + x // 128)]:
                bank, slot, *_ = grid.decode(rom, x, y)
                if bank:
                    keys.add((bank, slot))
    keys = sorted(keys)
    assert len(keys) == 6448
    assert {k for k, _ in keys} == {r.start // PAGE for r in spans(old)}

    # Bound each isolated run to a short interrupt-free window. A clean
    # emulator also isolates consecutive batches across ROM bank changes.
    def measure(image, cached):
        from statistics import mean

        reads = [[], []]
        for j in range(0, len(keys), 806):
            batch = _exercise(image, keys[j : j + 806], cached)
            for dest, values in zip(reads, batch, strict=True):
                dest.extend(values)
        assert all(len(t) == len(keys) for t in reads)
        return tuple(round(mean(t), 2) for t in reads)

    before, again = measure(old, False)
    cold, warm = measure(rom, True)
    assert warm < cold < before and before == again
    return dict(
        banks=len(set(k for k, _ in keys)),
        cameras=len(keys),
        pointers_per_pass=len(keys) * 128,
        old_mean=before,
        cold_mean=cold,
        warm_mean=warm,
    )
