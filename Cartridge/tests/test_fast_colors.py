"""Check Fast Play's native palette and tile assignments against the compiled LUT."""

import argparse
import hashlib
import io
import json
import re
import struct
from pathlib import Path

import numpy as np
from pyboy import PyBoy
from record_gameplay import ROUTE
from test_episode_consistency import Camera, Mission, Wad
from test_source_bsp_render import CASES
from view_modes import SHARED, TITLE_CYCLE, select_title_view

ROOT = Path(__file__).resolve().parents[1]


def check_live_tiles(data, relief, projected=False):
    """Compare live background patterns at each display swap during the opening fight."""
    original = np.frombuffer(relief, np.uint8).reshape(-1, 16)
    slots = np.full(256, -1, dtype=int)
    if projected:
        slots[48:80] = np.arange(32)
        slots[96:128] = np.arange(32, 64)
    else:
        slots[128:] = np.arange(128)
    gb = PyBoy(io.BytesIO(data), window="null", sound_emulated=False, cgb=True)
    try:
        gb.set_emulation_speed(0)
        gb.tick(240, True)
        select_title_view(gb, 7 if projected else 5)
        gb.button("start", delay=9)
        gb.tick(249, True)
        assert gb.memory[0xC2FF] == (7 if projected else 5)
        previous = 0
        held = set()
        used = set()
        swaps = checks = 0
        for buttons, ticks in ROUTE + [("up", 39), ("", 47)]:
            keys = set(buttons.split("+")) if buttons else set()
            for key in sorted(held - keys):
                gb.button_release(key)
            for key in sorted(keys - held):
                gb.button_press(key)
            held = keys
            for _ in range(ticks):
                gb.tick(1, True)
                page = 0x9C00 if gb.memory[0xFF40] & 8 else 0x9800
                if previous == page:
                    continue
                previous = page
                swaps += 1
                tiles, attrs = np.array(
                    [gb.memory[b, page : page + 448] for b in (0, 1)]
                ).reshape(2, 14, 32)[:, :, :20]
                # Exclude IDs still lent to sprites on either display page.
                # PyBoy rejects a banked range ending exactly at E000.
                loans = gb.memory[7, 0xDE00:0xDFFF] + [gb.memory[7, 0xDFFF]]
                borrowed = np.array(loans).reshape(2, 256).any(axis=0)
                ids = np.unique(
                    tiles[(slots[tiles] >= 0) & ((attrs & 8) == 0) & ~borrowed[tiles]]
                )
                start = 0x9000 if projected else 0x8800
                current = np.array(gb.memory[0, start : start + 2048]).reshape(128, 16)
                np.testing.assert_array_equal(
                    current[ids % 128], original[slots[ids]], err_msg=f"display {swaps}"
                )
                used.update(ids.tolist())
                checks += len(ids)
        assert swaps > 100 and len(used) > (12 if projected else 30)
        return dict(displays=swaps, patterns=len(used), checks=checks)
    finally:
        gb.stop(save=False)


def check_colors(rom, wad):
    source = (ROOT / "plugins/phobos/engine/include/fast_color_data.inc").read_text()

    source += (ROOT / "plugins/phobos/engine/include/fast_detail.inc").read_text()

    def blob(name):
        return bytes(
            map(
                int,
                re.findall(r"[0-9]+", source.split(name + "[]={")[1].split("};")[0]),
            )
        )

    pad = int(re.search(r"#define FAST_INK_PAD (\d+)", source)[1])
    data = rom.read_bytes()
    pairs = blob("fast_pairs")
    assert 0 <= pad < 256
    relief = blob("relief_patterns")
    assert len(relief) == 2048 and data.count(relief) == 1
    sky_shapes = np.frombuffer(blob("relief_sky"), np.uint8).reshape(2, 32)
    floors = np.frombuffer(blob("relief_floor"), np.uint8).reshape(4, 6, 32)
    contours = blob("relief_edges")
    assert len(contours) == 256 and len(set(contours)) > 16
    assert all(int(x) >= 128 for x in floors[:, :, :20].flat)
    assert len(set(t.tobytes() for t in floors)) == 4
    raw = pairs[pad:]
    start = data.index(raw)
    assert data[start - pad : start] == pairs[:pad]
    assert start % 256 == 0, "Build uses the slower unaligned color lookup"
    assert start // 16384 == (start + len(raw) - 1) // 16384
    table = np.frombuffer(raw, dtype=np.uint8).reshape(8, 5, 256)
    assert set(table[:, 1::2].flatten()) <= set(range(6)) | set(range(8, 14))
    # Simulate the seven two-row steps of the assembly packer. Also test
    # that the C fallback indexes the same three pattern pages.
    page = 0
    pages = []
    attrs_at = []
    for step in (1, -1, 1, 1, -1, -1, 1):
        pages.extend((page, page + step * 2))
        attrs_at.extend((page + step,) * 2)
        page += step * 2
    assert bytes(pages) == blob("fast_tile_page")
    assert attrs_at == [1] * 6 + [3] * 4 + [1] * 4
    for t, a in set(zip(pages, attrs_at)):
        ids = table[:, t]
        bank0 = (table[:, a] & 8) == 0
        assert (ids[bank0] >= 128).all()
        assert ((ids < 32) | ((48 <= ids) & (ids < 144)) | (ids >= 224) | bank0).all()
    shapes = blob("fast_shapes")
    extra = blob("fast_extra")
    assert len(extra) == 48 * 16 and data.count(extra) == 1
    for i in blob("fast_panel_ids") + blob("fast_lever_ids"):
        assert i < 32 or 48 <= i < 144 or i >= 224, "Tile overlaps the face or HUD"
    assert len(shapes) == 112 * 16 and data.count(shapes) == 1
    assert len(data) == 8 * 1024 * 1024 and data[0x148] == 8
    assert data[0x14D] == (-sum(data[0x134:0x14D]) - 25) % 256
    assert sum(data[:334] + data[336:]) % 65536 == int.from_bytes(data[334:336], "big")
    from fast_materials import classify

    fixture = Wad(wad)
    material_bytes = b"".join(bytes(classify(fixture, n)) for n in range(1, 10))
    assert len(material_bytes) == 2770 and data.count(material_bytes) == 1
    m = Mission(data, fixture, 1)
    c = Camera(data, m, 1, sound=False, readiness_refreshes=900)
    # v89 starts in Fast Play and lacks the Shared Tiles entry.
    cycle = TITLE_CYCLE[1:] if c.gb.memory[0xC2FF] == 5 else TITLE_CYCLE
    coverage = set()
    seen_edges = set()
    lights = set()
    report = {
        "rom_sha256": hashlib.sha256(data).hexdigest(),
        "offset": start,
        "cases": {},
    }
    try:
        probes = CASES + (
            ("crossing", 2936, -3232, 18, ()),
            ("crossing-turn", 3024, -3278, 16, ()),
            ("landing", 235, -3248, 128, ()),
            ("channel", 1843, -3184, 216, ()),
            ("window", -139, -3180, 104, ()),
            ("window-turn", -139, -3180, 108, ()),
        )
        for name, x, y, yaw, opened in probes:
            gb = c.view(
                x - m.ox, m.oy - y, yaw, 5, hidden=range(len(m.actors)), opened=opened
            )
            # The live switch follows sector illumination, independent of wall hue.
            ramp = m.native[gb.memory[0xC1AF]][7]
            bright = (0, 0, 2, 1)[ramp & 3]
            lights.add(bright)
            assert gb.memory[0xC2FB] == bright, (name, ramp)
            assert gb.memory[0xC2FF] == 5 and gb.memory[0xC197] == yaw
            assert bytes(gb.memory[1, 0x9000:0x9200]) == shapes[:512]
            assert bytes(gb.memory[1, 0x9300:0x9800]) == shapes[512:]
            assert bytes(gb.memory[1, 0x8800:0x8900]) == extra[:256]
            assert bytes(gb.memory[1, 0x8E00:0x9000]) == extra[256:]
            assert bytes(gb.memory[0, 0x8800:0x9000]) == relief
            base = 0x9C00 if gb.memory[0xFF40] & 8 else 0x9800
            tiles, attrs = np.array(
                [gb.memory[b, base : base + 448] for b in (0, 1)]
            ).reshape(2, 14, 32)[:, :, :20]
            # Published Fast Play columns can point at a live canvas or
            # a pinned post. Validate the address before reading each band.
            page = gb.memory[0xC2DB]
            assert page in (2, 3)
            offsets = np.array(gb.memory[page, 0xD4A8:0xD4BC], dtype=np.uint8)
            assert offsets.max() <= 35 and not (offsets % 5).any()
            slot = offsets // 5
            pointers = bytes(gb.memory[page, 0xD480:0xD4A8])
            columns = []
            for x, addr in enumerate(np.frombuffer(pointers, dtype="<u2").tolist()):
                if addr == 0xA700 + 28 * x:
                    bank = 3
                else:
                    assert 0xB404 <= addr <= 0xBBE4 and addr % 32 == 4
                    index = (addr - 0xB404) // 32
                    assert gb.memory[1, 0xA300 + index] == gb.memory[1, 0xA340] != 0
                    bank = 1
                columns.append(gb.memory[bank, addr : addr + 28])
            bands = np.array(columns, dtype=np.uint8).T
            assert bands.max() < 16
            codes = bands[::2] * 16 + bands[1::2]
            # Reconstruct the contour neighbourhood independently from the
            # immutable samples. The assembly implementation walks in-place.
            raw_tiles = np.stack(
                [table[slot, pages[y], codes[y]] for y in range(14)]
            ).astype(int)
            expected = raw_tiles.copy()
            ink = np.stack([table[slot, attrs_at[y], codes[y]] for y in range(14)])

            def sample(y, x, default):
                if 8 <= y < 14 and 0 <= x < 20 and 144 <= raw_tiles[y, x] <= 147:
                    return int(raw_tiles[y, x]) - 144
                return default

            for y, x in np.ndindex(14, 20):
                value = raw_tiles[y, x]
                if y < 2 and value == 148:
                    expected[y, x] = sky_shapes[y, x]
                    coverage.add(y)
                if y < 8:
                    continue
                if 144 <= value <= 147:
                    own = value - 144
                    key = (
                        own
                        | (sample(y, x - 1, own) << 2)
                        | (sample(y, x + 1, own) << 4)
                    )
                    key |= (sample(y - 1, x, own >> 1) & 1) << 6
                    key |= (sample(y + 1, x, (own & 1) << 1) >> 1) << 7
                    value = contours[key]
                    if value != 144:
                        if value not in (147, 151, 152):
                            ink[y, x] = 0
                            seen_edges.add(value)
                        expected[y, x] = value
                        continue
                if value in (144, 148):
                    coverage.add(y)
                    expected[y, x] = floors[0, y - 8, x]
                    if x >= 10:
                        ink[y, x] |= 32
            np.testing.assert_array_equal(tiles, expected, err_msg=name + " tiles")
            np.testing.assert_array_equal(attrs, ink, err_msg=name + " attributes")
            if name == "window":
                sky = bands == 8
                assert sky.any()
            if name == "window-turn":
                assert (bands == 8).any() and not np.array_equal(sky, bands == 8)
            if name == "door-open":
                assert (attrs[5:8, 7:12] == 11).any() and len(set(slot)) > 1
            if name == "channel":
                assert (slot == 5).all() and not (attrs[:6] == 8).any()
            if name == "landing":
                assert np.isin(codes, [0x64, 0x65, 0x94, 0x95]).any()
            if name == "computer":
                assert (attrs[:7] == 11).any()
            if name == "door-closed":
                assert np.isin(codes, [0x1E, 0x1F]).any(), "Missing door runners"
                assert (attrs == 12).any(), "Missing red indicator"
            if name == "door-open":
                assert not np.isin(codes, [0x1E, 0x1F]).any(), "Stale door runners"
            if name == "door-closed":
                assert (attrs[7:9] == 9).any()
            counts = {str(p): int(((attrs & 7) == p).sum()) for p in range(6)}
            assert sum(counts.values()) == 280
            report["cases"][name] = counts
        assert {0, 1, 12, 13} <= coverage
        assert len(seen_edges) >= 4, seen_edges
        assert lights == {0, 1, 2}
        scenes = report["cases"]
        assert scenes["door-closed"]["2"] > scenes["door-open"]["2"]
        assert scenes["computer"]["3"] > 0
        assert scenes["toxic-walkway"]["0"] > 0 and scenes["toxic-walkway"]["1"] > 0
        assert scenes["stairs-bottom"]["1"] > 0
        # The detailed renderer borrows these same slots. Use the map
        # controls to leave Fast Play, cycle every mode and come back.
        bank, offset = m.spawn
        start_pose = struct.unpack_from("<HHB", data, bank * 16384 + offset)
        gb = c.view(*start_pose, 5)
        gb.tick(50, True)
        for mode in cycle:
            for key, wait in (("start", 65), ("a", 48), ("start", 186)):
                gb.button(key, delay=10)
                gb.tick(wait, True)
            assert gb.memory[0xC1A4] == 1 and gb.memory[0xC2FF] == mode
            loaded = bytes(gb.memory[1, 0x8800:0x8900]) + bytes(
                gb.memory[1, 0x8E00:0x9000]
            )
            if mode == SHARED:
                # The new dictionary takes bank-one panel tile 87. Its
                # original pattern moves to 226, immediately after the lever.
                inset = shapes[(87 - 16) * 16 : (88 - 16) * 16]
                assert loaded == extra[:288] + inset + extra[304:]
            elif mode == 7:
                assert loaded[:304] == extra[:304] and loaded[304:] != extra[304:]
            else:
                assert (loaded == extra) == (mode == 5), mode
            assert (bytes(gb.memory[0, 0x8800:0x9000]) == relief) == (mode in (5, 7))

        # A yaw-only turn must leave the longitudinal plane phase alone.
        def phase():
            return (
                int.from_bytes(bytes(gb.memory[1, 0xA344:0xA346]), "little") >> 10 & 3
            )

        start_phase = phase()
        gb.button("right", delay=32)
        gb.tick(55, True)
        assert phase() == start_phase
        gb.button("up", delay=54)
        phases = set()
        for _ in range(30):
            gb.tick(2, True)
            phases.add(phase())
        assert len(phases) >= 3, phases
        report["movement_phases"] = sorted(phases)
        report["contour_tiles"] = sorted(seen_edges)
    finally:
        c.gb.stop(save=False)
    report["live_tiles"] = check_live_tiles(data, relief)
    return report


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    for name in ("rom", "wad", "output"):
        p.add_argument("--" + name, type=Path, required=True)
    args = p.parse_args()
    results = check_colors(args.rom, args.wad)
    args.output.write_text(json.dumps(results, indent=2) + "\n")
    print("Checked", len(results["cases"]) * 280, "displayed tile pairs")
