"""Measure the cost of filling and reusing stationary rays on both pages."""

from collections import Counter
import csv
from hashlib import sha256
from statistics import mean

from bench97 import BEFORE, OUT, PIN
from build97 import link
import expand
from measure90 import VIEW_SHARED, camera, shots
from stages94 import PROBES
from verify96 import BEGIN_RAY_FRAME


def measure(rom, cases):
    c = camera(rom)
    gb, m = c.gb, c.gb.memory
    m[expand.BANK, expand.DIRECTORY : expand.DIRECTORY + 512] = bytes(512)
    events = []
    warm = False

    def request(_):
        if warm:
            m[0xC1A6] = 0

    def event(tag):
        events.append((tag, gb._cycles()))

    try:
        gb.hook_register(*BEGIN_RAY_FRAME, request, None)
        for tag in ("begin", "column", "kernel", "save", "bounds", "end"):
            gb.hook_register(*PROBES[tag], event, tag)
        for s in cases:
            events.clear()
            x, y, yaw = s.camera[:3]
            warm = False
            c.view(x - c.m.ox, c.m.oy - y, yaw, VIEW_SHARED, opened=s.opened)
            warm = True
            for _ in range(2):
                m[0xC1A6] = 1
                gb.tick(18, False)
            start = 0
            ends = [i for i, (tag, _) in enumerate(events) if tag == "end"]
            assert len(ends) == 4
            for n, stop in enumerate(ends):
                span = events[start : stop + 1]
                counts = Counter(tag for tag, _ in span)
                assert span[0][0] == "begin" and counts["begin"] == 1
                assert counts["column"] == counts["bounds"] == 20
                assert counts["kernel"] == counts["save"]
                if n < 3:
                    assert counts["kernel"] == 20
                # Group column setup, lookup, kernel, save and SRAM copy.
                work = sum(
                    t1 - t0
                    for (tag, t0), (_, t1) in zip(span, span[1:])
                    if tag in ("column", "kernel", "save")
                )
                yield (
                    ("cold" if n < 2 else "fill" if n == 2 else "reuse"),
                    20 - counts["kernel"],
                    work,
                    span[-1][1] - span[0][1],
                )
                start = stop + 1
            assert start == len(events)
    finally:
        gb.stop(save=False)


def run():
    if not __debug__:
        raise RuntimeError("Enable assertions for timing checks")
    base = BEFORE.read_bytes()
    assert sha256(base).hexdigest() == PIN
    cases = [s for s in shots()[0] if s.background]
    assert len(cases) == 123
    rows = []
    for name, rom in (
        ("before", base),
        ("four", link(base, turns=False)),
        ("eight", link(base)),
    ):
        if name == "eight":
            assert rom == (OUT / "both.gbc").read_bytes()
        result = list(measure(rom, cases))
        for group in ("cold", "fill", "reuse"):
            hits, cycles, total = zip(*(row[1:] for row in result if row[0] == group))
            assert len(hits) == (246 if group == "cold" else 123)
            row = dict(
                build=name,
                group=group,
                draws=len(hits),
                rays=len(hits) * 20,
                hits=sum(hits),
                column_through_save=round(mean(cycles), 2),
                raster=round(mean(total), 2),
                sha256=sha256(rom).hexdigest(),
            )
            print(row, flush=True)
            rows.append(row)
    with (OUT / "turns.csv").open("w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


if __name__ == "__main__":
    run()
