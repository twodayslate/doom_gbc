"""Attribute grid raster time to consecutive regions of real cartridge execution.

Every event opens a region up to the following event. Times include interrupts
and bank switches. A record is one sector crossing or terminal boundary. A
wall includes its near floor, near ceiling and any trim or door work. A column
whose portal has closed completely can reach finish without entering wall.

Counts are total entries across both redraws per camera. Cycle values are
means per redraw, never per entry. Frame counts use one begin per draw.
Crossing counts include every record once, with the time of its optional
post-ceiling floor test also charged to the crossing region.
"""

from collections import Counter
from hashlib import sha256
from statistics import mean

import bench93
import bench94
import expand
from measure90 import VIEW_SHARED, camera, shots
import profile93

# Begin and end at the same instruction boundaries as the v93 raster probe.
PROBES = {
    "begin": (115, 0x4098),
    "column": (115, 0x40AC),
    "kernel": (20, 0x4200),
    "save": (115, 0x414E),
    "bounds": (115, 0x418D),
    "record": (115, 0x419F),
    "ceiling": (115, 0x41EC),
    "floor_test": (115, 0x4201),
    "floor": (115, 0x4214),
    "wall": (115, 0x426F),
    "finish": (115, 0x446E),
    "exit": (115, 0x4503),
    "end": (20, 0x41A3),
}
# Names map to probe intervals. Count only the first probe of each group.
REGIONS = {
    "frame": ("begin", "exit"),
    "column": ("column",),
    "kernel": ("kernel",),
    "save": ("save",),
    "bounds": ("bounds",),
    "crossings": ("record", "floor_test"),
    "ceiling": ("ceiling",),
    "floor": ("floor",),
    "wall": ("wall",),
    "finish": ("finish",),
}


def capture(rom, cases, *, extra_probes=()):
    # Re-run without the internal hooks, checking the raster duration of
    # every single redraw instead of making a host-side timing estimate.
    reference, _ = profile93.capture(rom, cases, False)
    c = camera(rom)
    gb, m = c.gb, c.gb.memory
    m[expand.BANK, expand.DIRECTORY : expand.DIRECTORY + 512] = bytes(512)
    events = []
    data = {}

    def stamp(tag):
        events.append((tag, gb._cycles()))

    try:
        for tag, where in (*PROBES.items(), *extra_probes):
            gb.hook_register(*where, stamp, tag)
        for s in cases:
            events.clear()
            x, y, yaw = s.camera[:3]
            c.view(x - c.m.ox, c.m.oy - y, yaw, VIEW_SHARED, opened=s.opened)
            assert m[0xFF4D] & 128
            stops = [i for i, (tag, _) in enumerate(events) if tag == "end"]
            assert len(stops) == 2, s.name
            start = 0
            for draw, stop in enumerate(stops):
                key = s.name, draw
                trace = events[start : stop + 1]
                assert trace[0][0] == "begin" and trace[-2][0] == "exit", key
                counts = Counter(tag for tag, _ in trace)
                assert counts["column"] == counts["bounds"] == counts["finish"] == 20
                assert counts["record"] >= 20 and counts["wall"] <= 20
                assert counts["ceiling"] == counts["floor_test"]
                ticks = Counter()
                for (tag, t0), (_, t1) in zip(trace, trace[1:]):
                    assert t1 > t0
                    ticks[tag] += t1 - t0
                regions = {
                    region: sum(ticks[k] for k in probes)
                    for region, probes in REGIONS.items()
                }
                assert sum(regions.values()) == reference[key]["raster"], key
                regions["raster"] = sum(regions.values())
                data[key] = counts, regions
                start = stop + 1
            assert start == len(events)
    finally:
        gb.stop(save=False)
    return data


def summarize(group, keys, before, after):
    for region in (*REGIONS, "raster"):
        a, b = [mean(d[k][1][region] for k in keys) for d in (before, after)]
        event = REGIONS[region][0] if region in REGIONS else "begin"
        yield dict(
            group=group,
            region=region,
            draws=len(keys),
            before_count=sum(before[k][0][event] for k in keys),
            after_count=sum(after[k][0][event] for k in keys),
            before_cycles=round(a, 2),
            after_cycles=round(b, 2),
            saved_pct=round(100 * (1 - b / a), 3) if a else None,
        )


def run(folder=bench94.OUT):
    cases = [s for s in shots()[0] if s.background]
    assert len(cases) == 123
    with bench94.settings(folder), bench93.experiment():
        data, builds = [], []
        for name, path in bench93.ROMS.items():
            rom = path.read_bytes()
            result = capture(rom, cases)
            assert len(result) == 246
            data.append(result)
            builds.append(
                dict(build=name, sha256=sha256(rom).hexdigest(), draws=len(result))
            )
        before, after = data
        assert before.keys() == after.keys()
        for key in before:
            for tag in ("column", "record", "ceiling", "floor", "wall", "finish"):
                assert before[key][0][tag] == after[key][0][tag], (key, tag)
        report = list(summarize("all", list(before), before, after))
        for row in report:
            print(
                row["region"],
                row["before_cycles"],
                row["after_cycles"],
                row["saved_pct"],
            )
        for scene in bench93.SCENES:
            report.extend(summarize(scene, [(scene, 0), (scene, 1)], before, after))
        bench93.grid.save("stages", report)
        bench93.grid.save("stage-builds", builds)


if __name__ == "__main__":
    run()
