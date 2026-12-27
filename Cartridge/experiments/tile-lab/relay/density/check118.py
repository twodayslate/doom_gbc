"""Verify the installed direction tables and the live rays, tiles and clipping."""

import math
import struct
from concurrent.futures import ProcessPoolExecutor
from hashlib import sha256
from statistics import mean

import check_grid90 as grid
import check_rays90 as rays
import edge118
from build118 import (
    BANKS,
    BEFORE,
    INDEX,
    OUT,
    PAGE,
    PIN,
    assembly,
    checksum,
    fan,
    install,
    trace,
)
from check117 import split_check
from columns102 import save
from detail117 import measure
from measure90 import shots


def words(rom, bank, slot):
    *_, operand = assembly()
    b = bank * PAGE
    base = rom[b + operand]
    (start,) = struct.unpack_from("<H", rom, b + INDEX + 2 * slot)
    assert base in (32, 40, 48, 64) and PAGE <= start < 2 * PAGE
    p = b + start - PAGE
    out = []
    addr = None
    for _ in range(16):
        bits = rom[p]
        p += 1
        for j in range(7, -1, -1):
            if bits & (1 << j):
                (v,) = struct.unpack_from("<H", rom, p)
                p += 2
                addr = base * PAGE + 2 * v
            assert addr is not None
            out.append(addr)
    assert p <= b + PAGE
    return out


def path_at(rom, addr):
    for end in range(addr + 2, addr + 129, 2):
        if rom[end - 1] >= 126:
            assert (end - 1) // PAGE == addr // PAGE and addr // PAGE in BANKS
            return rom[addr:end]
    raise AssertionError("No sector terminator")


def reader(rom, bank, slot, bearing):
    return path_at(rom, words(rom, bank, slot)[bearing])


def coverage():
    rom = (OUT / "dense.gbc").read_bytes()
    old = BEFORE.read_bytes()
    assert sha256(old).hexdigest() == PIN
    rows = trace()
    rebuilt = bytearray(old)
    install(rebuilt, rows)
    assert checksum(rebuilt) == rom
    records = changes = longest = events = cells = 0
    for x, y, coords, expected in rows:
        entry = grid.decode(rom, x, y)
        bank, slot, x0, y0 = entry
        assert (x0, y0) == (x % 256, y % 256)
        for r, c in coords:
            assert grid.decode(rom, 16 * c + 8, 16 * r + 8) == entry
            cells += 1
        ob, os, *_ = grid.decode(old, x, y)
        seq = words(rom, bank, slot)
        for k, (addr, b) in enumerate(zip(seq, expected, strict=True)):
            assert path_at(rom, addr) == b
            if k % 2 == 0:
                assert grid.stream(old, ob, os, k // 2) == b
            changes += int(k == 0 or b != expected[k - 1])
            records += 1
            events += len(b) // 2
            longest = max(longest, len(b) // 2)
    assert longest <= 32 and records == 6448 * 128
    for i in range(25):
        x, y = (i % 5 - 2) * 8, (i // 5 - 2) * 8
        for u in range(1024):
            yaw = ((u + 2) // 4) % 256
            key = rom[20 * PAGE + 0x1000 + i * 256 + yaw]
            delta = rom[20 * PAGE + 0x2E00 + (u % 4) * 256 + key]
            a = (u + 0.5) * math.pi / 512
            angle = math.atan2(
                y + fan.RADIUS * math.sin(a), x + fan.RADIUS * math.cos(a)
            )
            assert (yaw + delta) % 256 == 2 * (
                round(angle * 64 / math.pi + 1e-10) % 128
            )
    return dict(
        cameras=len(rows),
        cells=cells,
        paths=records,
        unchanged_even=records // 2,
        words=changes,
        events=events,
        longest=longest,
        angles=25 * 1024,
    )


def check(tag):
    dense = tag in ("both", "dense")
    edges = tag in ("both", "edges")
    path = BEFORE if tag == "before" else OUT / (tag + ".gbc")
    rom = path.read_bytes()
    read = reader if dense else grid.stream
    key = dict(build=tag, sha256=sha256(rom).hexdigest())
    result = {}
    if edges:
        copy = bytearray((OUT / "dense.gbc" if dense else BEFORE).read_bytes())
        edge118.apply(copy)
        assert checksum(copy) == rom
        result["edges"] = [dict(**key, **edge118.verify(rom))]
    info = rays.exercise(
        rom,
        40,
        phase_addr=0xD6FD,
        fine_path=True,
        read_path=read,
        bearings=128 if dense else 64,
    )
    result["rays"] = [dict(**key, **info)]
    print(tag, info, flush=True)
    lookup = edge118.tables(rom) if edges else None
    split = split_check(rom, lookup, edge118.SLOTS if edges else ())
    print(tag, split, flush=True)
    result["split"] = [dict(**key, **split)]
    result["missions"] = [dict(**key, **r) for r in grid.mission_tests(rom)]
    cases = [s for s in shots()[0] if s.background]
    detail = list(measure(tag, 40, cases, path=path, dense=dense, read_path=read))
    result["detail"] = detail
    result["counts"] = [
        dict(
            build=tag,
            views=len(detail),
            **{
                k: round(mean(r[k] for r in detail), 4)
                for k in ("angles", "bearings", "paths", "geometry", "records")
            },
        )
    ]
    assert rom == path.read_bytes()
    return result


def main():
    with ProcessPoolExecutor(4) as pool:
        f = pool.submit(coverage)
        rows = list(pool.map(check, ("before", "dense", "edges", "both")))
        cov = f.result()
        print(cov)
        save(OUT / "check-coverage.csv", [cov])
    for i in (0, 1):
        assert [dict(r, build="") for r in rows[i]["detail"]] == [
            dict(r, build="") for r in rows[i + 2]["detail"]
        ]
    for key in ("rays", "split", "edges", "missions", "detail", "counts"):
        save(
            OUT / f"check-{key}.csv", [r for group in rows for r in group.get(key, [])]
        )


if __name__ == "__main__":
    main()
