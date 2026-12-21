"""Check drop insertion at the instant a real kill invalidates contacts.

Run the same map 3 fight with a normal table, then with a full table
having a free slot inside or outside the active list.
"""

import math
from pathlib import Path
import struct
import sys

from benchmark_combat import Camera, Mission, Wad, encounter
from command_history import symbols_for


def run_case(rom, scenario):
    data = rom.read_bytes()
    sym = symbols_for(rom)
    m = Mission(
        data, Wad(Path("build/optimization-lab/round4/geometry-fixture.wad")), 3
    )
    i, _, x, y, _ = encounter(m)
    tx, ty = m.actors[i][:2]
    yaw = round(math.atan2(ty - y, tx - x) * 256 / math.tau) % 256
    c = Camera(data, m, 3, sound=True, readiness_refreshes=900)
    try:
        gb = c.view(x, y, yaw, 5)
        r = gb.memory

        def count():
            return r[0xC102] + 256 * r[0xC103]

        def lists():
            active = r[0xC271] + 256 * r[0xC272]
            keep = r[4, 0xD8FF]

            def ids(i, n):
                return (
                    list(
                        struct.unpack(
                            f"<{n}H",
                            bytes(r[4, 0xD900 + 2 * i : 0xD900 + 2 * i + 2 * n]),
                        )
                    )
                    if n
                    else []
                )

            return ids(0, active), None if keep == 255 else ids(active, keep)

        def chains():
            return (
                bytes(r[4, 0xDA80:0xDC00]),
                bytes(r[4, 0xDE10:0xDFFF]),
                r[4, 0xDFFF],
                bytes(r[4, 0xD8F8:0xD8FA]),
                r[4, 0xD8FD],
            )

        def kind(k):
            return r[4, 0xD004 + k * 6]

        slot = None
        events = []
        failures = []
        prepared = False
        refreshes = 0

        def hit(_):
            nonlocal slot, before, short, original, prepared, refreshes
            if failures or events:
                return
            try:
                before, short = lists()
                original = chains()
                refreshes = 0
                if not prepared or (scenario == "inside" and slot not in before):
                    n = count()
                    assert before == sorted(set(before)) and short is not None
                    slot = n
                    if scenario != "fresh":
                        # Inert, distant rows. Leave one vacant slot in a full table.
                        slot = next(
                            k
                            for k in range(n)
                            if ((k in before) == (scenario == "inside"))
                            and 6 <= kind(k) < 20
                            and k < before[-1]
                        )
                        for k in range(380):
                            if k >= n or kind(k) == 255:
                                r[4, 0xD000 + k * 6 : 0xD006 + k * 6] = [
                                    0,
                                    0,
                                    0,
                                    9,
                                    8,
                                    0,
                                ]
                        r[4, 0xD004 + slot * 6] = 255
                        r[0xC102:0xC104] = [124, 1]
                    prepared = True
            except Exception as e:
                failures.append(repr(e))

        def refresh(_):
            nonlocal refreshes
            refreshes += 1

        def observe(_):
            if not prepared or failures or events:
                return
            if scenario == "fresh" and count() == slot:
                return
            if kind(slot) == 255:
                return
            try:
                after, newshort = lists()
                assert (slot in before) == (scenario == "inside")
                assert kind(slot) in (6, 13) and r[4, 0xD005 + slot * 6] == 2
                assert after == sorted(set(before + [slot])), (slot, before, after)
                assert r[4, 0xD8FA] + 256 * r[4, 0xD8FB] == len(after)
                assert not refreshes and chains() == original, (refreshes, slot)
                if scenario == "fresh":
                    assert newshort == short + [slot], (short, newshort)
                else:
                    assert newshort is None
                events.append((slot, kind(slot), len(before), len(after)))
            except Exception as e:
                failures.append(repr(e))

        before = short = original = None
        for name, cb in [
            ("_monster_hit_from", hit),
            ("_invalidate_contacts", observe),
            ("_refresh_active", refresh),
        ]:
            a = sym[name]
            gb.hook_register(a >> 16, a & 65535, cb, None)
        for key in ("up", "a"):
            gb.button_press(key)
        for _ in range(240):
            gb.tick(1, True)
            if failures or events:
                break
        assert not failures and events, (scenario, failures, slot, count(), refreshes)
        print(scenario, "ID, type, before, after", events[0], flush=True)
    finally:
        c.gb.stop(save=False)


if __name__ == "__main__":
    for scenario in ("fresh", "inside", "outside"):
        run_case(Path(sys.argv[1]), scenario)
