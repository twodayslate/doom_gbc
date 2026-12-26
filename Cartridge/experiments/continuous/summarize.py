"""Aggregate equal-duration routes, keeping changes and reversals separate."""

import csv
import sys
from project import OUT
from benchmarks import write_rows


def summarize(pairs):
    results = []
    all_rows = []
    all_reverse = []
    for normal, reverse in pairs:
        with (OUT / normal).open() as f:
            rows = list(csv.DictReader(f))
        with (OUT / reverse).open() as f:
            counts = {(r["name"], r["test"]): r for r in csv.DictReader(f)}
        all_rows.extend(rows)
        all_reverse.extend(counts.values())
        for name in dict.fromkeys(r["name"] for r in rows):
            for area in ("control", "sector"):
                q = [
                    r for r in rows if r["name"] == name and r["test"].startswith(area)
                ]
                assert len(q) == 6
                c = [counts[name, r["test"]] for r in q]
                assert all(r["ticks"] == "80" for r in q)

                def mean(k):
                    return round(sum(float(r[k]) for r in q) / len(q), 2)

                results.append(
                    dict(
                        build=name,
                        group=area,
                        scene_fps=mean("scene_fps"),
                        substantial_fps=mean("substantial_fps"),
                        max_ms=max(int(r["max_hold_ms"]) for r in q),
                        large_jumps=sum(int(r["large_jumps"]) for r in q),
                        avg_med_edge_px=mean("median_edge_px"),
                        reversals_pct=round(
                            100
                            * sum(int(r["reversals_5"]) for r in c)
                            / sum(int(r["changed_pixels"]) for r in c),
                            2,
                        ),
                        reverse_per_sec=round(
                            sum(float(r["reversal_pixels_per_s_5"]) for r in c) / len(c)
                        ),
                    )
                )
    write_rows(OUT / "continuous-all-changes.csv", all_rows)
    write_rows(OUT / "continuous-all-reversals.csv", all_reverse)
    write_rows(OUT / "continuous-summary.csv", results)
    print((OUT / "continuous-summary.csv").read_text())


if __name__ == "__main__":
    args = sys.argv[1:]
    summarize(zip(args[::2], args[1::2], strict=True))
