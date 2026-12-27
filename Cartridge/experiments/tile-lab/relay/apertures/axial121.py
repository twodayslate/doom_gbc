"""Analytic lane intersections for the pair of parallel Hangar grilles."""

import re
from pathlib import Path

import project121
from compile_relay import PAGE
from rgb102 import assemble


def apply(data):
    code, tags = assemble(__file__)
    _, p = project121.asm()

    def install(bank, pc, chunk):
        start = (bank - 1) * PAGE + pc
        assert not any(data[start : start + len(chunk)])
        data[start : start + len(chunk)] = chunk

    # Bank 104 holds a directory growing upward and streams packed
    # downward. Only install this table in the pinned gap.
    assert data[103 * PAGE + 0x40F8 : 103 * PAGE + 0x40FA] == bytes.fromhex("3a71")
    assert tags["Start"] >= 0x4100 and 0x4A00 + 239 * 40 <= 0x713A
    # The covered test relies on a near opaque sample and a strict
    # lower bound on the projected distance to every rail.
    depth = 114 * PAGE + 0x6900
    assert all(
        int.from_bytes(data[depth + i * 2 : depth + i * 2 + 2], "little") < 160
        for i in range(40)
    )
    install(109, tags["Trial"], code[tags["Trial"] : tags["TrialEnd"]])
    install(104, tags["ReadProfile"], code[tags["ReadProfile"] : tags["ReadEnd"]])
    install(104, tags["Start"], code[tags["Start"] : tags["StartEnd"]])
    install(109, tags["Covered"], code[tags["Covered"] : tags["CoveredEnd"]])
    install(109, tags["Move"], code[tags["Move"] : tags["MoveEnd"]])
    i = 108 * PAGE + tags["Cut"] + 1
    data[i : i + 2] = p["Layer"].to_bytes(2, "little")
    i = 108 * PAGE + tags["Normal"] + 1
    data[i : i + 2] = p["After"].to_bytes(2, "little")
    i = 108 * PAGE + p["Reproject"]
    assert data[i : i + 3] == b"\xc3" + p["Clear"].to_bytes(2, "little")
    data[i + 1 : i + 3] = tags["Trial"].to_bytes(2, "little")
    faces = (
        Path(__file__).resolve().parents[4]
        / "plugins/phobos/engine/include/masked_walls.inc"
    ).read_text()
    records = bytearray()
    sources = set()
    for ident in (0, 2, 1):
        line = faces.split(f"projected_cols_{ident}[]=", 1)[1].splitlines()[0]
        for bank, addr in re.findall(
            r"\{(\d+),\(const uint8_t \*\)(0x[\da-f]+)\}", line
        ):
            assert 0xC000 <= int(addr, 16) <= 0xF000
            sources.add((256 + int(bank)) * PAGE + int(addr, 16) % PAGE)
            records.append(int(bank))
            records += int(addr, 16).to_bytes(2, "little")
    assert len(records) == 48 * 3
    for start in sources:
        for distance in range(160, 512):
            row = start + distance * 8
            assert not (data[row + 5] & 0xFC or data[row + 6])
    install(104, 0x4900, records)
    table = bytearray()
    for lateral in range(1, 240):
        for den in range(39, 0, -2):
            q, r = divmod(40 * lateral, den)
            flags = (
                (q >> 8)
                | ((r != 0) << 1)
                | ((8 * r > 7 * den) << 2)
                | ((2 * r > den) << 3)
            )
            table.extend((q & 255, flags if q < 512 else 128))
    install(104, 0x4A00, table)
    # Extend the upper Y boundary only if the next distant ray cannot
    # reach the rail. Never index a vertical profile beyond depth 511.
    limits = bytearray()
    for x in range(3689, 3928):
        limits.append(
            min(
                [255]
                + [
                    40 * r // d - 511
                    for r in (x - 3688, 3928 - x)
                    for d in range(1, 40, 2)
                    if 80 * r > 1023 * d
                ]
            )
        )
    install(109, 0x5300, limits)
