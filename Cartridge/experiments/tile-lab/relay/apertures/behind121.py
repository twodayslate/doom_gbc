"""Scan both grille layers without a stack reload on each empty sample."""

from hashlib import sha256

from compile_relay import PAGE
from rgb102 import assemble


def apply(data):
    code, labels = assemble(__file__)
    a, b = labels["Test"], labels["End"]
    base = 244 * PAGE
    assert sha256(data[base + a : base + 0x626E]).hexdigest() == (
        "3e8b558abd8363c7146dedf841c92263146ed2da9818d8a62aac72237064c364"
    )
    data[base + a : base + b] = code[a:b]


def verify(rom, cases=640):
    """Run the exact old and new SM83 functions on the same packed layers."""
    from io import BytesIO
    from random import Random
    from struct import pack

    from build120 import TARGET
    from pyboy import PyBoy

    def runner(data):
        image = bytearray(data)
        image[0x100:0x103] = bytes.fromhex("c35001")
        # Direct call with the 4 bytes of far-call padding above the return.
        code = bytes.fromhex(
            "f3 af e040 ea00c0 31 00cf 3ef5 ea0020 3ea5 ea01c0 "
            "fa00c0 b7 28fa cd 7760 ea02c0 af ea00c0 18ef"
        )
        image[0x150 : 0x150 + len(code)] = code
        g = PyBoy(BytesIO(image), window="null", sound_emulated=False)
        g.set_emulation_speed(0)
        g.tick(120, False)
        assert g.memory[0xC001] == 165
        return g

    rng = Random(121)
    engines = runner(TARGET.read_bytes()), runner(rom)
    hits = 0
    try:
        for i in range(cases):
            left = rng.randrange(-24, 160)
            right = rng.randrange(max(1, left), 202)
            top = rng.randrange(-50, 112)
            foot = rng.randrange(max(1, top), 145)
            depth = rng.randrange(1, 1024)
            args = pack("<hhhhH", left, right, top, foot, depth)
            rows = bytearray()
            for layer in range(80):
                mask = 0
                if rng.randrange(6) < i % 5:
                    mask = 1 << rng.randrange(56)
                z = rng.choice((0, max(0, depth - i % 6), rng.randrange(1024)))
                rows += pack("<H", z) + mask.to_bytes(7, "little")
            result = []
            for g in engines:
                m = g.memory
                m[6, 0xDD00:0xDFD0] = rows
                m[0xCF04:0xCF0E] = args
                m[0xFF70] = 3
                m[0xC000] = 1
                for _ in range(6):
                    g.tick(1, False)
                    if not m[0xC000]:
                        break
                assert not m[0xC000] and g.register_file.SP == 0xCF00
                assert m[0xFF70] & 7 == 3
                result.append(m[0xC002])
            assert result[0] == result[1], (i, args.hex(), result)
            hits += result[0]
    finally:
        for g in engines:
            g.stop(save=False)
    assert 0 < hits < cases
    return dict(cases=cases, blocked=hits)
