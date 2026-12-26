"""Check live shared tile writes against the full two-plane lookup on all maps.

Run from Cartridge with the same PYTHONPATH as verify_motion.py. The hooks
bracket only the writer, so later switch and actor overlays cannot affect the
comparison. The reference reads the original deck codes and shared_cells.inc.
"""

import math
import sys
from pathlib import Path

import numpy as np

from command_history import symbols_for
from measure90 import VIEW_SHARED, WAD
from native import read
from shade import OUT, save
from test_episode_consistency import Camera, Mission, Wad, encounter


def writer_hooks(rom, data):
    bank, entry = divmod(symbols_for(rom)["_draw_shared_tiles"], 65536)
    offset = (bank - 1) * 16384 + entry
    # Both the top and bottom strips reach LD A,E / OR A / RET Z / CP $B0 /
    # JP NZ. Only E=$00 (deck exhausted after INC E) returns to the caller.
    marker = bytes.fromhex("7b b7 c8 fe b0 c2")
    code = data[offset : (bank + 1) * 16384]
    assert code.count(marker) == 1, "writer exit missing or ambiguous"
    return bank, entry, entry + code.index(marker) + 2


def reference(frame, memory, lookup):
    tiles, attrs = frame.copy()
    # Reconstruct the separate projected deck pass, then apply the complete
    # table. Neither the packed table nor its index arithmetic is used.
    deck = np.zeros_like(tiles)
    deck[[0, 1, 2, 3, 10, 11, 12, 13]] = np.array(memory[0xDE60:0xDF00]).reshape(8, 20)
    fill = (tiles == 148) | ((tiles >= 153) & (tiles <= 206)) | (tiles >= 233)
    fill[4:10] = False
    assert set((attrs[fill] & 7).tolist()) <= {1, 5}
    codes = deck[fill]
    assert np.all((codes & 31) < 29) and np.all(codes < 128)
    tiles[fill] = 227 + (codes & 31)
    attrs[fill] = (attrs[fill] & 7) | 8 | (codes & 96)
    pages = attrs & 15
    assert np.all(pages % 8 <= 5)
    expected = lookup[:, pages - 2 * (pages >= 8), tiles]
    expected[1] ^= attrs & 96
    return expected, codes.size


def mission(data, wad, number, hooks, lookup):
    level = Mission(data, wad, number)
    actor, _, x, y, _ = encounter(level)
    tx, ty = level.actors[actor][:2]
    yaw = round(math.atan2(ty - y, tx - x) * 256 / math.tau) % 256
    camera = Camera(data, level, number, sound=True, readiness_refreshes=900)
    gb = camera.gb
    pending = []
    failures = []
    draws = deck_pairs = flipped_pairs = 0

    def watch(begin):
        nonlocal draws, deck_pairs, flipped_pairs
        if failures or (not begin and gb.register_file.E):
            return
        try:
            m = gb.memory
            planes = np.array(
                [m[base : base + 448] for base in (0xD000, 0xD200)], "u1"
            ).reshape(2, 14, 32)
            frame, padding = planes[:, :, :20], planes[:, :, 20:]
            if begin:
                assert not pending, "missing writer return"
                expected, count = reference(frame, m, lookup)
                pending.append((expected, padding, count))
            else:
                assert gb.register_file.D == 0xDE
                expected, untouched, count = pending.pop()
                context = f"mission {number}, draw {draws + 1}"
                np.testing.assert_array_equal(frame, expected, err_msg=context)
                np.testing.assert_array_equal(padding, untouched, err_msg=context)
                draws += 1
                deck_pairs += count
                flipped_pairs += int(np.count_nonzero(frame[1] & 96))
        except Exception as exc:
            failures.append(exc)

    try:
        bank, entry, exit_pc = hooks
        gb.hook_register(bank, entry, watch, True)
        gb.hook_register(bank, exit_pc, watch, False)
        camera.view(x, y, yaw, VIEW_SHARED)
        gb.button_press("right")
        gb.tick(300, True)
        gb.button_press("up")
        gb.tick(60, True)
        # The last LCD refresh can end between the writer hooks. Allow
        # one refresh to verify its return, still failing on re-entry.
        if pending:
            gb.tick(1, True)
        if failures:
            raise failures[0]
        assert draws and not pending, (number, draws, len(pending))
    finally:
        gb.stop(save=False)
    return dict(
        mission=number,
        draws=draws,
        matched_pairs=draws * 280,
        deck_pairs=deck_pairs,
        flipped_pairs=flipped_pairs,
    )


def check(rom, save=save):
    data = rom.read_bytes()
    hooks = writer_hooks(rom, data)
    lookup = read("shared_cells.inc", "shared_cells").reshape(2, 12, 256)
    wad = Wad(WAD)
    rows = [mission(data, wad, i, hooks, lookup) for i in range(1, 10)]
    save("writer", rows)
    print({key: sum(r[key] for r in rows) for key in rows[0] if key != "mission"})


if __name__ == "__main__":
    check(Path(sys.argv[1]) if len(sys.argv) > 1 else OUT / "lanes.gbc")
