"""Reassign legacy wall data to the grid while keeping all nine missions.

Shared Tiles, Textured Play and Fast Play all set RAPID_GRID. In view_cache.c
prepare_view skips the legacy surface tables, and draw_performance returns
after render_source_bsp. Neither the texture blocks (surface_map*.c) nor the
old per-level correction tables (perf_corrections) are used in this path.
"""

from hashlib import sha256
import io
import math
from pathlib import Path
import struct
import sys
from unittest.mock import patch

from command_history import symbols_for
import linker

BANKS = [*range(20, 56), *range(57, 87), *range(88, 117), 118]
MODES = (9, 7, 5)
PAGE = 0x4000
GAME = (238 - 1) * PAGE


def lock(rom: bytearray):
    """Check every reservation before mutation. Caller updates the final checksum."""
    if not __debug__:
        raise RuntimeError("Enable assertions for the grid linker")
    base = linker.BASE.read_bytes()
    linker.verify_base(base)
    symbols = symbols_for(linker.BASE)
    assert len(rom) == len(base)
    assert symbols["_start_level"] == 0xEE6AB6
    assert symbols["_game_tick"] == 0xEE6CF5

    # Bank 2 contains pack166. Keep it and all mixed data banks untouched.
    packs = [p for p in range(235, 138, -1) if p != 166]
    owners = {b: set() for b in BANKS}
    for name, address in symbols.items():
        b = address >> 16
        if b in owners:
            owners[b].add(name)
    assert len(owners) == 96
    for bank, index in zip(BANKS, packs, strict=True):
        key = f"_pack{index}"
        assert symbols[key] == (bank << 16) + PAGE
        assert owners[bank] == {key, "___func" + key, f"s__CODE_{bank}"}
        page = slice(bank * PAGE, (bank + 1) * PAGE)
        assert rom[page] == base[page], ("overlap", bank)
    # Screen every live collision block. External pointers use bit 15 to
    # select the upper half of MBC5, independently of the low bank byte.
    addr = symbols["_levels"]
    levels = (addr >> 16) * PAGE + (addr & (PAGE - 1))
    for mission in range(9):
        for block in range(32):
            pos = levels + 130 * mission + 34 + 3 * block
            low, ptr = struct.unpack_from("<BH", rom, pos)
            assert low + 256 * (ptr >> 15) not in owners

    # view_mode starts at 9. Change the 7 -> 0 assignment to jump to the
    # existing 5 assignment. Both title B and map A use this same routine.
    def check(pc, signature):
        data = bytes.fromhex(signature)
        assert rom[GAME + pc : GAME + pc + len(data)] == data, hex(pc)

    check(0x7477, "21 ff c2 36 09")
    check(0x6A6E, "21 ff c2 36 05 18 39")
    check(0x6A91, "fa ff c2 d6 07 20 06 af ea ff c2")
    for shortcut in (0x6D5E, 0x6E1E):
        check(shortcut, "21 ff c2 36 02")
    rom[GAME + 0x6A98 : GAME + 0x6A9A] = bytes([0x18, (0x6A6E - 0x6A9A) & 255])
    # Simultaneous B + Start/A on title and mission selection.
    for shortcut in (0x6D5E, 0x6E1E):
        rom[GAME + shortcut + 4] = MODES[0]
    for bank in BANKS:
        rom[bank * PAGE : (bank + 1) * PAGE] = b"\xff" * PAGE


def controls(data):
    import check_link
    from pyboy import PyBoy

    with patch.object(check_link, "TITLE_CYCLE", MODES):
        assert check_link.check_modes(data)["mode_changes"] == len(MODES)

    for menu in (False, True):
        gb = PyBoy(io.BytesIO(data), window="null", sound_emulated=True, cgb=True)
        gb.set_emulation_speed(0)
        try:
            gb.tick(240, True)
            m = gb.memory
            assert m[0xC2FF] == MODES[0]
            for mode in (7, 5, 9, 7):
                gb.button("b", delay=9)
                gb.tick(51, True)
                assert m[0xC2FF] == mode
            if menu:
                gb.button("select", delay=9)
                gb.tick(60, True)
            gb.button("b", delay=9)
            gb.button("a" if menu else "start", delay=9)
            gb.tick(249, True)
            assert m[0xC1A4] == 1 and m[0xC2FF] == MODES[0]
        finally:
            gb.stop(save=False)
    print(
        "Title B, map A and both launch shortcuts passed",
        sha256(data).hexdigest(),
        flush=True,
    )


def validate():
    from check_link import Camera, Mission, Wad, WAD, encounter
    from compile_relay import checksum
    from precompute import OUT

    source = (OUT.parent / "single/single.gbc").read_bytes()
    image = bytearray(source)
    lock(image)
    test = checksum(image)
    controls(test)
    wad = Wad(WAD)
    for mission in range(1, 10):
        level = Mission(source, wad, mission)
        actor, _, x, y, _ = encounter(level)
        tx, ty = level.actors[actor][:2]
        yaw = round(math.atan2(ty - y, tx - x) * 256 / math.tau) % 256
        for mode in MODES:
            digests = []
            for rom in (source, test):
                camera = Camera(
                    rom, level, mission, sound=True, readiness_refreshes=900
                )
                gb = camera.gb
                try:
                    camera.view(x, y, yaw, mode)
                    gb.button_press("right")
                    gb.button_press("a")
                    stream = sha256()
                    for _ in range(120):
                        gb.tick(1, True)
                        stream.update(gb.screen.ndarray.tobytes())
                    assert gb.memory[0xC2FF] == mode and gb.memory[0xC1A4] == 1
                    digests.append(stream.digest())
                finally:
                    gb.stop(save=False)
            assert digests[0] == digests[1], ("bank dependency", mission, mode)
        print(
            "All three settings match before and after clearing banks, mission",
            mission,
            flush=True,
        )


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Enable assertions for validation")
    validate()
    for path in sys.argv[1:]:
        controls(Path(path).read_bytes())
