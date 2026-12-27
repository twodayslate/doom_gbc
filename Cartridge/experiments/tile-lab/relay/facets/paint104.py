"""Exercise the terminal brush with every stripe length and both page layouts."""

from collections import Counter
from hashlib import sha256
from unittest.mock import patch
from bench104 import BEFORE, OUT, PIN
from columns102 import save
import paint96


def main():
    if not __debug__:
        raise RuntimeError("Brush comparisons require assertions")
    old, new = BEFORE.read_bytes(), (OUT / "both.gbc").read_bytes()
    assert sha256(old).hexdigest() == PIN
    # v103 takes the starting row in B. v104 retains that row in E and
    # the floor delta in D from projection. Supply both calling conventions.
    boot = paint96.BOOT.replace(
        ".terminal\n    ldh a,[$ffa1]",
        ".terminal\n    ld e,b\n    ld a,[$d800]\n    sub 64\n    ld d,a\n    ldh a,[$ffa1]",
    )
    assert boot != paint96.BOOT
    counts = Counter()
    with (
        patch.object(paint96, "BOOT", boot),
        paint96.worker(old, "$4d00") as reference,
        paint96.worker(new, "$4d00") as trial,
    ):
        for key in paint96.cases():
            group, base, row, size, *_ = key
            if group == "pair":
                continue  # This calls the shared brush, unchanged in v104.
            ref = reference(*key)
            result = trial(*key)
            lo = base - 0xC0 + row
            hi = lo + size
            assert ref == result, (key, ref[lo:hi], result[lo:hi])
            assert ref[:lo] == paint96.GUARD[:lo] and ref[hi:] == paint96.GUARD[hi:]
            assert max(ref[lo:hi]) < 16
            counts[group, lo < 64 < hi] += 1
    digest = sha256(new).hexdigest()
    save(
        OUT / "paint-checks.csv",
        [
            dict(
                group=group,
                crosses_page=int(page),
                cases=n,
                compared_bytes=n * len(paint96.GUARD),
                sha256=digest,
            )
            for (group, page), n in sorted(counts.items())
        ],
    )
    print(sum(counts.values()), "terminal fills matched")


if __name__ == "__main__":
    main()
