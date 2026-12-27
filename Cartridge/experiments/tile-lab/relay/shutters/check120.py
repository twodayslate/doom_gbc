"""Exercise the linked cartridge including both paths and real controller use."""

from concurrent.futures import ProcessPoolExecutor
from hashlib import sha256
from unittest.mock import patch

from build120 import OUT, TARGET
import check119
from columns102 import save
import phase120
import primary119
import rails120
import relay119
import speed120


def fresh_pass(memory):
    # Every isolated native test gets a new destination buffer.
    # Invalidate the eleven entries as the raster entry point would.
    for i in range(11):
        memory[0xD448 + i * 5] = 255


def scheduling(rom):
    """Run the real redraw condition. Capture A and C before the continuation."""
    from io import BytesIO
    from itertools import product

    from pyboy import PyBoy
    from compile_relay import PAGE
    import verify95

    boot = verify95.BOOT.replace("ld a,118", "ld a,248").replace(
        "call $4000",
        # SP = FFFE at rest. Reserve a 16-byte frame and supply the
        # door mode at SP+16 as seen by the called code.
        "add sp,-16\n    ld a,[$c002]\n    ld [$fffc],a\n    call $7370\n    add sp,16",
    )
    with patch.object(verify95, "BOOT", boot):
        shim = verify95.shim()
    image = bytearray(rom)
    for lo, hi in ((0x100, 0x103), (0x150, 0x190)):
        image[lo:hi] = shim[lo:hi]
    end = 247 * PAGE + 0x738C
    assert image[end : end + 2] == bytes.fromhex("d6a0")
    image[end : end + 8] = bytes.fromhex("ea03c0 79 ea04c0 c9")
    gb = PyBoy(BytesIO(image), window="null", sound_emulated=False)
    rows = 0
    try:
        gb.set_emulation_speed(0)
        gb.tick(120, False)
        m = gb.memory
        assert m[0xC001] == 165
        for mission, view, mode, redraw in product(
            range(9), (2, 5, 7, 9), (0, 1, 2, 3, 4, 153, 160, 223), (0, 1, 2)
        ):
            m[0xC196] = mission
            m[0xC2FE:0xC300] = bytes((int(view == 2), view))
            m[0xC1A6] = redraw
            m[0xC002] = mode
            m[0xC000] = 1
            gb.tick(1, False)
            if m[0xC000]:
                gb.tick(1, False)
            assert not m[0xC000] and gb.register_file.SP == 0xFFFE
            assert m[0xC003] == m[0xC004] == mode
            active = view == 2 or (mission == 0 and view == 9)
            expected = 2 if not redraw and mode < 4 and active else redraw
            assert m[0xC1A6] == expected, (mission, view, mode, redraw)
            rows += 1
    finally:
        gb.stop(save=False)
    return dict(cases=rows, missions=9, views=4, modes=8, priorities=3)


def check(name):
    if name in ("native", "reuse", "schedule"):
        rom = TARGET.read_bytes()
        if name == "native":
            stats = relay119.verify(
                rom,
                stripe_slot=phase120.stripe_slot,
                select=rails120.select,
                setup=fresh_pass,
            )
        elif name == "schedule":
            stats = scheduling(rom)
        else:
            stats = speed120.verify(rom)
        save(OUT / f"check-{name}.csv", [dict(sha256=sha256(rom).hexdigest(), **stats)])
        print(name, stats, flush=True)
    else:
        with (
            patch.multiple(check119, TARGET=TARGET, OUT=OUT),
            patch.object(primary119, "OUT", OUT),
        ):
            check119.check(name)


if __name__ == "__main__":
    with ProcessPoolExecutor(3) as pool:
        list(
            pool.map(
                check,
                (
                    "primary",
                    "cycles",
                    "native",
                    "reuse",
                    "schedule",
                    "rays",
                    "split",
                    "missions",
                    "modes",
                    "projection",
                    "atlas",
                ),
            )
        )
