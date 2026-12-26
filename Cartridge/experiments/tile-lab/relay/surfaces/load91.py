"""Install additional signed BG tiles at Shared Tiles initialization.

Slots 227..255 are the projected deck in mode 7. In mode 9 the shared
writer instead draws the deck from the atlas. Bank 1 tile 226 remains the
relocated panel inset. The new patterns are installed with the LCD off on
each entry to mode 9 and never transferred during frame presentation.
"""

from hashlib import sha256
import io
from pathlib import Path

from compile_relay import checksum

PAGE = 0x4000
BANK = 116
SOURCE = 0x5000
DEST = 0x8E30
COUNT = 29
SIZE = 16 * COUNT
OFFSET = (BANK - 1) * PAGE + SOURCE
CALLER = (236 - 1) * PAGE + 0x5FF1
# ld e,255 / ld hl,$56c5 / call $3ea7. Keep the original loader intact.
ORIGINAL = bytes.fromhex("1e ff 21 c5 56 cd a7 3e")
# Shared Tiles is the only case that executes this call. Leave other
# modes to restore their own patterns on the next video_game setup.
ENTRY = bytes([0x1E, BANK, 0x21, 0, 0x40])


def loader():
    # Ordinary interruptible copies keep the audio timer running. Each
    # iteration copies one 16-byte 2bpp pattern, with 16-bit carry in DE.
    code = ORIGINAL + bytes.fromhex("3e 01 e0 4f")  # VBK = 1
    code += b"\x21" + SOURCE.to_bytes(2, "little")  # HL = source
    code += b"\x11" + DEST.to_bytes(2, "little")  # DE = destination
    code += bytes([6, COUNT])  # B = patterns remaining
    loop = bytes.fromhex("2a 12 13") * 16  # ld a,[hli] / ld [de],a / inc de
    code += loop + bytes([5, 0x20, (-len(loop) - 3) & 255])  # dec b / jr nz
    return code + bytes.fromhex("af e0 4f c9")  # VBK = 0 / ret


def apply(rom: bytes, tiles: bytes) -> bytes:
    """Use only 116:$4000 for the thunk and 116:$5000..$51cf for art."""
    if len(tiles) != SIZE:
        raise ValueError(f"Expected exactly {SIZE} bytes of 2bpp patterns")
    if len(rom) != PAGE * 512 or rom[CALLER : CALLER + len(ORIGINAL)] != ORIGINAL:
        raise ValueError("Unexpected load_fast_details call site")
    result = bytearray(rom)
    for start, data in ((BANK * PAGE, loader()), (OFFSET, tiles)):
        end = start + len(data)
        if result[start:end] != bytes([255]) * len(data):
            raise ValueError(f"Atlas extension overlaps ROM at {start:#x}")
        result[start:end] = data
    result[CALLER : CALLER + len(ENTRY)] = ENTRY
    return checksum(result)


def check(rom: bytes):
    """Check initialization, replacement and re-entry with actual controls."""
    from pyboy import PyBoy

    expected = rom[OFFSET : OFFSET + SIZE]
    assert rom[CALLER : CALLER + len(ENTRY)] == ENTRY
    gb = PyBoy(io.BytesIO(rom), window="null", sound_emulated=True, cgb=True)
    gb.set_emulation_speed(0)
    m = gb.memory
    calls = []
    values = {}

    def enter(_):
        calls.append((m[0xC2FF], m[0xFF40] & 128))

    def tap(*buttons, frames=42):
        for button in buttons:
            gb.button(button, delay=9)
        gb.tick(frames, True)

    try:
        gb.hook_register(BANK, PAGE, enter, None)
        gb.tick(240, True)
        tap("start", frames=249)
        # Cycle the quality on the map and once go directly from mode 7
        # back to 9 by pressing A twice before confirming.
        for index, mode in enumerate((9, 7, 5, 9, 7, 9)):
            if index:
                tap("start", frames=90)
                assert m[0xC1A4] == 2
                tap("a")
                if index == 5:
                    tap("a")
                assert m[0xC2FF] == mode
                tap("start", frames=240)
            assert m[0xC1A4] == 1 and m[0xC2FF] == mode and m[0xFF40] & 128
            current = bytes(m[1, DEST : DEST + SIZE])
            assert (current == expected) == (mode == 9), (index, mode)
            assert values.setdefault(mode, current) == current
        assert calls == [(9, 0)] * 3, calls
    finally:
        gb.stop(save=False)
    return dict(autoloads=len(calls), bytes=SIZE, sha256=sha256(rom).hexdigest())


def check_missions(rom: bytes):
    """Guard all 29 slots during turning and firing on each map."""
    from math import atan2, pi

    from check_grid90 import Camera, Mission, Wad, WAD, encounter, VIEW_SHARED

    expected = rom[OFFSET : OFFSET + SIZE]
    wad = Wad(WAD)
    frames = 0
    for n in range(1, 10):
        level = Mission(rom, wad, n)
        actor, _, x, y, _ = encounter(level)
        tx, ty = level.actors[actor][:2]
        yaw = round(atan2(ty - y, tx - x) * 128 / pi) % 256
        c = Camera(rom, level, n, sound=True, readiness_refreshes=900)
        g = c.gb
        try:
            c.view(x, y, yaw, VIEW_SHARED)
            m = g.memory
            g.button_press("a")
            g.button_press("right")
            for i in range(180):
                g.tick(1, False)
                assert m[0xC2FF] == VIEW_SHARED
                assert bytes(m[1, DEST : DEST + SIZE]) == expected, (n, i)
                frames += 1
        finally:
            g.stop(save=False)
    return dict(missions=9, refreshes=frames)


if __name__ == "__main__":
    import sys

    if len(sys.argv) == 2:
        test = Path(sys.argv[1]).read_bytes()
    else:
        source = Path("build/shared-v90/columns/w20.gbc").read_bytes()
        test = apply(source, bytes((i * 43 + i // 256) & 255 for i in range(SIZE)))
    print(check(test), check_missions(test))
