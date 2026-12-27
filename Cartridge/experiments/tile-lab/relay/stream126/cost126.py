"""Re-run every combination with exactly two timing hooks per pass."""

from hashlib import sha256
from statistics import mean

import bands124
import build125
from build126 import OUT, PIN, TRIALS
from columns102 import save


def run():
    baseline = build125.TARGET.read_bytes()
    assert sha256(baseline).hexdigest() == PIN
    reference, before = bands124._sample(baseline)
    rows = []
    for name in TRIALS:
        image = (OUT / f"{name}.gbc").read_bytes()
        samples, cycles = bands124._sample(image)
        assert samples == reference and len(cycles) == len(before) == 246
        rows.append(
            dict(
                variant=name,
                sha256=sha256(image).hexdigest(),
                draws=len(cycles),
                before=round(mean(before), 2),
                after=round(mean(cycles), 2),
                saved_pct=round(100 * (1 - sum(cycles) / sum(before)), 3),
                faster=sum(a > b for a, b in zip(before, cycles, strict=True)),
                slower=sum(a < b for a, b in zip(before, cycles, strict=True)),
                changed=0,
            )
        )
        print(name, rows[-1]["after"], flush=True)
    save(OUT / "cost.csv", rows)


if __name__ == "__main__":
    run()
