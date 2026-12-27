"""Compare controller-driven firefights at the same first simulation command.

Keep the publisher, simulator, input queue and buttons untouched. Loading can
finish on a different refresh after a cache optimization. Wait 0..16 actual
LCD refreshes before pressing the same keys to pair the first common starts.
"""

from collections import defaultdict
from hashlib import sha256
from unittest.mock import patch
from build115 import BEFORE, OUT, PIN
from columns102 import save
from verifyinputs98 import first_key
import verifyinputs98 as inputs


def record(rom, route, delay):
    original = inputs.measure

    def measure(game, buttons, n):
        if delay:
            game.tick(delay, True)
        return original(game, buttons, n)

    with patch.object(inputs, "measure", measure):
        result, trace, _ = inputs.stream(rom, route, 0)
    assert not result["overflow"] and result["end_mode"] == 1
    return first_key(trace), result, trace


def main():
    a, b = BEFORE.read_bytes(), (OUT / "both.gbc").read_bytes()
    assert __debug__ and sha256(a).hexdigest() == PIN
    rows = []
    for route in ("combat", "combat-offset"):
        launches = []
        for rom in (a, b):
            attempts = defaultdict(list)
            for d in range(17):
                i, result, trace = record(rom, route, d)
                attempts[i].append((d, result, trace))
            launches.append(attempts)
        old, new = launches
        common = sorted(old.keys() & new.keys())
        assert len(common) >= 6
        for i in common:
            # Earliest actual button press reaching each common start.
            d, r, x = old[i][0]
            e, s, y = new[i][0]
            n = min(len(x), len(y))
            assert x[:n] == y[:n], (route, i, n)
            rows.append(
                dict(
                    route=route,
                    first_tic=i,
                    before_delay=d,
                    after_delay=e,
                    matched=n,
                    before_fps=r["world_fps"],
                    after_fps=s["world_fps"],
                    before_health=r["hp_end"],
                    after_health=s["hp_end"],
                    before_ammo_ms=r["first_ammo_drop_ms"],
                    after_ammo_ms=s["first_ammo_drop_ms"],
                    before_shots=r["shots"],
                    after_shots=s["shots"],
                    sha256=sha256(b).hexdigest(),
                )
            )
    save(OUT / "paired-starts.csv", rows)
    print(len(rows), "controller pairs matched all common ticks")


if __name__ == "__main__":
    main()
