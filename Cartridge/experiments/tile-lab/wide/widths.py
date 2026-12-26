"""Build, replay and compare the exact same camera selection at all four widths."""

import hashlib
import sys

import numpy as np
from cartridges import encode
import check_link
import command_views
import compare_widths
import linker
import precompute
from precompute import BASE, OUT, WIDTHS, load, save
import timing

FOLDER = OUT / "full"


def pack(widths):
    rows = load(FOLDER)
    sizes = []
    for w in widths:
        planes = np.load(FOLDER / f"maps{w}.npy")
        data, stats = encode(rows, planes)
        print(w, stats, flush=True)
        (OUT / f"dense{w}.gbc").write_bytes(data)
        sizes.append(
            dict(
                width=w,
                **{k: v for k, v in stats.items() if k not in ("hit", "miss")},
                size=len(data),
                sha256=hashlib.sha256(data).hexdigest(),
            )
        )
    save("dense-sizes", sizes)


def check(widths):
    check_link.check_identity()
    rows = load(FOLDER)
    for w in widths:
        data = (OUT / f"dense{w}.gbc").read_bytes()
        planes = np.load(FOLDER / f"maps{w}.npy")
        result = {"width": w}
        for fn, args in (
            (check_link.check_transitions, (data, rows)),
            (check_link.check_modes, (data,)),
            (check_link.check_entries, (data, rows, planes)),
        ):
            result.update(fn(*args))
            print(result, flush=True)
        save(f"dense-check{w}", [result])
        save(f"dense-missions{w}", list(check_link.missions(data)))


if __name__ == "__main__":
    OUT.mkdir(exist_ok=True, parents=True)
    if not __debug__:
        raise RuntimeError("Enable runtime checks before linking ROM data")
    linker.verify_base(BASE.read_bytes())
    mode = sys.argv[1]
    widths = tuple(map(int, sys.argv[2:])) or WIDTHS
    if any(i not in WIDTHS for i in widths):
        raise ValueError(widths)
    names = ["before"] + ["dense" + str(i) for i in widths]
    if mode == "build":
        rows = command_views.collect(precompute.collect(), expand=True)
        precompute.dump(rows, FOLDER)
        precompute.project(widths, rows, FOLDER)
        pack(widths)
    elif mode == "pack":
        pack(widths)
    elif mode == "check":
        check(widths)
    elif mode == "time":
        save("dense-timing", [r for n in names for r in timing.run(n)])
    elif mode == "compare":
        for w in widths:
            compare_widths.LABELS["dense" + str(w)] = compare_widths.LABELS[
                "w" + str(w)
            ]
        compare_widths.run(names, "dense-")
    elif mode == "motion":
        import replay_wide

        rows = load(FOLDER)
        replay_wide.history({"dense": rows})
        replay_wide.run(rows)
    else:
        raise ValueError(mode)
