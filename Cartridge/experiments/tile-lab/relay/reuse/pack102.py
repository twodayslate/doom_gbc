"""Specialize the Hangar packer by screen column and pair of output planes."""

from hashlib import sha256
from pathlib import Path
from rgb102 import assemble
from compile_relay import PAGE, checksum

BANK = 116
PIN = "e34e39981b3709c8298b5ddbe06876845ae9d16860d8c44063b852f124fe47ed"


def check_sources(rom):
    """Check the private canvas and the 32-byte wall-slot addressing."""
    grid = (115 - 1) * PAGE
    assert rom[grid + 0x40AC : grid + 0x40BB] == bytes.fromhex(
        "f0a88787f6806f26552ae0a92ae0aa"
    )
    assert rom[grid + 0x4372 : grid + 0x4385] == bytes.fromhex(
        "e63f5f16a3cb370767e6e06f7ce607c6b4671a"
    )
    crossings = set()
    for x in range(20):
        entry = grid + 0x5580 + 4 * x
        private = int.from_bytes(rom[entry : entry + 2], "little")
        assert private == 0xA700 + 28 * x
        for y in range(13):
            if (private + 2 * y + 1) & 255 == 255:
                crossings.add((x, y))
    assert crossings == {(9, 1), (18, 3)}
    for slot in range(64):
        assert (0xB404 + 32 * slot) & 255 <= 256 - 28


def patch(rom):
    if not __debug__:
        raise RuntimeError("Enable assertions to check packer layout")
    check_sources(rom)
    base = (BANK - 1) * PAGE
    assert sha256(rom[BANK * PAGE : (BANK + 1) * PAGE]).hexdigest() == PIN
    code, labels = assemble(__file__)
    result = bytearray(rom)
    for label, lo, limit in (
        ("Pack", 0x4100, 0x4CD8),
        ("PackB", 0x5C00, 0x6000),
        ("PackC", 0x7000, 0x7400),
        ("PackD", 0x7C00, 0x8000),
    ):
        end = labels[label + "End"]
        assert labels[label] == lo < end <= limit
        if label != "Pack":
            assert all(v == 255 for v in rom[base + lo : base + end])
        result[base + lo : base + end] = code[lo:end]
    assert all(v == 255 for v in rom[base + 0x4D00 : base + 0x4F40])
    # Page-align the 36 material entries for direct indexed reads.
    result[base + 0x4D00 : base + 0x4D24] = rom[base + 0x4CD8 : base + 0x4CFC]
    result[base + 0x4E00 : base + 0x4E40] = bytes((i & 3) << 6 for i in range(64))
    result[base + 0x4F00 : base + 0x4F40] = bytes(0x60 + (i >> 2) for i in range(64))
    return checksum(result)


def verify(path):
    """Run both native packers with identical legal inputs and poisoned output planes."""
    import csv
    import io
    from contextlib import contextmanager
    from unittest.mock import patch as override

    import numpy as np
    from pyboy import PyBoy
    import bench102
    import verify95

    old = bench102.BEFORE.read_bytes()
    assert __debug__ and sha256(old).hexdigest() == bench102.PIN
    new = path.read_bytes()
    assert (
        patch(old)[BANK * PAGE : (BANK + 1) * PAGE]
        == new[BANK * PAGE : (BANK + 1) * PAGE]
    )
    check_sources(new)

    # Use the v95 writer launcher with MBC5 RAM enabled and a call to Pack.
    boot = verify95.BOOT.replace(
        "ld a,118", "ld a,10\n    ld [$0000],a\n    ld a,116"
    ).replace("call $4000", "call $4100")
    with override.object(verify95, "BOOT", boot):
        shim = verify95.shim()
    done = shim.index(bytes.fromhex("cd 00 41"), 0x150) + 3

    @contextmanager
    def worker(rom):
        image = bytearray(rom)
        for lo, hi in ((0x100, 0x103), (0x150, 0x190)):
            image[lo:hi] = shim[lo:hi]
        gb = PyBoy(io.BytesIO(image), window="null", sound_emulated=False)
        try:
            gb.set_emulation_speed(0)
            gb.tick(120, False)
            m = gb.memory
            assert m[0xC001] == 0xA5
            ticks = []

            def stamp(_):
                ticks.append(gb._cycles())

            gb.hook_register(BANK, 0x4100, stamp, None)
            gb.hook_register(0, done, stamp, None)

            def draw(bank, panel, private, slots):
                ticks.clear()
                m[0xFF70] = bank
                m[0xD000:0xE000] = panel
                m[3, 0xA700 : 0xA700 + len(private)] = private
                m[1, 0xB400 : 0xB400 + len(slots)] = slots
                m[0xC000] = 1
                for _ in range(8):
                    gb.tick(1, False)
                    if not m[0xC000]:
                        break
                assert (
                    m[0xC000] == 0 and len(ticks) == 2 and gb.register_file.SP == 0xFFFE
                )
                assert m[0xFF70] & 7 == bank
                return bytes(m[0xD000:0xE000]), ticks[1] - ticks[0]

            yield draw
        finally:
            gb.stop(save=False)

    totals = {}
    digest = sha256(new).hexdigest()
    rng = np.random.default_rng(102)
    coverage = set()
    with worker(old) as ref, worker(new) as target:
        for i in range(4096):
            bank = 2 + i % 2
            panel = rng.integers(256, size=4096, dtype="u1")
            private = rng.integers(64, size=(20, 28), dtype="u1")
            slots = rng.integers(16, size=(64, 32), dtype="u1")
            panel[0x4A8:0x4BC] %= 36
            for x in range(20):
                first = (i + x) % 29
                if i % 5 == 0:
                    first = 28
                if i % 5 == 2:
                    first = 0
                private[x, :first] %= 16
                if first == 28 and i % 3 != 0:
                    addr = 0xB404 + 32 * ((i * 9 + x) % 64)
                else:
                    addr = 0xA700 + 28 * x
                    coverage.update(
                        (int(a), int(b))
                        for a, b in zip(private[x, ::2], private[x, 1::2])
                    )
                panel[0x480 + 2 * x : 0x482 + 2 * x] = addr & 255, addr >> 8
                panel[0x6D4 + x] = first
            inputs = bank, panel.tobytes(), private.tobytes(), slots.tobytes()
            expected, t0 = ref(*inputs)
            actual, t1 = target(*inputs)
            assert expected == actual, (i, bank)
            row = totals.setdefault(
                bank,
                dict(
                    bank=bank,
                    panels=0,
                    matched_bytes=0,
                    before_cycles=0,
                    after_cycles=0,
                    sha256=digest,
                ),
            )
            row["panels"] += 1
            row["matched_bytes"] += 4096
            row["before_cycles"] += t0
            row["after_cycles"] += t1
    assert len(coverage) == 4096
    with path.with_name("pack-check.csv").open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=totals[2], lineterminator="\n")
        w.writeheader()
        w.writerows(totals.values())
    print(
        "Packer parity",
        sum(t["panels"] for t in totals.values()),
        "panels,",
        len(coverage),
        "band pairs",
    )


if __name__ == "__main__":
    import argparse
    import bench102

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("rom", type=Path, nargs="?", default=bench102.OUT / "both.gbc")
    verify(parser.parse_args().rom)
