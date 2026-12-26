"""Compose two live, staggered 20-bearing strip passes on the cartridge.

The two 4-pixel halves still have to share a single CGB tile and palette.
Fit 128 or 1,024 guarded joins from the projected strip output before the
foreground pass. No atlas changes, desktop reference or PC frames required.
"""

from collections import Counter
from functools import lru_cache
from pathlib import Path
from tempfile import TemporaryDirectory
import re
import subprocess

import numpy as np
from live40 import dual
from shared import NATIVE_COLORS

PAGE = 16384
OUT = Path("build/shared-v90/relay")
HOOK = (249, 0x425C)
HIGH_BANK = 506
HIGH_BINS = (HIGH_BANK - 1) * PAGE + 0x6800


def _layout(expanded):
    return (HIGH_BINS, 1024) if expanded else (dual.BINS, 128)


@lru_cache(maxsize=16)
def _asm(rotations, expanded=False):
    # Use the original live40 dispatch/clip flags and arctangent offsets.
    dispatch = (dual.ROOT / "paired.asm").read_text().split("\n.left\n", 1)[0]
    assert dispatch.endswith("jp bcall") and "Exit:" in dispatch
    source = Path(__file__).with_suffix(".asm")
    with TemporaryDirectory() as tmp:
        work = Path(tmp)
        (work / "dispatch.inc").write_text(dispatch + "\n")
        subprocess.run(
            [
                "rgbasm",
                "-Werror",
                "-D",
                f"ROTATIONS={rotations}",
                "-D",
                f"EXPANDED={int(expanded)}",
                "-o",
                "a.o",
                source,
            ],
            cwd=work,
            check=True,
        )
        subprocess.run(
            ["rgblink", "-o", "a.bin", "-n", "a.sym", "a.o"], cwd=work, check=True
        )
        symbols = {
            k: (int(b, 16), int(a, 16))
            for b, a, k in re.findall(
                r"(\w+):(\w+) (\S+)", (work / "a.sym").read_text()
            )
        }
        return (work / "a.bin").read_bytes(), symbols


def _install(data, rotations, expanded=False):
    code, sym = _asm(rotations, expanded)
    rom = bytearray(data)
    assert len(rom) == 512 * PAGE

    def patch(bank, addr, old, new):
        i = (bank - 1) * PAGE + addr
        assert len(old) == len(new) and rom[i : i + len(old)] == old, (bank, hex(addr))
        rom[i : i + len(new)] = new

    sections = [("Pair", 234, 0), ("Exit", 249, 255), ("Blend", 255, 255)]
    if expanded:
        import expand

        expand.Space(rom).reserve(HIGH_BANK, 0x6200, 0x1E00)
        sections.extend([("Group", HIGH_BANK, 255), ("HighSource", 256, 255)])
        # Install already copies the projector to $df00. Extend the same
        # copy through the bank-switching stub, leaving $dfc0..$dfff free.
        patch(
            234,
            0x41E2,
            bytes.fromhex("21 3e 00"),
            bytes([0x21, sym["HighJoinEnd"][1] - 0xDF00, 0]),
        )
    for label, bank, pad in sections:
        b, start = sym[label]
        end = sym[label + "End"][1]
        i = (b - 1) * PAGE
        patch(bank, start, bytes([pad]) * (end - start), code[i + start : i + end])
    for bank, addr, expected in [
        (232, 0x40C2, 0x5F4D),
        (232, 0x475D, 0x5F4D),
        (253, 0x7BC2, 0x7C14),
    ]:
        patch(bank, addr, expected.to_bytes(2, "little"), bytes.fromhex("2b d4"))
    # The first pass still computes risers but never appends to the
    # persistent actor clipping stack. The second owns those records.
    patch(232, 0x467F, bytes.fromhex("fa fe c2"), bytes.fromhex("fa 3f d4"))
    patch(234, 0x7B54, bytes.fromhex("1e e8 21"), bytes.fromhex("c3 50 41"))
    source = 248 * PAGE + 0x424C
    end = 0x42D0 if rom[source] == 0xC3 else 0x424C
    patch(249, end, bytes.fromhex("c8 fe b0"), bytes.fromhex("c3 53 42"))
    base, keys = _layout(expanded)
    assert rom[base : base + 6 * keys] == b"\xff" * (6 * keys)
    return rom, sym


def _patterns(rom, cells, expanded=False):
    atlas = np.frombuffer(rom, "u1", 3840, dual.ATLAS).reshape(240, 16)
    raw = np.frombuffer(rom, "<u2", 20, dual.ATLAS + 3840).reshape(5, 4)
    pal = np.zeros((8, 4, 3), "i4")
    pal[NATIVE_COLORS] = (raw[:, :, None] >> [0, 5, 10]) & 31
    pal[6] = [[3, 3, 2], [8, 6, 4], [1, 5, 1], [2, 8, 1]]
    distance = ((pal[:, None, :, None, :] - pal[None, :, None, :, :]) ** 2).sum(
        4, dtype="i4"
    )
    shapes = dual.variants(dual.pixels(atlas)).reshape(-1, 8, 8)
    ink3 = (shapes == 3).any((1, 2))

    def index(t, a):
        return dual.SLOT[a & 8, t] + 240 * ((a & 96) >> 5)

    def side(p, source, i, s):
        ref = shapes[i, :, s : s + 4]
        return distance[p, source][shapes[:, :, s : s + 4], ref[None]].sum(
            (1, 2), dtype="i4"
        )

    candidates = []
    for (lid, a, rid, b), freq in Counter(map(bytes, cells.reshape(-1, 4))).items():
        q, r = a & 7, b & 7
        if lid == rid or a & 0x90 or b & 0x90:
            continue
        if q != r and (not expanded or 6 in (q, r)):
            continue
        if (a & 8, lid) not in dual.SLOT or (b & 8, rid) not in dual.SLOT:
            continue
        left, right = index(lid, a), index(rid, b)

        # The paired tile may borrow either source palette. Keep the
        # hazard ramp separate and exclude the HUD's reserved ink.
        original = best = 2**30
        for p in (q,) if q == r else (q, r):
            errs = side(p, q, left, 0) + side(p, r, right, 4)
            if p == 3:
                errs[ink3] = 2**30
            if p == q:
                original = min(original, int(errs[left]))
            if p == r:
                original = min(original, int(errs[right]))
            j = int(errs.argmin())
            if errs[j] < best:
                best, i, color = int(errs[j]), j, p
        # Each accepted hit is closer to the requested halves than
        # displaying either of the original tiles unchanged.
        gain = original - best
        if gain <= 0:
            continue
        bank, tile = dual.SLOTS[i % 240]
        result = (tile, bank | color | ((i // 240) << 5))
        # Favor common pairs in the larger table with an extra frequency
        # factor. Both scores stay integral for deterministic tie-breaking.
        score = freq * freq * gain if expanded else freq * gain
        candidates.append((score, (lid, rid), (a, b), result))
    candidates.sort(reverse=True)

    def table(k):
        d = {}
        for row in candidates:
            lid, rid = row[1]
            key = (((rid << k) | (rid >> (8 - k))) ^ lid) & 127
            if expanded:
                key |= ((lid ^ rid) & 7) << 7
            d.setdefault(key, row)
        return sum(row[0] for row in d.values()), -k, d

    _, neg, selected = max(map(table, range(8)))
    return -neg, {idx: row[1:] for idx, row in selected.items()}


def build(data: bytes, *, expanded=False) -> bytes:
    """Link the dual geometry pass after installing the single-pass strips."""
    if not __debug__:
        raise RuntimeError("Enable assertions when building the cartridge")
    rom, sym = _install(data, 3, expanded)
    cells = dual.probe(rom, sym)
    rotate, selected = _patterns(rom, cells, expanded)
    print("40-ray joins", len(selected), "rotation", rotate, flush=True)
    rom, _ = _install(data, rotate, expanded)
    base, keys = _layout(expanded)
    for key, row in selected.items():
        for j, v in enumerate(row):
            start = base + 2 * keys * j + 2 * key
            rom[start : start + 2] = bytes(v)
    rom[334:336] = bytes(2)
    rom[334:336] = (sum(rom) & 65535).to_bytes(2, "big")
    assert data[dual.ATLAS : dual.ATLAS + 3880] == rom[dual.ATLAS : dual.ATLAS + 3880]
    return bytes(rom)


def verify(data, *, expanded=False):
    """Recompute all forty stored depths and every join from the two native passes."""
    import hashlib
    import math
    from capture90 import shots
    from measure90 import camera, VIEW_SHARED

    lut = {}
    base, keys = _layout(expanded)
    for i in range(keys):
        row = []
        for j in range(3):
            p = base + j * keys * 2 + 2 * i
            row.extend(data[p : p + 2])
        if row == [255] * 6:
            continue
        lid, rid, a, b, tile, attr = row
        assert attr & 7 in (a & 7, b & 7)
        assert (attr & 8, tile) in dual.SLOT
        lut[lid, a, rid, b] = tile, attr
    angles = bytes(
        round(math.atan((x - 80) / 80) * 256 / math.tau) & 255 for x in range(2, 160, 4)
    )
    assert len(set(angles)) == 40
    run = camera(data)
    g = run.gb
    m = g.memory
    pending = []
    errors = []
    counts = Counter()
    if expanded:
        start = 255 * PAGE + 0x7280
        stub = data[start : start + 25]
        assert stub[0] == 0xF3 and stub[-2:] == bytes.fromhex("fb c9")

    def observe(before):
        if errors:
            return
        try:
            first = m[0xD43F] == 1
            planes = np.array([m[i : i + 448] for i in (0xD000, 0xD200)], "u1").reshape(
                2, 14, 32
            )[:, :, :20]
            depth = np.frombuffer(bytes(m[0xC1B8:0xC208]), "<u2")
            # Last two pairs cross $c1ff, so verify the level header
            # remains intact as well as checking the full depth array.
            header = bytes(m[0xC100:0xC182])
            if expanded:
                assert bytes(m[0xDF80:0xDF99]) == stub
            if before:
                assert len(pending) == (0 if first else 1)
                assert bytes(m[0xD42B:0xD43F]) == (
                    angles[::2] if first else angles[1::2]
                )
                np.testing.assert_array_equal(depth[::2], depth[1::2])
                if first:
                    assert not m[0xCE04] and not any(m[7, 0xD3C0:0xD3D4])
                pending.append((planes, depth, header))
            elif first:
                assert header == pending[0][2]
                left = np.array(
                    [m[3, i : i + 448] for i in (0xA300, 0xA500)], "u1"
                ).reshape(2, 14, 32)[:, :, :20]
                np.testing.assert_array_equal(left, pending[0][0])
            else:
                (left, z0, h0), (right, z1, h1) = pending
                pending.clear()
                assert h0 == h1 == header
                np.testing.assert_array_equal(depth[::2], z0[::2])
                np.testing.assert_array_equal(depth[1::2], z1[1::2])
                counts["different_depths"] += int((z0[::2] != z1[1::2]).sum())
                expected = right.copy()
                for y, x in zip(*np.where((left != right).any(0))):
                    counts["different_cells"] += 1
                    value = lut.get((*left[:, y, x], *right[:, y, x]))
                    if value is not None:
                        counts["joined_cells"] += 1
                        expected[:, y, x] = value
                np.testing.assert_array_equal(planes, expected)
                counts["draws"] += 1
        except Exception as err:
            errors.append(err)

    try:
        g.hook_register(*HOOK, observe, True)
        g.hook_register(236, 0x7413, observe, False)
        cases = [s for s in shots()[0] if s.background]
        for case in cases:
            x, y, yaw = case.camera[:3]
            run.view(x - run.m.ox, run.m.oy - y, yaw, VIEW_SHARED, opened=case.opened)
            if errors:
                raise errors[0]
            assert not pending
        assert len(cases) == 123 and counts["draws"] >= 123 and counts["joined_cells"]
    finally:
        g.stop(save=False)
    return dict(
        views=len(cases),
        **counts,
        depths=counts["draws"] * 40,
        cells=counts["draws"] * 280,
        keys=len(lut),
        sha256=hashlib.sha256(data).hexdigest(),
    )


if __name__ == "__main__":
    import csv

    if not __debug__:
        raise RuntimeError("Enable assertions when testing the cartridge")
    for suffix, expanded in (("small", False), ("", True)):
        name = f"r40{suffix}.gbc"
        result = verify((OUT / name).read_bytes(), expanded=expanded)
        print(name, result, flush=True)
        with (OUT / f"pair40{suffix}.csv").open("w", newline="") as fp:
            writer = csv.DictWriter(fp, fieldnames=list(result), lineterminator="\n")
            writer.writeheader()
            writer.writerow(result)
