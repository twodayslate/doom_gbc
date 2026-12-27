"""Check display timing variants, retaining rejected builds for diagnosis."""

from concurrent.futures import ProcessPoolExecutor
from hashlib import sha256
from trials113 import evaluate, save, OUT, source, build113


def validate(spec):
    try:
        return evaluate(spec), None
    except AssertionError as error:
        flags, d, e, p, v, g, lut = spec
        detail = error.args[0] if error.args else None
        if not (
            isinstance(detail, tuple)
            and len(detail) == 4
            and detail[1] in ("flip", "flip2")
            and isinstance(detail[3], AssertionError)
            and detail[3].args == (0,)
        ):
            raise
        rom = build113.pace(source(flags), d, e, p, v, g, lut)
        return None, dict(
            flags=flags,
            poll=p,
            grid=g,
            lookup=lut,
            route=detail[0],
            event=detail[1],
            frame=detail[2],
            ly=0,
            sha256=sha256(rom).hexdigest(),
        )


def matrix(tests, name):
    with ProcessPoolExecutor(6) as pool:
        rows = list(pool.map(validate, tests))
    save(OUT / (name + ".csv"), [r for r, _ in rows if r])
    rejected = [r for _, r in rows if r]
    if rejected:
        save(OUT / (name + "-rejected.csv"), rejected)


def scan():
    return [
        (f, 102, 76, 114, 104, g, 103)
        for f in ("b", "bc", "bs", "bcs", "bfs", "bf", "bus", "bcus", "fs", "cs")
        for g in (122, 125, 127, 129, 131, 133)
    ]


def refine():
    return [
        (f, 102, 76, p, 104, g, k)
        for f in ("bcs", "fs", "bs", "bfs")
        for p in (107, 109, 112, 114)
        for g, k in ((127, 102), (126, 101), (128, 104), (130, 103), (124, 105))
    ]


# Each tuple is (poll line, column limit, lookup limit).
BOUNDARY_CASES = ((114, 125, 103), (109, 127, 102), (109, 126, 101), (109, 128, 104))
LIMITS = ((127, 103), (128, 104), (130, 103), (131, 103), (129, 102), (126, 100))


def transfer_tests(checks, renderers, variants, limits=LIMITS):
    return [
        ("bs" + f, 102, 76, p, 104, g, k) for f in checks for p, g, k in BOUNDARY_CASES
    ] + [
        (f + x, 102, 76, 114, 104, g, k)
        for f in renderers
        for x in variants
        for g, k in limits
    ]


def schedules():
    yield "scan", scan()
    yield "refine", refine()
    yield (
        "display",
        transfer_tests(("g", "v"), ("", "bcs", "fs", "bfs", "bs"), ("g", "v")),
    )
    yield (
        "admission",
        transfer_tests(
            ("l", "n", "vn"),
            ("", "fs", "bcs", "bfs", "bs"),
            ("l", "n", "vn"),
            LIMITS[:4],
        ),
    )
    yield (
        "confirm",
        transfer_tests(("x",), ("", "fs", "bcs", "bfs", "bs", "cs"), ("x", "vx")),
    )
    yield (
        "window-trials",
        [
            (f, 102, 76, p, 104, g, k)
            for f in ("bsx", "bcsx", "fsx", "bfsx")
            for p in (107, 113, 114)
            for g, k in (
                (128, 102),
                (129, 103),
                (130, 102),
                (131, 102),
                (128, 105),
                (132, 104),
            )
        ],
    )


if __name__ == "__main__":
    for name, tests in schedules():
        matrix(tests, name)
