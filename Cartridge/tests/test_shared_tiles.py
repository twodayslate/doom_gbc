"""Check live projected materials, native atlas and sprite restoration in PyBoy."""

import argparse
import io
import re
import sys
from pathlib import Path

import numpy as np
from pyboy import PyBoy

from command_history import symbols_for
from record_gameplay import ROUTE
from view_modes import SHARED

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "experiments/tile-lab"))
from native import hazard_sources, packed_lookup  # noqa: E402
from shared import NATIVE_COLORS, SLOTS, verify_tiles  # noqa: E402


def blob(name):
    source = (ROOT / "plugins/phobos/engine/include" / (name + ".inc")).read_text()
    return bytes(
        map(int, re.findall(r"\d+", source.split(name + "[]={")[1].split("};")[0]))
    )


def check(rom):
    data = rom.read_bytes()
    atlas = blob("shared_atlas")
    assert len(atlas) == 3880 and data[498 * 16384 : 498 * 16384 + 3880] == atlas
    patterns = np.frombuffer(atlas[:3840], "u1").reshape(240, 16)
    table = blob("shared_cells")
    compact = blob("shared_pairs")
    packed = compact in data
    if packed:
        assert len(compact) == 17 * 256 and data.index(compact) % 256 == 0
    else:
        assert table in data
    lookup = np.frombuffer(table, "u1").reshape(2, 12, 256)
    assert packed_lookup(lookup).tobytes() == compact
    banks, ids = np.array(SLOTS).T
    slots = np.full((2, 256), -1)
    slots[banks >> 3, ids] = np.arange(240)
    assert len(set(SLOTS)) == 240 and (0, 5) not in SLOTS
    assert np.all(slots[(lookup[1] & 8) >> 3, lookup[0]] >= 0)
    keys, expected = hazard_sources(patterns)
    np.testing.assert_array_equal(lookup.reshape(2, -1)[:, keys], expected)
    np.testing.assert_array_equal(
        np.flatnonzero((lookup[1].ravel() & 7) == 6), np.sort(keys)
    )
    assert np.isin(lookup[1] & 7, [*NATIVE_COLORS, 6]).all()

    gb = PyBoy(io.BytesIO(data), window="null", sound_emulated=True, cgb=True)
    gb.set_emulation_speed(0)
    r = gb.memory
    symbols = symbols_for(rom)
    pending = []
    verified = []
    failures = []

    staged = []

    def stage_retirement(_):
        # Reproduce the original replay's lost tiles deterministically.
        # On the first swap, simulate every bank-zero atlas slot being
        # released by the outgoing foreground. No changes persist to disk.
        if staged or failures:
            return
        try:
            assert not r[0xC2DD] and not any(r[7, 0xDE00:0xDFFF])
            for bank, i in SLOTS:
                if bank:
                    continue
                addr = 0x8800 + (i + 128) % 256 * 16
                r[0, addr : addr + 16] = [55] * 16
                r[7, 0xDE00 + i] = 1
                staged.append(i)
            r[3, 0xB2CA:0xB2CE] = [0, 1, 0, 0]  # visible limit 256, queued 0
            r[0xC2DD] = 1  # G.bg_pending
        except Exception as exc:
            failures.append(exc)

    def observe(after):
        if failures:
            return
        try:
            frame = np.array(
                [r[base : base + 448] for base in (0xD000, 0xD200)], "u1"
            ).reshape(2, 14, 32)[:, :, :20]
            if not after:
                if not verified:
                    verify_tiles(r, patterns)
                a, b = frame
                if packed:
                    # Reconstruct the previous separate deck pass, then
                    # apply the complete, uncompressed reference lookup.
                    # Protect water, contour cells and the six middle rows.
                    deck = np.zeros_like(a)
                    outer = [0, 1, 2, 3, 10, 11, 12, 13]
                    deck[outer] = np.array(r[0xDE60:0xDF00]).reshape(8, 20)
                    fill = (a == 148) | ((a >= 153) & (a <= 206)) | (a >= 233)
                    fill[4:10] = False
                    assert set((b[fill] & 7).tolist()) <= {1, 5}
                    assert np.all((deck[fill] & 31) < 29)
                    a[fill] = 227 + (deck[fill] & 31)
                    b[fill] = (b[fill] & 7) | 8 | (deck[fill] & 96)
                pages = b & 15
                assert (pages % 8 <= 5).all()
                result = lookup[:, pages - 2 * (pages >= 8), a]
                result[1] ^= b & 96
                pending.append(result)
            else:
                # This route doesn't touch a switch. All 280 background cells
                # must match, including tiles that cross the WRAM page break.
                np.testing.assert_array_equal(frame, pending.pop())
                verified.append(True)
        except Exception as exc:
            failures.append(exc)

    try:
        for key, after in [
            ("_draw_shared_tiles", False),
            ("_project_masked_faces", True),
        ]:
            gb.hook_register(*divmod(symbols[key], 65536), observe, after)
        gb.hook_register(
            *divmod(symbols["_video_present"], 65536), stage_retirement, None
        )
        gb.tick(240, True)
        assert r[0xC2FF] == SHARED
        gb.button("start", delay=9)
        gb.tick(250, True)
        assert r[0xC1A4] == 1 and r[0xC2FF] == SHARED
        if failures:
            raise failures[0]
        assert len(staged) == np.count_nonzero(banks == 0)
        assert not r[0xC2DD] and not any(r[7, 0xDE00:0xDF00])
        verify_tiles(r, patterns)
        previous = 0
        held = set()
        swaps = checks = 0
        restored = len(staged)
        borrowed = np.zeros(256, bool)
        for buttons, ticks in ROUTE + [("right", 55), ("up", 26), ("", 55)]:
            keys = set(buttons.split("+")) if buttons else set()
            for key in sorted(held - keys):
                gb.button_release(key)
            for key in sorted(keys - held):
                gb.button_press(key)
            held = keys
            for _ in range(ticks):
                gb.tick(1, True)
                if failures:
                    raise failures[0]
                page = 0x9C00 if r[0xFF40] & 8 else 0x9800
                if previous == page:
                    continue
                previous = page
                swaps += 1
                loans = r[7, 0xDE00:0xDFFF] + [r[7, 0xDFFF]]
                current = np.array(loans).reshape(2, 256).any(axis=0)
                restored += np.count_nonzero((~current) & borrowed & (slots[0] >= 0))
                borrowed = current
                for bank in (0, 1):
                    use = (banks >> 3) == bank
                    if not bank:
                        use &= ~current[ids]
                    vram = np.array(r[bank, 0x8800:0x9800], "u1").reshape(256, 16)
                    np.testing.assert_array_equal(
                        vram[(ids[use] + 128) % 256],
                        patterns[use],
                        err_msg=f"swap {swaps}, bank {bank}",
                    )
                    checks += use.sum()
        assert len(verified) > 60 and swaps > 80 and restored > 0, (
            len(verified),
            swaps,
            restored,
        )
        print(
            f"{len(verified)} maps, {swaps} swaps, {checks} unleased patterns, {restored} restored slots"
        )
    finally:
        gb.stop(save=False)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--rom", required=True, type=Path)
    check(parser.parse_args().rom)
