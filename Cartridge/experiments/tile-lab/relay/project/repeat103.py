"""Count identical projection inputs and floor clips on adjacent v102 rays."""

from collections import Counter
from hashlib import sha256
import bench102
from columns102 import save
from frame98 import CASES, ROUTES, camera, VIEW_SHARED, measure, collect

BASE = bench102.OUT / "both.gbc"
PIN = "2596ca7d4a6f32c665ccfeabac98007b43ea6b1d4403492620e8dc4bb430e28f"
OUT = bench102.OUT.parent / "project"
# Hook at the load itself, after rounding and clamping the level and depth.
LOAD = {
    0x4019: "drop",
    0x4CB2: "rise",
    0x467B: "sky",
    0x46E3: "shared",
    0x47FF: "floor",
    0x4871: "ceiling",
    0x48DA: "far_ceiling",
    0x4DA0: "terminal_ceiling",
    0x4DC5: "terminal_floor",
}


def trace(rom, route):
    pos, buttons, n = ROUTES[route]
    c = camera(rom)
    rays = []
    current = None
    errors = []
    try:
        gb = c.view(*pos, VIEW_SHARED)
        m = gb.memory

        def event(tag):
            nonlocal current
            if tag == "begin":
                assert current is None
                current = []
            elif current is not None:
                x = m[0xFFA8]
                assert x < 20
                if tag == "end":
                    count = m[7, 0xD3C0 + x]
                    assert count <= 8
                    clips = tuple(
                        (m[7, 0xD280 + 2 * i], m[7, 0xD281 + 2 * i], m[7, 0xD540 + i])
                        for i in range(x * 8, x * 8 + count)
                    )
                    assert count == min(
                        8,
                        sum(t in ("drop", "rise") and y < 28 for t, h, y, a in current),
                    )
                    rays.append((x, current, clips))
                    current = None
                else:
                    ptr = gb.register_file.HL
                    assert 0x6A00 <= ptr < 0x7E00 and (ptr & 255) >> 1 == m[0xFFA3]
                    current.append((tag, ptr, m[ptr], (m[0xFFA0], m[0xFFA1])))

        def checked(tag):
            if not errors:
                try:
                    event(tag)
                except Exception as exc:
                    errors.append((tag, gb.frame_count, exc))

        for pc, tag in [(0x418D, "begin"), (0x446E, "end"), *LOAD.items()]:
            gb.hook_register(115, pc, checked, tag)
        result = measure(gb, buttons, n)
        if errors:
            raise AssertionError((route, errors[0])) from errors[0][-1]
    finally:
        c.gb.stop(save=False)
    assert result == collect(rom, route, False)[1] and not result["overflow"]
    return rays


def summarize(route, rays):
    all_rays = Counter()
    stats = {name: Counter() for name in LOAD.values()}
    last = None
    for x, samples, clips in rays:
        all_rays.update(columns=1, projections=len(samples), clips=len(clips))
        if x and last:
            prev_x, prev, prior = last
            assert prev_x == x - 1
            all_rays.update(
                adjacent=1,
                nonempty=int(bool(samples)),
                same_sequence=int(bool(samples) and samples == prev),
                with_clips=int(bool(clips)),
                same_clip_list=int(bool(clips) and clips == prior),
                adjacent_clips=len(clips),
                same_clip=int(sum(a == b for a, b in zip(clips, prior))),
            )
            # Compare corresponding loads by site and occurrence, not raw ray index.
            for site in stats:
                here = [s for s in samples if s[0] == site]
                if not here:
                    continue
                there = [s for s in prev if s[0] == site]
                counter = stats[site]
                counter.update(loads=len(here), paired=min(len(here), len(there)))
                for a, b in zip(here, there):
                    counter.update(
                        # Height selects a ROM page and bit 0. Depth selects bits 1..7.
                        same_level=int((a[1] & 0xFF01) == (b[1] & 0xFF01)),
                        same_depth=int((a[1] & 0xFE) == (b[1] & 0xFE)),
                        exact=int(a[1] == b[1]),
                        same_row=int(a[2] == b[2]),
                        same_bounds=int(a[3] == b[3]),
                        exact_and_bounds=int(a == b),
                        row_and_bounds=int(a[2:] == b[2:]),
                    )
        last = (x, samples, clips)
    totals = sum(stats.values(), Counter())
    rows = [
        dict(route=route, site=s, **data)
        for s, data in [("all", totals), *stats.items()]
        if data
    ]
    return dict(route=route, **all_rays), rows


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Run with assertions enabled")
    rom = BASE.read_bytes()
    assert sha256(rom).hexdigest() == PIN
    OUT.mkdir(exist_ok=True, parents=True)
    totals, sites = [], []
    for route in CASES[6:]:
        report, detail = summarize(route, trace(rom, route))
        totals.append(report)
        sites += detail
        print(report, detail[0], flush=True)
    save(OUT / "repeat.csv", totals)
    save(OUT / "repeat-sites.csv", sites)
