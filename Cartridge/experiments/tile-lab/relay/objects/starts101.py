"""Start timed player input at successive LCD refreshes after camera readiness."""

import csv
from hashlib import sha256
from unittest.mock import patch
from bench101 import BEFORE, OUT, PIN
import verifyinputs98 as commands


def start(rom, delay):
    measure = commands.measure

    def delayed(gb, buttons, count):
        if delay:
            gb.tick(delay, True)
        return measure(gb, buttons, count)

    with patch.object(commands, "measure", delayed):
        result, trace, ready = commands.stream(rom, "combat", 0)
    assert result["end_mode"] == 1 and not result["overflow"]
    return dict(
        delay=delay,
        ready_tics=ready,
        first_tic=commands.first_key(trace),
        hp=result["hp_end"],
        ammo_ms=result["first_ammo_drop_ms"],
        turn_ms=result["first_yaw_change_ms"],
        fps=result["world_fps"],
        shots=result["shots"],
        sha256=sha256(rom).hexdigest(),
    )


if __name__ == "__main__":
    rom = BEFORE.read_bytes()
    assert __debug__ and sha256(rom).hexdigest() == PIN
    rows = []
    for label, data in (("before", rom), ("after", (OUT / "both.gbc").read_bytes())):
        for delay in range(12):
            rows.append(dict(build=label, **start(data, delay)))
    # Match the sampled command, not just the absolute LCD count.
    health = {}
    for row in rows:
        key = row["first_tic"]
        assert row["hp"] == health.setdefault(key, row["hp"]), row
    shared = set(r["first_tic"] for r in rows[:12]) & set(
        r["first_tic"] for r in rows[12:]
    )
    assert len(shared) >= 4
    with (OUT / "start-delay.csv").open("w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=rows[0], lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
