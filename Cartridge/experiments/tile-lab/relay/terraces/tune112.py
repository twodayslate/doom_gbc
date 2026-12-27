"""Check floor-drop timing against the live grid and lookup display windows."""

from concurrent.futures import ProcessPoolExecutor
from trials112 import evaluate, save, OUT

if __name__ == "__main__":
    tests = [
        ("d", 102, 76, 114, 104, grid, lookup)
        for lookup in (98, 96, 100, 104, 106, 110)
        for grid in (110, 116, 119, 122, 124, 126, 128, 130)
    ]
    with ProcessPoolExecutor(6) as pool:
        save(OUT / "deadlines.csv", list(pool.map(evaluate, tests)))
    tests = [
        ("d", d, 76, poll, 104, grid, lookup)
        for d in (100, 102)
        for poll in (107, 111, 113, 115)
        for grid, lookup in (
            (122, 100),
            (128, 100),
            (124, 104),
            (128, 104),
            (128, 102),
            (126, 101),
        )
    ]
    with ProcessPoolExecutor(6) as pool:
        save(OUT / "refined.csv", list(pool.map(evaluate, tests)))
    tests = [
        ("d", 102, 76, poll, 104, grid, lookup)
        for poll in (105, 107, 108, 109, 110, 112, 114)
        for grid, lookup in (
            (122, 102),
            (124, 102),
            (125, 100),
            (127, 101),
            (129, 102),
            (127, 103),
        )
    ]
    with ProcessPoolExecutor(6) as pool:
        save(OUT / "nearby.csv", list(pool.map(evaluate, tests)))
