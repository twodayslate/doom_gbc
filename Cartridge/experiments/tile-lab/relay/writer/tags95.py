"""Break down the original writer on the 123 forced grid views.

Only the pinned baseline gets internal probes. The second baseline run and
the candidate use identical entry and return hooks. Each row of writer-costs
measures one interval, including any interrupt or stall in that interval.
Cell costs stop at the address advance. Its time is listed separately.
"""

from collections import Counter
from hashlib import sha256
from statistics import mean

import bench93
import bench95
import build93
from compile_relay import PAGE
import expand
from measure90 import VIEW_SHARED, camera, shots

BANK, START, END = 118, 0x4000, 0x4430
KINDS = ("static", "wall", "deck", "join", "edge", "mirror", "normal")


def classify(y, tag, solid, deck):
    """Follow strip93.asm's original dispatch, including its wall threshold."""
    if tag < (66 if solid else 121):
        return "static"
    if tag < 121:
        return "wall"
    if tag == 142:
        return "join"
    if tag < 144:
        return "edge"
    if (y < 4 or y >= 10) and deck[tag] == 0:
        return "deck"
    if y in (8, 9) and 148 <= tag <= 206 and tag not in (151, 152):
        return "mirror"
    return "normal"


def baseline_probes(rom):
    code, symbols = build93.assemble(True, True)
    stop = symbols["WriterEnd"][1]
    assert (
        code[PAGE + START : PAGE + stop] == rom[BANK * PAGE : (BANK - 1) * PAGE + stop]
    )
    # LD A,[DE] / CP H / JR C starts each of the unrolled rows.
    rows = [
        pc
        for pc in range(START, stop)
        if code[PAGE + pc : PAGE + pc + 3] == bytes.fromhex("1a bc 38")
    ]
    assert len(rows) == 14
    yield symbols["Writer.next"][1], "select"
    for y, pc in enumerate(rows):
        yield pc, y
        yield symbols[f"Writer.advance{y}"][1], "advance"


def capture(rom, cases, detailed=False):
    c = camera(rom)
    gb, m = c.gb, c.gb.memory
    m[expand.BANK, expand.DIRECTORY : expand.DIRECTORY + 512] = bytes(512)
    events, inputs, outputs, errors = [], [], [], []
    draws = {}

    def plane(base):
        return b"".join(bytes(m[row : row + 20]) for row in range(base, base + 448, 32))

    def probe(label):
        try:
            # An interrupt can return to the same unexecuted instruction.
            # Keep its first timestamp so the interrupt is counted once.
            if events and events[-1][0] == label:
                return
            events.append((label, gb._cycles()))
            if label == "entry":
                inputs.append((plane(0xD000), bytes(m[0xD4E0:0xD4F4])))
            elif label == "exit":
                outputs.append((plane(0xD000), plane(0xD200)))
        except Exception as error:
            errors.append(error)

    try:
        gb.hook_register(BANK, START, probe, "entry")
        gb.hook_register(BANK, END, probe, "exit")
        if detailed:
            for pc, label in baseline_probes(rom):
                gb.hook_register(BANK, pc, probe, label)
        for s in cases:
            events.clear()
            inputs.clear()
            outputs.clear()
            x, y, yaw = s.camera[:3]
            c.view(x - c.m.ox, c.m.oy - y, yaw, VIEW_SHARED, opened=s.opened)
            if errors:
                raise errors[0]
            assert m[0xFF4D] & 128
            assert len(inputs) == len(outputs) == 2, s.name
            stride = 2 + (20 * 29 if detailed else 0)
            assert len(events) == 2 * stride, (s.name, len(events))
            for i in range(2):
                trace = events[i * stride : (i + 1) * stride]
                assert trace[0][0] == "entry" and trace[-1][0] == "exit"
                dt = trace[-1][1] - trace[0][1]
                draws[s.name, i] = (inputs[i], outputs[i], dt, trace)
    finally:
        gb.stop(save=False)
    return draws


def run(folder=bench95.OUT):
    cases = [s for s in shots()[0] if s.background]
    assert len(cases) == 123
    counts, costs, rows, tags = (Counter() for _ in range(4))
    columns, shaded = Counter(), Counter()
    builds = []
    with bench95.settings(folder), bench93.experiment():
        baseline = bench95.BEFORE.read_bytes()
        deck = baseline[(BANK - 1) * PAGE + 0x4B00 : (BANK - 1) * PAGE + 0x4C00]
        details = capture(baseline, cases, True)
        assert len(details) == 246
        for name, path in bench93.ROMS.items():
            rom = path.read_bytes()
            actual = capture(rom, cases)
            assert details.keys() == actual.keys()
            for key, (inp, out, cycles, _) in actual.items():
                assert (inp, out) == details[key][:2], (name, key)
                if name == "before":
                    assert cycles == details[key][2], ("probe timing", key)
            builds.append(
                dict(
                    build=name,
                    sha256=sha256(rom).hexdigest(),
                    draws=len(actual),
                    mean_writer_cycles=round(
                        mean(draw[2] for draw in actual.values()), 2
                    ),
                )
            )
        for (data, faces), _, _, trace in details.values():
            x = -1
            walls = [0] * 20
            reads_shade = [False] * 20
            for (label, t), (_, end) in zip(trace, trace[1:]):
                if label == "select":
                    x += 1
                    label = "solid_select" if faces[x] else "partial_select"
                elif isinstance(label, int):
                    tag = data[20 * label + x]
                    kind = classify(label, tag, faces[x], deck)
                    rows[label, kind] += 1
                    tags[tag, kind] += 1
                    walls[x] += kind == "wall"
                    # .edge reads Shade on every cap and on tags >= 137.
                    if kind == "edge" and (faces[x] or tag >= 137):
                        reads_shade[x] = True
                    label = kind
                counts[label] += 1
                costs[label] += end - t
            assert x == 19
            columns.update(walls)
            shaded.update(n for n, reads in zip(walls, reads_shade) if reads)
        total = sum(costs.values())
        assert total == sum(draw[2] for draw in details.values())
        assert (
            counts["advance"]
            == sum(tags.values())
            == sum(rows.values())
            == len(details) * 280
        )
        data = []
        for name, ticks in costs.most_common():
            row = dict(
                segment=name,
                count=counts[name],
                cycles_per_call=round(ticks / counts[name], 2),
                cycles_per_draw=round(ticks / len(details), 2),
                writer_pct=round(100 * ticks / total, 3),
            )
            data.append(row)
            print(name, counts[name], row["cycles_per_draw"], row["writer_pct"])
        bench93.grid.save("writer-costs", data)
        for field, stats in (("row", rows), ("tag", tags)):
            data = []
            for k in sorted({k for k, _ in stats}):
                row = {kind: stats[k, kind] for kind in KINDS}
                data.append({field: k, "cells": sum(row.values()), **row})
            bench93.grid.save("writer-" + field + "s", data)
        bench93.grid.save("writer-builds", builds)
        bench93.grid.save(
            "writer-columns",
            [
                dict(wall_cells=n, columns=columns[n], shade_read_columns=shaded[n])
                for n in range(15)
            ],
        )
        print(builds)


if __name__ == "__main__":
    run()
