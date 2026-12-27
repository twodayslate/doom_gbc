"""Compare the finalists on starting angles outside the tuning routes."""

from concurrent.futures import ProcessPoolExecutor
from hashlib import sha256
from unittest.mock import patch

from columns102 import save
from frame98 import CASES, ROUTES
from build115 import BEFORE, OUT, PIN, TIMING
from build114 import SELECT
from trials114 import queue
import sys
import stress108
import trace108
from verify113 import main as check_windows
import verify113
import bench115

FINALISTS = {"before": SELECT, "after": TIMING}


def sample(task):
    label, delta = task
    spec = FINALISTS[label]
    rom = (BEFORE if label == "before" else OUT / "both.gbc").read_bytes()
    digest = sha256(rom).hexdigest()
    rows = []
    for route in CASES:
        (x, y, a), keys, n = ROUTES[route]
        with patch.dict(ROUTES, {route: ((x, y, (a + delta) & 255), keys, n)}):
            item = queue(rom, route, *spec)
        rows.append(dict(build=label, delta=delta, **item, sha256=digest))
    print(label, delta, flush=True)
    return rows


def angles():
    with ProcessPoolExecutor(6) as pool:
        records = list(
            pool.map(
                sample, [(name, d) for name in FINALISTS for d in (-9, -6, -3, 3, 6, 9)]
            )
        )
    save(OUT / "angles.csv", [r for block in records for r in block])


def trace():
    """Replay identical game inputs, counting interior and clipped exits."""
    from build115 import native
    import build108

    outputs = []
    panels = {r: trace108.capture(BEFORE.read_bytes(), r) for r in CASES[6:]}
    rows = []
    for name, rom in [
        ("v114", BEFORE.read_bytes()),
        ("v115", (OUT / "both.gbc").read_bytes()),
    ]:
        labels = build108.native()[1] if name == "v114" else native("strips")[1]
        addresses = (
            [labels["Found.dryHit"], labels["Found.wetHit"]]
            if name == "v114"
            else [labels[k] for k in ("DryHit", "WetHit", "LastDry", "Wet.clip")]
        )

        frames, record = trace108.replay(name, rom, panels, solid_sites=addresses)
        rows.extend(record)
        outputs.append(frames)
    assert outputs[0] == outputs[1]
    save(OUT / "shore-trace.csv", rows)


if __name__ == "__main__":
    assert __debug__ and sha256(BEFORE.read_bytes()).hexdigest() == PIN
    choice = sys.argv[1] if len(sys.argv) > 1 else "windows"
    if choice == "angles":
        angles()
    elif choice == "stress":
        with patch.multiple(stress108, BEFORE=BEFORE, OUT=OUT, PIN=PIN):
            stress108.main()
    elif choice == "trace":
        trace()
    else:
        assert choice == "windows"
        with patch.multiple(
            verify113,
            BEFORE=BEFORE,
            OUT=OUT,
            PIN=PIN,
            check_layout=bench115.check_layout,
        ):
            check_windows()
