"""Profile the pinned v95 surface spans on the actual cartridge.

Charge each interval to the last probe, up to the next probe. Use the
existing coarse stage probes in a separate run to check every region and
count. Interrupt time stays in the enclosing interval. Cache conflicts
retain an existing entry and direct the paint to the private canvas.
"""

from collections import Counter
import csv
from hashlib import sha256

from bench96 import BEFORE, OUT, PIN
import expand
from measure90 import VIEW_SHARED, camera, shots
import stages94

REGIONS = ("floor", "wall", "ceiling")
# Bank 115, in execution order along each major path. Probe each return
# address of shared helpers so callers get charged for their own work.
DETAIL = {
    0x4000: "support_project",
    0x4010: "support_select",
    0x4030: "support_store",
    0x404C: "support_restore",
    0x421E: "rise_test",
    0x4222: "rise_material",
    0x46C6: "hidden_rise",
    0x4669: "drop_test",
    0x466C: "drop_prepare",
    0x4679: "drop_end",
    0x4684: "wet_face",
    0x46AC: "face_clip",
    0x5656: "face_paint",
    0x4263: "check_open",
    0x42FC: "orientation",
    0x4366: "eligibility",
    0x4385: "cache_probe",
    0x43B6: "cache_hit",
    0x43C7: "cache_install",
    0x43E2: "cache_conflict",
    0x43E7: "begin_wall",
    0x4279: "start_ceiling",
    0x485B: "near_ceiling",
    0x41F1: "test_door",
    0x41FC: "upper_setup",
    0x48BF: "far_ceiling",
    0x4887: "ceiling_paint",
    0x4281: "start_floor",
    0x47E6: "near_floor",
    0x4800: "floor_clip",
    0x5525: "floor_paint",
    0x5546: "ramp",
    0x4277: "door",
    0x43EB: "wall_clip",
    0x555A: "wall_paint",
    0x4405: "trim",
}


# Separate measurements within the intervals above. Some routines return
# directly to the caller's continuation, so their timing can include that
# return or the unconditional jump to the end of the outer stage.
FILLS = {
    0x47B3: "solid",
    0x5690: "pair",
    0x4740: "sky",
    0x4844: "ramp_copy",
}


def collect(rom, cases):
    reference = stages94.capture(rom, cases)
    c = camera(rom)
    gb, m = c.gb, c.gb.memory
    m[expand.BANK, expand.DIRECTORY : expand.DIRECTORY + 512] = bytes(512)
    events = []
    counts, cycles, lengths = Counter(), Counter(), Counter()
    fills, fill_cycles = Counter(), Counter()

    def log(tag):
        size = None
        if tag in ("face_paint", "wall_paint"):
            size = gb.register_file.A
        elif tag in ("floor_paint", "ceiling_paint") or tag in FILLS.values():
            size = gb.register_file.B
        events.append((tag, gb._cycles(), size))

    try:
        for tag, where in stages94.PROBES.items():
            gb.hook_register(*where, log, tag)
        for pc, tag in (DETAIL | FILLS).items():
            gb.hook_register(115, pc, log, tag)
        for s in cases:
            events.clear()
            x, y, yaw = s.camera[:3]
            c.view(x - c.m.ox, c.m.oy - y, yaw, VIEW_SHARED, opened=s.opened)
            assert m[0xFF4D] & 128
            stops = [i for i, (t, _, _) in enumerate(events) if t == "end"]
            assert len(stops) == 2
            start = 0
            for draw, stop in enumerate(stops):
                key = s.name, draw
                trace = events[start : stop + 1]
                start = stop + 1
                assert trace[0][0] == "begin" and trace[-2][0] == "exit", key
                ticks = Counter()
                entries = Counter()
                stage = None
                for (tag, t0, size), (_, t1, _) in zip(trace, trace[1:]):
                    if tag in stages94.PROBES:
                        region = tag
                        entries[tag] += 1
                    ticks[region] += t1 - t0
                    if region not in REGIONS:
                        continue
                    if tag in FILLS.values():
                        assert stage and 0 < size <= 28, (key, tag, size)
                        fills[region, stage, tag] += 1
                        fill_cycles[region, stage, tag] += t1 - t0
                        # This time remains part of the enclosing stage.
                        cycles[region, stage] += t1 - t0
                        continue
                    stage = tag
                    counts[region, tag] += 1
                    cycles[region, tag] += t1 - t0
                    if size is not None:
                        assert 0 < size <= 28, (key, tag, size)
                        lengths[region, tag, size] += 1
                for region in REGIONS:
                    assert entries[region] == reference[key][0][region], (key, region)
                    assert ticks[region] == reference[key][1][region], (
                        key,
                        region,
                        ticks[region],
                        reference[key][1][region],
                    )
        for region in REGIONS:
            measured = sum(n for (r, _), n in cycles.items() if r == region)
            expected = sum(r[1][region] for r in reference.values())
            assert measured == expected, (region, measured, expected)
        assert counts["wall", "cache_probe"] == sum(
            counts["wall", "cache_" + name] for name in ("hit", "install", "conflict")
        )
        for (region, tag), n in counts.items():
            if tag in ("ceiling_paint", "floor_paint", "face_paint", "wall_paint"):
                assert sum(lengths[region, tag, b] for b in range(1, 29)) == n
        return len(reference), counts, cycles, lengths, fills, fill_cycles
    finally:
        gb.stop(save=False)


def save(name, rows):
    with (OUT / (name + ".csv")).open("w", newline="") as f:
        wr = csv.DictWriter(f, fieldnames=list(rows[0]), lineterminator="\n")
        wr.writeheader()
        wr.writerows(rows)


def main():
    if not __debug__:
        raise RuntimeError("Run with assertions enabled")
    rom = BEFORE.read_bytes()
    assert sha256(rom).hexdigest() == PIN
    cases = [s for s in shots()[0] if s.background]
    draws, counts, cycles, lengths, fills, fill_cycles = collect(rom, cases)
    assert draws == 246
    OUT.mkdir(exist_ok=True, parents=True)
    rows = []
    for (region, tag), cost in cycles.most_common():
        n = counts[region, tag]
        print(region, tag, n, round(cost / draws, 1))
        rows.append(
            dict(
                region=region,
                segment=tag,
                count=n,
                cycles_per_draw=round(cost / draws, 2),
                cycles_per_entry=round(cost / n, 2),
            )
        )
    save("span-costs", rows)
    save(
        "span-fills",
        [
            dict(
                region=r,
                segment=s,
                helper=tag,
                count=fills[r, s, tag],
                cycles_per_draw=round(cost / draws, 2),
            )
            for (r, s, tag), cost in fill_cycles.most_common()
        ],
    )
    save(
        "span-lengths",
        [
            dict(region=r, segment=t, bands=b, count=n)
            for (r, t, b), n in sorted(lengths.items())
        ],
    )


if __name__ == "__main__":
    main()
