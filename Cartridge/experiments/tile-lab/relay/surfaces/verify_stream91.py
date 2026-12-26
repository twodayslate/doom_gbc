"""Verify streamed pattern leases from submission through both LCDC commit sites.

Run with the surface benchmark PYTHONPATH and one or more stream ROM paths.
These observation runs are separate from frame rate measurements.
"""

from collections import Counter
from hashlib import sha256
import math
from pathlib import Path
import sys

from check_grid90 import GRID_HIT, encounter
from command_history import symbols_for
from measure90 import camera, measure, shots, VIEW_SHARED
from precompute import BASE
import linker
import fifo91

MASKS = (116 - 1) * 0x4000 + 0x5400
ATTRS = (118 - 1) * 0x4000 + 0x47C0
IDS = {
    page: [start + i + 16 * (i >= 4) for i in range(8)]
    for page, start in ((2, 152), (3, 192))
}
RESERVED = set(IDS[2] + IDS[3])


def check(rom, *, reproduce=False):
    streaming = rom[118 * 0x4000] == 0xCD
    assert (rom[fifo91.STORE : fifo91.STORE + 5] == fifo91.CALL) == (not reproduce)
    c = camera(rom)
    gb = c.gb
    m = gb.memory
    stats = Counter(
        dict(
            commands=0,
            overlap=0,
            bad_maps=0,
            bad_cells=0,
            streamed=0,
            page2_tiles=0,
            page3_tiles=0,
            background_cells=0,
            encounter_cells=0,
            firing_cells=0,
        )
    )

    def command(_):
        stats["commands"] += 1
        if not (m[0xFF55] & 128):
            stats["overlap"] += 1
            assert m[0xFF70] & 7 == 5

    keys_seen = set()
    dispatch = []
    pending = None
    errors = []
    phase = "background"

    def stage(_):
        nonlocal pending
        page = m[0xC28A] or m[0xC289]
        count = m[page, 0xD5EF]
        assert page in IDS and count <= 8, (page, count)
        active = IDS[page][:count]
        masks, attrs = {}, {}
        if count or (streaming and dispatch[-1:] == ["grid"]):
            assert count == m[page, 0xD6B1]
            table = bytearray(64)
            for i, tile in enumerate(active):
                key = m[page, 0xD6B2 + i] - 0xC0
                assert 0 <= key < 64 and not table[key], (page, i, key)
                table[key] = tile
                keys_seen.add(key)
                start = MASKS + 16 * key
                masks[tile] = rom[start : start + 16]
                attrs[tile] = rom[ATTRS + key]
                source = 0xD400 + i * 16
                assert bytes(m[page, source : source + 16]) == masks[tile], (
                    "WRAM",
                    page,
                    i,
                    key,
                )
            assert bytes(m[page, 0xD6C0:0xD700]) == table, ("lookup", page)
        dispatch.clear()
        planes = [bytes(m[page, p : p + 448]) for p in (0xD000, 0xD200)]
        pending = page, masks, attrs, planes

    def publish(site):
        nonlocal pending
        page, masks, attrs, planes = pending
        pending = None
        lcd = m[0xFF40]
        assert lcd in (0x87, 0x8F)
        address = 0x9C00 if lcd & 8 else 0x9800
        for bank, expected in enumerate(planes):
            actual = bytes(m[bank, address : address + 448])
            if actual != expected:
                indices = [
                    j
                    for j, (a, b) in enumerate(zip(expected, actual, strict=True))
                    if a != b
                ]
                stats["bad_maps"] += 1
                stats["bad_cells"] += len(indices)
                assert (
                    reproduce and site == "hblank" and bank == 0 and phase == "firing"
                ), ("map", site, page, bank, indices)
                assert indices == list(range(256, 276)) and not any(actual[256:276])
        for tile, expected in masks.items():
            pos = 0x8000 + tile * 16
            assert bytes(m[1, pos : pos + 16]) == expected, ("VRAM", page, tile)
        for pos, (tile, attr) in enumerate(zip(*planes, strict=True)):
            if pos % 32 < 20 and attr & 8 and tile in RESERVED:
                assert attrs.get(tile) == attr, ("cell", page, pos, tile, attr, attrs)
                stats[phase + "_cells"] += 1
        stats[site] += 1
        stats[site + "_streamed"] += bool(masks)
        stats["page" + str(page) + "_tiles"] += len(masks)
        stats["streamed"] += bool(masks)
        stats["max_slots"] = max(stats["max_slots"], len(masks))

    def hook(addr, action, arg):
        # Propagate assertion failures outside PyBoy's native callback.
        def watch(value):
            if not errors:
                try:
                    action(value)
                except Exception as exc:
                    errors.append(exc)

        gb.hook_register(*divmod(addr, 65536), watch, arg)

    try:
        sym = symbols_for(BASE)
        begin, end = sym["_video_present"], sym["_video_hud"]
        pos = ((begin >> 16) - 1) * 0x4000 + (begin & 65535)
        code = rom[pos : pos + end - begin]
        commits = [
            begin + i + 2 for i in range(len(code)) if code[i : i + 2] == b"\xe0\x40"
        ]
        assert len(commits) == 2
        hook(begin, stage, None)
        hook(fifo91.STORE + 7, command, None)
        for pc, site in zip(commits, ("vblank", "hblank"), strict=True):
            hook(pc, publish, site)
        gb.hook_register(*GRID_HIT, dispatch.append, "grid")
        gb.hook_register(*linker.HIT, dispatch.append, "primary")
        for i, s in enumerate([s for s in shots()[0] if s.background][:7]):
            x, y, yaw = s.camera[:3]
            # Use the same seven natural grid offsets as the width experiment.
            x, y = x - c.m.ox + 4 * (i != 1), c.m.oy - y + 4 * (i == 1)
            c.view(x, y, yaw, VIEW_SHARED, hidden=range(c.m.objects), opened=s.opened)
            gb.tick(6, True)
            if errors:
                raise errors[0]
        actor, _, x, y, _ = encounter(c.m)
        tx, ty = c.m.actors[actor][:2]
        yaw = round(math.atan2(ty - y, tx - x) * 128 / math.pi) % 256
        for pose, keys in [
            ((x, y, yaw), ["a"]),
            ((x, y, yaw), ["left", "a"]),
            ((1859, 1616, 192), ["right", "a"]),
            ((2264, 496, 0), ["right", "a"]),
            ((3828, 1278, 28), ["right", "a"]),
            ((2935, 518, 220), ["right", "a"]),
        ]:
            phase = "encounter"
            c.view(*pose, VIEW_SHARED)
            phase = "firing"
            result = measure(gb, keys, 180)
            if errors:
                raise errors[0]
            assert (
                result["shots"] and result["end_mode"] == 1 and not result["overflow"]
            )
            stats["shots"] += result["shots"]
    finally:
        gb.stop(save=False)
    assert stats["commands"] and stats["shots"]
    if reproduce:
        assert stats["overlap"] and stats["bad_maps"] == 1
    if streaming:
        assert stats["background_cells"] and stats["firing_cells"], stats
        assert stats["page2_tiles"] and stats["page3_tiles"], stats
    else:
        assert not stats["streamed"]
    return dict(sha256=sha256(rom).hexdigest(), keys=len(keys_seen), **stats)


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Verification requires assertions")
    for name in sys.argv[1:] or ["build/shared-v90/surfaces/stream4.gbc"]:
        print(name, check(Path(name).read_bytes()), flush=True)
