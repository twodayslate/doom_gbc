"""Compile the upper sky bands and retain an exact cropped representation."""

import build125
from compile_relay import PAGE
from rgb102 import assemble

BASE = 114 * PAGE


def program(rows, tail):
    code = bytearray((0x62, 0x69))  # ld h,d / ld l,c
    a = 8
    if tail:
        code.extend((0x3E, 8))  # reset A after any prefix
    for value in rows:
        if a != value:
            code.append(0x3C if value == 8 else 0x3D)  # inc / dec a
            a = value
        code.append(0x22)  # ld [hli],a
    if tail:
        code.append(0xC3)  # jp Tail
        code.extend(tail.to_bytes(2, "little"))
    else:
        # Save the advanced destination in D:C and jump to the suffix at $52:E.
        code.extend(bytes.fromhex("54 4d 6b 26 52 e9"))
    return code


def apply(data):
    old = build125.TARGET.read_bytes()

    def put(a, s):
        target = slice(BASE + a, BASE + a + len(s))
        assert data[target] == old[target]
        data[target] = s

    code, labels = assemble(__file__)
    for name in ("Continuous", "BoundSky", "Dispatch", "Crop", "Flat", "Copy"):
        a, b = labels[name], labels[name + "End"]
        put(a, code[a:b])
    ptrs = bytearray()
    records = {}
    prefix, suffix = {}, {}
    front, back = bytearray(), bytearray()
    for i in range(BASE + 0x4F00, BASE + 0x4F80, 2):
        p = int.from_bytes(old[i : i + 2], "little")
        assert p == 0x4D80 or p in range(0x5000, 0x5300, 32)
        samples = old[BASE + p : BASE + p + 28]
        assert samples[14:] == bytes([7]) * 14 and set(samples) <= {7, 8}
        if samples not in records:
            addr = 0x5100 + 16 * len(records)
            assert addr < 0x5290
            records[samples] = addr
            head, end = samples[:8], samples[8:14]
            if head not in prefix:
                prefix[head] = len(front)
                front.extend(program(head, None))
            if end not in suffix:
                suffix[end] = 0x90 + len(back)
                back.extend(program(end, labels["Tail"]))
            put(addr, bytes((prefix[head], suffix[end])) + samples[:14])
        ptrs.extend(records[samples].to_bytes(2, "little"))
    assert len(records) == 25 and len(prefix) == 9 and len(suffix) == 6
    assert 0x5000 + len(front) <= labels["Crop"], len(front)
    assert 0x5290 + len(back) <= 0x5300, len(back)
    put(0x5000, front)
    put(0x5290, back)
    put(0x4F00, ptrs)
