"""Profile the *pinned v96* ray kernel and raster in emulated CPU T-cycles.

The two cold draws use the regular matched-grid protocol. Request the same
camera twice more to measure stationary reuse on both buffered pages. Report
means per redraw, including stalls and interrupts. PyBoy does not provide
safe banked-WRAM hooks here. Time the entire WRAM call from ROM, then check
a cycle count from the executed paths in columns/fast20.asm against every
call. Report any residual separately. Never treat modeled costs as probes.
"""

from collections import Counter
from hashlib import sha256
import csv

from bench97 import BEFORE, OUT, PIN
import expand
from measure90 import VIEW_SHARED, camera, shots
import stages94

PROBES = {
    **stages94.PROBES,
    "fetch": (20, 0x421A),  # JP $D618
    "return": (0, 0x37F4),  # bank restore on return from WRAM
    "correct": (115, 0x41AF),
    "test_ceiling": (115, 0x41BB),
    "test_floor": (115, 0x41C7),
    "new_ceiling": (115, 0x41D5),
    "terminal": (115, 0x41D8),
}
KERNEL = ("select", "fetch", "return")
CROSSINGS = (
    "record",
    "correct",
    "test_ceiling",
    "test_floor",
    "new_ceiling",
    "terminal",
    "floor_test",
)


def model(rom, bank, ptr, origins, fractions, flags):
    """Count SM83 cycles by executed path, from JP Fetch through JP $37F4."""
    base = (bank - 1) * 0x4000
    start = base + int.from_bytes(rom[base + ptr : base + ptr + 2], "little")
    planes = rom[start : start + 2 * len(flags) : 2]
    sectors = rom[start + 1 : start + 2 * len(flags) : 2]
    assert flags[:-1] == sectors[:-1]
    assert flags[-1] == (sectors[-1] | 128 if sectors[-1] >= 126 else 253)
    assert flags[-1] >= 253 and max(flags[:-1], default=0) < 253
    # JP, select and load, nonterminal records, terminal/shutter, restore.
    copy = 16 + 72 + 104 * (len(flags) - 1) + (116 if flags[-1] == 253 else 64) + 96
    project = 0
    for p, flag in zip(planes, flags, strict=True):
        side = p & 1
        delta = (p - origins[side]) % 256
        project += 36 + 4 * side  # Project through ADD A
        # Negative, underflow on the current plane, or ordinary positive.
        project += 36 if delta >= 128 else (44 if 2 * delta < fractions[side] else 28)
        # Axis setup. In Pair the two ordering paths both cost 12 T.
        project += 24 + 4 * side + 100
        project += 24 if flag < 253 else (80 if flag == 254 else 56)
    return copy, project


def capture(rom, cases):
    baseline = stages94.capture(rom, cases)
    c = camera(rom)
    gb, m = c.gb, c.gb.memory
    m[expand.BANK, expand.DIRECTORY : expand.DIRECTORY + 512] = bytes(512)
    data = {}
    events = []
    warm = False

    def request(_):
        if warm:
            m[0xC1A6] = 0

    def stamp(tag):
        if tag == "return" and (not events or events[-1][0] != "fetch"):
            return
        info = None
        if tag == "fetch":
            r = gb.register_file
            info = r.A, r.HL, (m[0xD65B], m[0xD672]), (m[0xD660], m[0xD677])
        if tag == "return":
            info = bytes(m[0xD700 : 0xD704 + m[0xFF9C]])[3::4]
        events.append((tag, gb._cycles(), info))

    try:
        gb.hook_register(234, 0x78E3, request, None)
        for tag, where in PROBES.items():
            gb.hook_register(*where, stamp, tag)
        for s in cases:
            events.clear()
            x, y, yaw = s.camera[:3]
            warm = False
            c.view(x - c.m.ox, c.m.oy - y, yaw, VIEW_SHARED, opened=s.opened)
            assert m[0xFF4D] & 128
            warm = True
            for _ in range(2):
                m[0xC1A6] = 1
                gb.tick(18, False)
            stops = [i for i, (tag, _, _) in enumerate(events) if tag == "end"]
            assert len(stops) == 4, (s.name, len(stops))
            start = 0
            for draw, stop in enumerate(stops):
                key = s.name, draw
                trace = events[start : stop + 1]
                assert trace[0][0] == "begin" and trace[-2][0] == "exit", key
                counts = Counter(tag for tag, _, _ in trace)
                assert counts["column"] == counts["bounds"] == counts["finish"] == 20
                assert counts["record"] == counts["correct"]
                assert (
                    counts["kernel"]
                    == counts["fetch"]
                    == counts["return"]
                    == counts["save"]
                )
                ticks = Counter()
                for (tag, t0, meta), (nxt, t1, flags) in zip(trace, trace[1:]):
                    dt = t1 - t0
                    assert dt > 0
                    ticks[tag] += dt
                    if tag == "fetch":
                        assert nxt == "return"
                        copy, project = model(rom, *meta, flags)
                        residual = dt - copy - project
                        assert residual >= 0, (key, dt, copy, project, meta, flags)
                        ticks["copy_model"] += copy
                        ticks["project_model"] += project
                        ticks["residual"] += residual
                        counts["exact"] += int(residual == 0)
                        counts["projected"] += len(flags)
                        # $4154 accepts offsets $00, $04, $08, $0C. Count
                        # potential eligibility with larger slots separately.
                        for capacity in (1, 4, 6, 8, 12):
                            counts[f"fits_{capacity}"] += int(len(flags) <= capacity)
                ticks["select"] = ticks.pop("kernel", 0)
                ticks["total_kernel"] = sum(ticks[k] for k in KERNEL)
                ticks["crossings"] = sum(ticks[k] for k in CROSSINGS)
                ticks["raster"] = trace[-1][1] - trace[0][1]
                counts["hit"] = 20 - counts["kernel"]
                if draw < 2:
                    orig, regions = baseline[key]
                    assert counts["hit"] == 0
                    assert all(counts[k] == orig[k] for k in stages94.PROBES)
                    assert ticks["total_kernel"] == regions["kernel"]
                    for k in ("crossings", "raster"):
                        assert ticks[k] == regions[k], (key, k, ticks[k], regions[k])
                elif draw == 2:
                    assert counts["hit"] == 0
                else:
                    assert counts["hit"] == data[s.name, 2][0]["fits_4"]
                data[key] = counts, ticks
                start = stop + 1
            assert start == len(events)
    finally:
        gb.stop(save=False)
    return data


def run():
    if not __debug__:
        raise RuntimeError("Enable assertions for the timing checks")
    rom = BEFORE.read_bytes()
    assert sha256(rom).hexdigest() == PIN
    cases = [s for s in shots()[0] if s.background]
    assert len(cases) == 123
    data = capture(rom, cases)
    rows = []
    for name, draws in [("cold", (0, 1)), ("populate", (2,)), ("reuse", (3,))]:
        group = [pair for (_, draw), pair in data.items() if draw in draws]
        counts, ticks = [sum(col, Counter()) for col in zip(*group)]
        row = dict(group=name, draws=len(group))
        for key in (
            "column",
            "hit",
            "kernel",
            "fits_1",
            "fits_4",
            "fits_6",
            "fits_8",
            "fits_12",
            "projected",
            "exact",
            "record",
            "terminal",
        ):
            row[key + "_count"] = counts[key]
        for key in (
            *KERNEL,
            "copy_model",
            "project_model",
            "residual",
            "total_kernel",
            "save",
            "column",
            *CROSSINGS,
            "crossings",
            "raster",
        ):
            row[key + "_cycles"] = round(ticks[key] / len(group), 2)
        rows.append(row)
        print(row)
    OUT.mkdir(parents=True, exist_ok=True)
    with (OUT / "ray-costs.csv").open("w", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


if __name__ == "__main__":
    run()
