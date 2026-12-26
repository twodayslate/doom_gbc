"""Run the cached-cell, ray, WRAM, control and display checks on an edge ROM.

Use the surfaces/run.sh environment plus the edges directory. With no
argument this checks build/shared-v90/edges/both.gbc. Reports go beside
the selected cartridge. No writer opcode determines the verification path.
"""

from collections import Counter
from hashlib import sha256
from pathlib import Path
import sys
from unittest.mock import patch

import numpy as np

import check91
from command_history import symbols_for
from compile_relay import PAGE, checksum
from load91 import CALLER, ENTRY, OFFSET, SIZE
from precompute import BASE
from shared import SLOTS

PREVIOUS = check91.build91.OUT / "both.gbc"
PIN = "aafe42c25d2d169efe8d0ac902d6313f7b39e6297014ec95f04d5df1092f88d8"
DEFAULT = PREVIOUS.parent.parent / "edges/both.gbc"
WRITER = (236 - 1) * PAGE + 0x7408


def check_layout(rom):
    ref = PREVIOUS.read_bytes()
    assert sha256(ref).hexdigest() == PIN
    assert len(rom) == len(ref) == 512 * PAGE
    assert checksum(bytearray(rom)) == rom
    # The cartridge header, command producer and FIFO/HDMA guard live in
    # fixed ROM. Only the global checksum field must change with the art.
    assert rom[:334] == ref[:334] and rom[336:PAGE] == ref[336:PAGE]
    assert rom[CALLER : CALLER + len(ENTRY)] == ENTRY
    assert rom[WRITER : WRITER + 8] == ref[WRITER : WRITER + 8]
    # The paired reader and its dense index, map, depth and clip payloads
    # occupy the upper banks. The guarded entry and hit path live below.
    dispatch = (234 - 1) * PAGE + 0x4150
    assert rom[dispatch : dispatch + 0x30] == ref[dispatch : dispatch + 0x30]
    for lo, hi in (
        (20, 25),  # Grid directory, projection lookup and phase tables
        (25, 111),  # Sector streams
        (238, 239),  # Input and mode selection
        (244, 245),  # Video presentation
        (255, 512),  # Reader, index and paired backgrounds
    ):
        assert rom[lo * PAGE : hi * PAGE] == ref[lo * PAGE : hi * PAGE], (lo, hi)


def watch(rom, counters, mission, gb, errors, display):
    """Check the writer at its caller and both display paths after LCDC changes."""
    m = gb.memory
    pending = []
    allowed = np.zeros(4096, bool)
    allowed[:1024].reshape(2, 16, 32)[:, :14, :20] = True
    allowed[0x47C] = True  # Shade
    # The writer only reads marker data. Keep all the kernel scratch guarded.
    # Permit only the resident atlas, never HUD ink 3 on the blue ramp.
    tiles = rom[498 * PAGE : 498 * PAGE + 3840] + rom[OFFSET : OFFSET + SIZE]
    inks = np.frombuffer(tiles, "u1").reshape(-1, 8, 2)
    safe = np.zeros((16, 256), bool)
    blue = np.zeros_like(safe)
    ids = [*SLOTS, *[(8, t) for t in range(227, 256)]]
    for (bank, tile), planes in zip(ids, inks, strict=True):
        safe[bank, tile] = True
        blue[bank, tile] = not (planes[:, 0] & planes[:, 1]).any()

    def page():
        bank = m[0xFF70] & 7
        assert bank in (2, 3) and bank == m[0xC289] and m[0xC2FF] == 9
        return bank, np.asarray(m[0xD000:0xE000], dtype="u1")

    def enter():
        assert not pending
        pending.append(page())

    def leave():
        original, before = pending.pop()
        bank, after = page()
        assert bank == original
        bad = np.flatnonzero((before != after) & ~allowed)
        assert not bad.size, (mission, bank, hex(0xD000 + int(bad[0])))
        tile, attr = after[:1024].reshape(2, 16, 32)[:, :14, :20]
        valid = safe[attr & 8, tile] & ((attr & 0x90) == 0) & ~np.isin(attr & 7, [4, 7])
        valid &= ((attr & 7) != 3) | blue[attr & 8, tile]
        if not valid.all():
            y, x = np.argwhere(~valid)[0]
            raise AssertionError((mission, bank, x, y, tile[y, x], attr[y, x]))
        counters[mission][bank] += 1
        counters[mission]["guarded_bytes"] += int((~allowed).sum())

    staged = None

    def stage():
        nonlocal staged
        p = m[0xC28A] or m[0xC289]
        assert p in (2, 3)
        staged = [bytes(m[p, addr : addr + 448]) for addr in (0xD000, 0xD200)]

    def commit(site):
        nonlocal staged
        assert staged is not None
        addr = 0x9C00 if m[0xFF40] & 8 else 0x9800
        for bank, expected in enumerate(staged):
            assert bytes(m[bank, addr : addr + 448]) == expected, (mission, site, bank)
        staged = None
        display[mission][site] += 1

    def capture(callback):
        # PyBoy may suppress exceptions from native callbacks.
        if not errors:
            try:
                callback()
            except Exception as exc:
                errors.append(exc)

    gb.hook_register(236, 0x7408, capture, enter)
    gb.hook_register(236, 0x7410, capture, leave)
    sym = symbols_for(BASE)
    start, end = sym["_video_present"], sym["_video_hud"]
    offset = ((start >> 16) - 1) * PAGE + (start & 65535)
    block = rom[offset : offset + end - start]
    sites = [
        start + i + 2 for i in range(len(block)) if block[i : i + 2] == b"\xe0\x40"
    ]
    gb.hook_register(*divmod(start, 65536), capture, stage)
    for pc, site in zip(sites, ("vblank", "hblank"), strict=True):
        gb.hook_register(*divmod(pc, 65536), capture, lambda s=site: commit(s))


def run(path):
    if not __debug__:
        raise RuntimeError("Checks require assertions")
    data = path.read_bytes()
    check_layout(data)
    display = {n: Counter() for n in range(1, 10)}

    def observe(*args):
        watch(*args, display)

    with (
        patch.object(check91, "watch", observe),
        patch.object(check91.build91, "OUT", path.parent),
    ):
        check91.run(path)
    assert data == path.read_bytes()
    rows = []
    for mission, counts in display.items():
        maps = sum(counts.values())
        assert maps > 0, mission
        rows.append(
            dict(
                mission=mission,
                vblank=counts["vblank"],
                hblank=counts["hblank"],
                maps=maps,
                verified_bytes=maps * 896,
                sha256=sha256(data).hexdigest(),
            )
        )
    prefix = "" if path.stem == "both" else path.stem + "-"
    with patch.object(check91.report, "OUT", path.parent):
        check91.report.save(prefix + "check-display", rows)
    print("verified display maps", sum(r["maps"] for r in rows))


if __name__ == "__main__":
    run(Path(sys.argv[1]) if len(sys.argv) > 1 else DEFAULT)
