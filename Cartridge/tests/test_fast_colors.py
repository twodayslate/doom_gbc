"""Check Fast Play's native palette and tile assignments against the compiled LUT."""

import argparse
import hashlib
import json
import re
import struct
from pathlib import Path

import numpy as np
from test_episode_consistency import Camera, Mission, Wad
from test_source_bsp_render import CASES

ROOT = Path(__file__).resolve().parents[1]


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
    assert 104 <= pad < 256
    planes = np.frombuffer(pairs[pad - 104 : pad], dtype=np.uint8).reshape(2, 52)
    raw = pairs[pad:]
    start = data.index(raw)
    assert data[start - pad : start] == pairs[:pad]
    assert start % 256 == 0, "Build uses the slower unaligned color lookup"
    assert start // 16384 == (start + len(raw) - 1) // 16384
    table = np.frombuffer(raw, dtype=np.uint8).reshape(8, 5, 256)
    ids = table[:, ::2]
    assert ((ids < 32) | ((48 <= ids) & (ids < 144)) | (ids >= 224)).all()
    assert set(table[:, 1::2].flatten()) <= {8, 9, 10, 11, 12, 13}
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
    shapes = blob("fast_shapes")
    extra = blob("fast_extra")
    assert len(extra) == 48 * 16 and data.count(extra) == 1
    for i in blob("fast_panel_ids") + blob("fast_lever_ids") + pairs[pad - 104 : pad]:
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
    coverage = set()
    lights = set()
    report = {
        "rom_sha256": hashlib.sha256(data).hexdigest(),
        "offset": start,
        "cases": {},
    }
    try:
        probes = CASES + (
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
            # Test every visible hardware cell against its own clipped pair.
            # Membership in the set of all possible tiles misses row shifts.
            for y0 in range(14):
                expected = table[slot, pages[y0], codes[y0]]
                if y0 in (0, 1, 12, 13):
                    # Partial tiles on walls, steps and liquid keep the regular artwork.
                    permitted = [0] if y0 < 2 else [0, 2, 32, 34]
                    eligible = np.isin(codes[y0], permitted)
                    if eligible.any():
                        coverage.add(y0)
                    strip = planes[int(y0 >= 12), (y0 % 2) * 32 :][:20]
                    expected = np.where(eligible, strip, expected)
                np.testing.assert_array_equal(
                    tiles[y0],
                    expected,
                    err_msg=f"{name} row {y0} tiles",
                )
                np.testing.assert_array_equal(
                    attrs[y0],
                    table[slot, attrs_at[y0], codes[y0]],
                    err_msg=f"{name} row {y0} attributes",
                )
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
            counts = {str(p): int((attrs == 8 + p).sum()) for p in range(6)}
            assert sum(counts.values()) == 280
            report["cases"][name] = counts
        assert coverage == {0, 1, 12, 13}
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
        for mode in (0, 3, 1, 2, 5):
            for key, wait in (("start", 65), ("a", 48), ("start", 186)):
                gb.button(key, delay=10)
                gb.tick(wait, True)
            assert gb.memory[0xC1A4] == 1 and gb.memory[0xC2FF] == mode
            loaded = bytes(gb.memory[1, 0x8800:0x8900]) + bytes(
                gb.memory[1, 0x8E00:0x9000]
            )
            assert (loaded == extra) == (mode == 5), mode
        return report
    finally:
        c.gb.stop(save=False)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    for name in ("rom", "wad", "output"):
        p.add_argument("--" + name, type=Path, required=True)
    args = p.parse_args()
    results = check_colors(args.rom, args.wad)
    args.output.write_text(json.dumps(results, indent=2) + "\n")
    print("Checked", len(results["cases"]) * 280, "displayed tile pairs")
