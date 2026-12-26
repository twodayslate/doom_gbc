"""Exercise the secondary directory on the emulated CPU, independently of yaw.

Run Route through GridHit or its live exit in an isolated in-memory ROM.
The probes only replace the startup and exit code. The actual MBC5 reads,
route instructions, directory pages and WRAM cell reader are unchanged.
No frame rates or rendered images are inferred from these probes.
"""

from collections import Counter
from hashlib import sha256
import io
from itertools import islice
from pathlib import Path
import struct
import subprocess
from tempfile import TemporaryDirectory

import numpy as np
from pyboy import PyBoy

import build_grid90 as link
import fans90 as fan

BANK = 20
BATCH = 128
# In memory only. Run batches on the emulated CPU without debugger hooks.
# Inputs live at C800 and output records at D000. The boot shim does not
# require a file-backed save. Patch only the entry point and both exits.
PROBE = """
SECTION "Boot", ROM0[$0100]
    jp $0150
SECTION "Setup", ROM0[$0150]
    di
    ld sp,$fffe
    ld a,2
    ldh [$ff70],a
    xor a
    ld [$d600],a
    ld [$c000],a
    ld a,20
    ld [$2000],a
    ld a,$a5
    ld [$c001],a
    jp Wait
SECTION "Probe", ROMX[$7000], BANK[1]
Wait:
    ld hl,$c800
    ld de,$d000
.ready
    ld a,[$c000]
    and a
    jr z,.ready
Next:
    FOR field,4
        ld a,[hli]
        ld [$c182+field],a
    ENDR
    ld a,[hli]
    ld [$c196],a
    ld a,[hli]
    ld [$c2ff],a
    ld a,[hli]
    ld [$c2fe],a
    push hl
    push de
    jp $4000
    ASSERT @ <= $7050
SECTION "Success", ROMX[$7050], BANK[1]
    ld a,1
    jr Record
SECTION "Fallback", ROMX[$7060], BANK[1]
    xor a
Record:
    pop hl
    ld [hli],a
    ld a,b
    ld [hli],a
    ld a,c
    ld [hli],a
    ld a,d
    ld [hli],a
    ld a,e
    ld [hli],a
    ld d,h
    ld e,l
    pop hl
    ld a,[$c000]
    dec a
    ld [$c000],a
    jp nz,Next
    jp Wait
    ASSERT @ <= $7080
"""


def probe_image(data, labels):
    with TemporaryDirectory() as tmp:
        subprocess.run(
            ["rgbasm", "-Werror", "-o", "probe.o", "-"],
            cwd=tmp,
            input=PROBE.encode(),
            check=True,
        )
        subprocess.run(["rgblink", "-o", "probe.bin", "probe.o"], cwd=tmp, check=True)
        code = (Path(tmp) / "probe.bin").read_bytes()
    test = bytearray(data)
    base = (BANK - 1) * fan.PAGE
    assert labels["Route"] == 0x4000 and labels["GridHit"] == 0x4100
    assert test[base + 0x7000 : base + 0x7080] == b"\xff" * 128
    test[0x100:0x103] = code[0x100:0x103]
    test[0x150:0x180] = code[0x150:0x180]
    test[base + 0x7000 : base + 0x7080] = code[0x7000:0x7080]
    for exit_name, target in (("GridHit", 0x7050), ("Route.live", 0x7060)):
        pc = base + labels[exit_name]
        test[pc : pc + 3] = struct.pack("<BH", 0xC3, target)
    return io.BytesIO(test)


def cases(m, directory):
    # Compare the optical grid and the collision grid independently. A
    # sight opening has a route, but does not become walkable by this test.
    optical = np.asarray(fan.optical(m)) != 255
    mapped = m.grid != 255
    assert np.all(optical[mapped])
    assert np.array_equal(directory[:, :, 0] > 0, optical)
    assert mapped.sum() == 17312 and optical.sum() == 17395
    for (r, c), present in np.ndenumerate(optical):
        if not present:
            yield "solid", 16 * c + 8, 16 * r + 8, None, 0, 9, 0
            continue
        expected = directory[r, c].tobytes()
        group = "map" if mapped[r, c] else "optical"
        # Check both sides of every boundary as well as the cell center.
        for dx, dy in ((8, 8), (0, 0), (15, 0), (0, 15), (15, 15)):
            yield group, 16 * c + dx, 16 * r + dy, expected, 0, 9, 0
    assert optical[1616 // 16, 1856 // 16]
    for mission, view, menu in ((1, 9, 0), (0, 7, 0), (0, 5, 0), (0, 9, 1)):
        yield "guard", 1856, 1616, None, mission, view, menu
    for x, y in ((296 * 16, 1616), (1856, 184 * 16)):
        yield "bounds", x, y, None, 0, 9, 0


def exercise(data, labels, probes):
    gb = PyBoy(probe_image(data, labels), window="null", sound_emulated=False)
    totals = Counter()
    hits = Counter()
    mem, cpu = gb.memory, gb.register_file
    try:
        gb.set_emulation_speed(0)
        gb.tick(120, False)
        assert mem[0xC001] == 0xA5 and mem[0xC000] == 0, ("boot", hex(cpu.PC))
        while batch := list(islice(probes, BATCH)):
            n = len(batch)
            payload = b"".join(
                struct.pack("<HHBBB", x, y, mission, view, menu)
                for _, x, y, _, mission, view, menu in batch
            )
            mem[0xC800 : 0xC800 + len(payload)] = payload
            mem[0xC000] = n
            for _ in range(12):
                gb.tick(1, False)
                if not mem[0xC000]:
                    break
            assert mem[0xC000] == 0 and cpu.SP == 0xFFFE, ("timeout", hex(cpu.PC))
            output = bytes(mem[0xD000 : 0xD000 + n * 5])
            for probe, (hit, ptr) in zip(
                batch, struct.iter_unpack("<B4s", output), strict=True
            ):
                group, x, y, expected, *_ = probe
                actual = ptr if hit else None
                assert hit in (0, 1) and actual == expected, (
                    group,
                    x,
                    y,
                    expected,
                    actual,
                )
                totals[group] += 1
                hits[group] += hit
    finally:
        gb.stop(save=False)
    return totals, hits


def run():
    if not __debug__:
        raise RuntimeError("Enable assertions for the grid lookup checks")
    rom = link.TARGET.read_bytes()
    m = fan.level()
    banks, head, stats, directory = fan.pack(m, 3)
    code, labels = link.assembly()
    # Verify the actual image contains the compiled directory and all
    # referenced pointer tables and streams, including every bearing.
    for bank, blob in banks.items():
        start = bank * fan.PAGE
        assert rom[start : start + len(blob)] == blob, ("bank", bank)
    base = BANK * fan.PAGE
    assert rom[base + 0x800 : base + 0x800 + len(head)] == head
    assert rom[base : base + 0x400] == code[fan.PAGE : fan.PAGE + 0x400]
    totals, hits = exercise(rom, labels, cases(m, directory))
    assert hits["map"] == 17312 * 5 and hits["optical"] == 83 * 5
    assert totals["solid"] == m.grid.size - 17395
    assert totals["guard"] == 4 and totals["bounds"] == 2
    assert rom == link.TARGET.read_bytes(), "ROM changed during validation"
    rows = []
    for group in ("map", "optical", "solid", "guard", "bounds"):
        n = totals[group]
        cells = n // 5 if group in ("map", "optical") else n if group == "solid" else 0
        rows.append(
            dict(
                group=group,
                cells=cells,
                probes=n,
                grid_hits=hits[group],
                live_exits=n - hits[group],
                wrong_descriptors=0,
                directory_sha256=sha256(directory.tobytes()).hexdigest(),
                sha256=sha256(rom).hexdigest(),
            )
        )
    link.save("cells", rows)
    print(
        sum(totals.values()),
        "CPU lookups,",
        sum(hits.values()),
        "hits,",
        sum(s["cameras"] for s in stats),
        "cameras,",
        rows[0]["sha256"],
    )


if __name__ == "__main__":
    run()
