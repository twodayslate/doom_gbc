"""Split terminal wall time on six moving routes. Interrupts stay charged."""

from collections import Counter
import csv
from hashlib import sha256

from bench100 import BEFORE, OUT, PIN, check_layout
from build100 import assemble
from frame98 import CASES, ROUTES, camera, VIEW_SHARED, measure, collect

# Probe v99 only. Record terminal work through publication, ignoring calls
# to shared spans made by doors or by intermediate crossings.
STAGES = {
    0x426F: "begin",
    0x42FC: "orientation",
    0x4366: "eligibility",
    0x4385: "cache_probe",
    0x43B6: "cache_hit",
    0x43C7: "cache_install",
    0x43E2: "cache_conflict",
    0x43E7: "prepare",
    0x485B: "ceiling",
    0x47E6: "floor",
    0x43F9: "clip",
    0x4D16: "pair",
    0x4D1C: "plain",
    0x4405: "trim",
    0x446E: "end",
}


def profile(rom, route, probes):
    pose, buttons, n = ROUTES[route]
    c = camera(rom)
    trace = []
    totals = Counter()
    counts = Counter()
    bands = Counter()
    try:
        gb = c.view(*pose, VIEW_SHARED)
        m = gb.memory

        def stamp(tag):
            if tag == "begin":
                assert not trace
                kind = (
                    "door"
                    if gb.register_file.A == 0xFD
                    else "partial"
                    if m[0xFFA0] or m[0xFFA1] != 28
                    else "full"
                )
                trace.append((kind, "door" if kind == "door" else tag, gb._cycles(), 0))
            elif trace:
                kind = trace[0][0]
                if tag == "end":
                    t = gb._cycles()
                    for k, name, start, size in reversed(trace):
                        totals[k, name] += t - start
                        counts[k, name] += 1
                        bands[k, name] += size
                        t = start
                    trace.clear()
                elif kind != "door":
                    trace.append(
                        (
                            kind,
                            tag,
                            gb._cycles(),
                            gb.register_file.B if tag in ("plain", "pair") else 0,
                        )
                    )

        for addr, name in probes.items():
            gb.hook_register(115, addr, stamp, name)
        actual = measure(gb, buttons, n)
    finally:
        c.gb.stop(save=False)
    assert actual == collect(rom, route, False)[1] and not actual["overflow"]
    for (kind, name), ticks in sorted(totals.items()):
        yield dict(
            route=route,
            aperture=kind,
            stage=name,
            calls=counts[kind, name],
            paint_bands=bands[kind, name],
            ticks=ticks,
        )


if __name__ == "__main__":
    rom = BEFORE.read_bytes()
    assert __debug__ and sha256(rom).hexdigest() == PIN
    rows = [row for route in CASES[6:] for row in profile(rom, route, STAGES)]
    OUT.mkdir(parents=True, exist_ok=True)
    with (OUT / "wall-costs.csv").open("w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=rows[0], lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    for key in sorted(set(r["stage"] for r in rows)):
        items = [r for r in rows if r["stage"] == key]
        print(
            key, *[sum(r[k] for r in items) for k in ("calls", "paint_bands", "ticks")]
        )

    # Compare only completed requests, using matching control flow
    # boundaries. A hook inside a bank switch can see a partial trace
    # at the end of a timed route, so commit counts at Publish only.
    candidate = (OUT / "both.gbc").read_bytes()
    check_layout(candidate)
    lab = assemble()[1]
    new = {
        0x426F: "begin",
        lab["Phase"]: "orientation",
        lab["Phase.probe"]: "eligibility",
        lab["Lookup"]: "cache_probe",
        lab["Lookup.hit"]: "cache_hit",
        lab["Lookup.install"]: "cache_install",
        lab["Lookup.private"]: "cache_conflict",
        0x43E7: "prepare",
        0x446E: "end",
    }
    after = [row for route in CASES[6:] for row in profile(candidate, route, new)]
    with (OUT / "wall-cache.csv").open("w", newline="") as f:
        writer = csv.writer(f, lineterminator="\n")
        writer.writerow(
            (
                "build",
                "route",
                "terminals",
                "probes",
                "hits",
                "installs",
                "conflicts",
                "hit_pct",
                "ticks_per_terminal",
            )
        )
        for name, values in [("before", rows), ("after", after)]:
            for route in (*CASES[6:], "all"):
                group = [r for r in values if route == "all" or r["route"] == route]
                counts = Counter()
                for r in group:
                    counts[r["stage"]] += r["calls"]
                n = counts["begin"] + counts["door"]
                probes, hits, installs, conflicts = (
                    counts["cache_" + key]
                    for key in ("probe", "hit", "install", "conflict")
                )
                assert n == counts["door"] + counts["prepare"] + hits
                assert probes == hits + installs + conflicts
                writer.writerow(
                    (
                        name,
                        route,
                        n,
                        probes,
                        hits,
                        installs,
                        conflicts,
                        round(100 * hits / probes, 3),
                        round(sum(r["ticks"] for r in group) / n, 2),
                    )
                )
