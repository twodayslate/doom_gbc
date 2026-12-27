"""Vary scheduling on the new grid code using v115 artwork."""

from concurrent.futures import ProcessPoolExecutor
from unittest.mock import patch
from columns102 import save
from build116 import OUT, BEFORE, cpu, pace
import trials114


def test(spec):
    rom = pace(cpu(BEFORE.read_bytes()), spec)
    with patch.object(trials114, "parts", lambda *a: rom):
        ok, fail = trials114.validate(spec)
    return ok or fail


def matrix():
    for a, i in [(105, 120), (107, 120), (105, 122), (105, 118), (110, 118)]:
        for e in (94, 96, 100):
            yield ("wrgsc", 112, e, 110, 108, a, i)
    for v in (104, 106, 108, 110, 112):
        for p in (108, 110, 112):
            yield ("wrgsc", 112, 96, p, v, 105, 120)
    for d in (108, 110, 114, 116, 118):
        for e in (96, 100):
            yield ("wrgsc", d, e, 110, 108, 105, 120)


if __name__ == "__main__":
    with ProcessPoolExecutor(4) as pool:
        rows = list(pool.map(test, dict.fromkeys(matrix())))
    save(OUT / "schedules.csv", [r for r in rows if "continuous" in r])
    failed = [r for r in rows if "continuous" not in r]
    if failed:
        save(OUT / "schedules-failed.csv", failed)
