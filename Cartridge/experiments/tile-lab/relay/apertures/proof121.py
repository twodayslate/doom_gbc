"""Enforce the Hangar performance budget on the actual measured cartridge."""

from csv import DictReader
from hashlib import sha256
from statistics import mean

from build121 import OUT, PIN, TARGET
from check121 import TESTS, VERIFY
from columns102 import save
from lifts120 import POSES


def rows(name):
    with (OUT / f"{name}.csv").open() as f:
        return list(DictReader(f))


def check():
    digest = sha256(TARGET.read_bytes()).hexdigest()
    builds = {"before": PIN, "after": digest}
    assert {r["build"]: r["sha256"] for r in rows("builds")} == builds
    for test in (*TESTS, *VERIFY):
        checks = rows("check-" + test)
        assert checks and all(r["sha256"] == digest for r in checks), test
    assert int(rows("check-rays")[0]["single_rays"]) > 0
    static = rows("matched-static")
    assert len(static) == 246 and not any(int(r["changed_pixels"]) for r in static)
    ends = [r for r in rows("matched-lifts") if int(r["lift"]) in (0, 64)]
    assert len(ends) == 16 and not any(int(r["changed_pixels"]) for r in ends)
    expected = {(str(sector), str(side)) for sector in POSES for side in (0, 1)}
    metrics = []
    for name, mode, key in (
        ("approaches", "actors", "fps"),
        ("approaches", "isolated", "fps"),
        ("walk", "walk", "fps"),
        ("timing", "routes", "fps"),
    ):
        for tag, sha in builds.items():
            sample = [
                r
                for r in rows(name)
                if r["build"] == tag and r.get("mode", mode) == mode
            ]
            if name == "timing":
                assert len(sample) == 12 and all(
                    int(r["overflow"]) == 0 for r in sample
                )
            else:
                assert (
                    len(sample) == 8
                    and {(r["sector"], r["side"]) for r in sample} == expected
                )
                assert all(r["sha256"] == sha for r in sample)
            if name == "walk":
                assert all(int(r["advance"]) > 100 for r in sample)
            for field in (
                [key]
                if name == "walk"
                else [key, "lcd_fps" if name == "approaches" else "LCD_fps"]
            ):
                rates = [float(r[field]) for r in sample]
                if tag == "after":
                    assert min(rates) >= 10, (name, field, min(rates))
                metrics.append(
                    dict(
                        build=tag,
                        mode=mode,
                        measure=field,
                        runs=len(rates),
                        minimum=min(rates),
                        mean=round(mean(rates), 3),
                        maximum=max(rates),
                        sha256=sha,
                    )
                )
    save(OUT / "budget.csv", metrics)
    print("10 FPS budget passed", digest)


if __name__ == "__main__":
    check()
