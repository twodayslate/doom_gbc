"""Check the gun pose against the supplied packed directory at every presentation."""

from pathlib import Path
import sys
import math

sys.path.insert(0, "tests")
from benchmark_combat import Camera, Mission, Wad, encounter, measure
from command_history import symbols_for


def run(rom):
    import re

    header = (
        Path("plugins/phobos/engine/include/episode.inc")
        .read_text()
        .split("const Rom guns[]=", 1)[1]
        .split(";", 1)[0]
    )
    offsets = list(map(int, re.findall(r"weapon_art\+(\d+)", header)))
    d = rom.read_bytes()
    sy = symbols_for(rom)
    entry = sy["_video_objects"]
    bank, addr = entry >> 16, entry & 65535
    b = sy["_doom_main"] >> 16
    page = d[b * 16384 : (b + 1) * 16384]
    sig = bytes([30, bank, 33, addr & 255, addr >> 8, 205])
    ends = {i + 0x4008 for i in range(0x4000) if page[i : i + 6] == sig}
    assert len(ends) >= 1
    wad = Wad(Path("build/optimization-lab/round4/geometry-fixture.wad"))
    totals = {"checked": 0, "pixels": 0, "layouts": 0}
    poses = set()
    for n in range(1, 10):
        m = Mission(d, wad, n)
        i, _, x, y, _ = encounter(m)
        tx, ty = m.actors[i][:2]
        yaw = round(math.atan2(ty - y, tx - x) * 256 / math.tau) % 256
        for route in ("up+a", "down+left"):
            c = Camera(d, m, n, sound=True, readiness_refreshes=900)
            try:
                g = c.view(x, y, yaw, 5)
                r = g.memory
                fail = []

                def check(_):
                    try:
                        sp = g.register_file.SP
                        if r[sp + 1] != b or r[sp + 2] + r[sp + 3] * 256 not in ends:
                            return
                        dest = r[0xC282]
                        slot = int(dest == 0)
                        sway = r[5, 0xDA87]
                        drop = r[5, 0xDA88 + slot]
                        pose = r[5, 0xDA85 + slot]
                        src = 256 * 16384 + offsets[pose]
                        nstrip = d[src]
                        assert 0 < nstrip <= 20 and dest in (0, 48)
                        poses.add((pose, drop, sway))
                        start = src + 2 + nstrip
                        pixels = bytearray(d[start : start + 32 * nstrip])
                        base = start + 32 * nstrip + 1
                        layout = []
                        for idx in range(nstrip):
                            a = base + idx * 4
                            off, sy, tile, attr = d[a : a + 4]
                            y = 112 + drop + ((sy + 128) % 256 - 128)
                            if y >= 128:
                                continue
                            layout.extend(
                                [y, (80 + off + sway) & 255, tile + dest, attr]
                            )
                            if y > 112:
                                size = (y - 112) * 2
                                end = (tile + 2) * 16
                                pixels[end - size : end] = bytes(size)
                        if not layout:
                            return
                        actual = r[0xC000 : 0xC000 + len(layout)]
                        if list(actual) != layout:
                            fail.append(
                                ("layout", g.frame_count, pose, drop, layout, actual)
                            )
                        if r[0xC273]:
                            art = bytes(r[1, 0xD000 : 0xD000 + len(pixels)])
                        else:
                            where = 0x8000 + dest * 16
                            art = bytes(r[0, where : where + len(pixels)])
                        if art != pixels:
                            fail.append(
                                (
                                    "pixels",
                                    g.frame_count,
                                    pose,
                                    drop,
                                    art[:8],
                                    pixels[:8],
                                )
                            )
                        totals["checked"] += 1
                        totals["layouts"] += len(layout) // 4
                        totals["pixels"] += len(pixels) * 4
                    except Exception as e:
                        fail.append(repr(e))

                g.hook_register(0, sy["___sdcc_bcall_ehl"] + 10, check, None)
                measure(g, route.split("+"), 300)
                assert not fail, (n, route, len(fail), fail[:1])
            finally:
                c.gb.stop(save=False)
        print(n, totals, len(poses), flush=True)
    assert totals["checked"] >= 600 and len(poses) >= 6


if __name__ == "__main__":
    run(Path(sys.argv[1]))
