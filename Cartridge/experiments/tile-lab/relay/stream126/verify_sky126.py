"""Exercise every angle and every nonempty vertical slice of the linked sky."""

from io import BytesIO

from pyboy import PyBoy

import build125
from compile_relay import checksum
from rgb102 import assemble
from sky126 import BASE


def verify(rom):
    old = build125.TARGET.read_bytes()
    ref = []
    for i in range(BASE + 0x4F00, BASE + 0x4F80, 2):
        p = BASE + int.from_bytes(old[i : i + 2], "little")
        ref.append(old[p : p + 28])
    code, labels = assemble(__file__)
    harness = code[labels["Harness"] : labels["HarnessEnd"]]
    data = bytearray(rom)
    data[0x100:0x103] = bytes.fromhex("c3 50 01")
    data[0x150 : 0x150 + len(harness)] = harness
    gb = PyBoy(BytesIO(checksum(data)), window="null", sound_emulated=False)
    guard = bytes(range(128, 160))
    count = 0
    try:
        gb.set_emulation_speed(0)
        gb.tick(120, False)
        m = gb.memory
        assert m[0xC001] == 0xA5
        for start in range(28):
            for end in range(start + 1, 29):
                expect = b"".join(
                    guard[: 2 + start] + column[start:end] + guard[2 + end :]
                    for column in ref
                )
                for fine in range(4):
                    # The first destination straddles a page boundary.
                    m[0xC0E6:0xC8E6] = guard * 64
                    m[0xFFA0] = start
                    m[0xFFA1] = end - start
                    m[0xFFAE] = fine
                    m[0xC000] = 1
                    for _ in range(3):
                        gb.tick(1, False)
                        if not m[0xC000]:
                            break
                    assert not m[0xC000] and gb.register_file.SP == 0xCF00
                    assert bytes(m[0xC0E6:0xC8E6]) == expect, (start, end, fine)
                    count += 64
    finally:
        gb.stop(save=False)
    assert count == 103936
    return dict(angles=256, spans=count, changed=0, guard_writes=0)
