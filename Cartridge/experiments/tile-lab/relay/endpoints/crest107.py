"""Test every dry riser row against every feasible post-fill opening."""

from collections import Counter
from hashlib import sha256
from io import BytesIO
from struct import pack

from pyboy import PyBoy

from bench107 import BEFORE, OUT, check_layout
from columns102 import save
from compile_relay import PAGE, checksum

GUARD = bytes(range(128, 164))


def paint(rom):
    # Redirect the in-memory boot and both continuations to an isolated
    # request loop. Replace the unchanged near-floor pass with its result
    # so tests can put the new bottom exactly at the projected edge.
    data = bytearray(rom)
    bank = 114 * PAGE
    data[0x100:0x103] = bytes.fromhex("c3 50 01")
    code = bytes.fromhex("f3 31 00 cf 3e 73 ea 00 20 af ea 00 c0 3e a5 ea 01 c0")
    wait = 0x150 + len(code)
    code += bytes.fromhex("fa 00 c0 a7 28 fa fa 02 c0 4f c3 2c 42")
    for pc, tag in ((0x419F, 1), (0x411D, 2)):
        data[bank + pc : bank + pc + 3] = b"\xc3" + pack("<H", 0x150 + len(code))
        code += (
            bytes([0x3E, tag])
            + bytes.fromhex("ea 04 c0 af ea 00 c0 c3")
            + pack("<H", wait)
        )
    data[0x150 : 0x150 + len(code)] = code
    data[bank + 0x47E6 : bank + 0x47EC] = bytes.fromhex("fa 03 c0 e0 a1 c9")
    g = PyBoy(BytesIO(checksum(data)), window="null", sound_emulated=False)
    g.set_emulation_speed(0)
    m = g.memory
    try:
        g.tick(120, False)
        assert m[0xC001] == 165
        for i, (edge, top, stop, ink) in enumerate(cases()):
            m[0xFF70] = 2 + i % 2
            col = i % 20
            ptr = 0xD100 - 4 * (i % 6)
            # The caller only enters this routine with old bottom > edge.
            old = max(edge + 1, stop, top + 1)
            m[0xFF9C] = edge
            m[0xFFA0:0xFFA2] = [top, old]
            m[0xFFA4] = 2
            m[0xFFA8:0xFFAB] = [col, ptr & 255, ptr >> 8]
            m[0xFFAF] = 5
            m[0xD6D4:0xD6E8] = [255] * 20
            m[ptr - 4 : ptr + 32] = GUARD
            m[0xC002:0xC005] = [ink, stop, 0]
            m[0xC000] = 1
            for _ in range(3):
                g.tick(1, False)
                if not m[0xC000]:
                    break
            assert not m[0xC000] and g.register_file.SP == 0xCF00, i
            assert m[0xFFA0] == top and m[0xFFA4] == 5
            assert m[0xC004] in (1, 2)
            buffer = bytes(m[ptr - 4 : ptr + 32])
            assert buffer[: 4 + top] == GUARD[: 4 + top] and buffer[32:] == GUARD[32:]
            yield (m[0xC004], m[0xFFA1], bytes(m[0xD6D4:0xD6E8]), buffer)
    finally:
        g.stop(save=False)


def cases():
    for edge in range(28):
        for top in range(28):
            for stop in range(top, 29):
                yield edge, top, stop, 16 + ((top * 7 + edge * 3 + stop) % 40)


def main():
    if not __debug__:
        raise RuntimeError("Enable assertions")
    a, b = BEFORE.read_bytes(), (OUT / "both.gbc").read_bytes()
    check_layout(b)
    counts = Counter()
    for key, x, y in zip(cases(), paint(a), paint(b), strict=True):
        edge, top, stop, _ = key
        assert x == y, (key, x, y)
        if top < edge == stop:
            assert y[3][4 + edge] & 7 == 6
            group = "recovered"
        elif stop > max(top, edge):
            group = "solid"
        else:
            group = "hidden"
        counts[group] += 1
    print(counts)
    save(
        OUT / "crest.csv",
        [
            dict(group=k, cases=v, sha256=sha256(b).hexdigest())
            for k, v in sorted(counts.items())
        ],
    )


if __name__ == "__main__":
    main()
