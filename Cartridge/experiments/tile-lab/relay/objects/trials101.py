"""Measure actors, weapon load, writer and the combination on the same workload."""

from concurrent.futures import ProcessPoolExecutor
import csv
from hashlib import sha256
from statistics import mean

from bench101 import BEFORE, OUT, PIN
from build101 import gun, height, alert, pacing
from compile_relay import PAGE, checksum
from frame98 import CASES
import picture101
import scan101
import writer101
import verifyqueue98


def trial(tag):
    data = BEFORE.read_bytes()
    assert sha256(data).hexdigest() == PIN
    features = tag.split("+")
    if "scan" in features:
        data = scan101.patch(data)
    if "height" in features:
        data = height(data)
    if "atlas" in features:
        data = picture101.patch(data)
    if "gun" in features:
        raw = bytearray(gun(data))
        addr = 240 * PAGE
        for label, start, end in (("count", 0x46C2, 0x46D4), ("rows", 0x4694, 0x469A)):
            if label not in features:
                raw[addr + start : addr + end] = data[addr + start : addr + end]
        data = checksum(raw)
    if "writer" in features:
        data = writer101.patch(data)
    return data


def measure(tag):
    data = trial(tag.split("@")[0])
    d, e, w, c = 72, 48, 0, 2
    if "+hearing" in tag:
        data = alert(data)
    if "@" in tag:
        d, e, w, c = map(int, tag.split("@")[1].split("/"))
        data = pacing(data, d, e, w, c)
    results = [verifyqueue98.check(data, r, True, d, e, weapon_window=w) for r in CASES]
    routes = {v["route"]: v["fps"] for v in results}
    row = dict(
        variant=tag,
        mean=round(mean(routes[k] for k in CASES[6:]), 4),
        **routes,
        queued=sum(r["queued"] for r in results),
        late=sum(r["late_pages"] for r in results),
        missed=sum(r["missed_blanks"] for r in results),
        worst=max(r["max_missed"] for r in results),
        hold=max(r["hold_ms"] for r in results),
        **{
            r["route"] + "_ms": r["first_ammo_ms"]
            for r in results
            if r["first_ammo_ms"]
        },
        sha256=sha256(data).hexdigest(),
    )
    print(
        tag,
        row["mean"],
        row["combat-offset"],
        row["worst"],
        row["missed"],
        row["combat_ms"],
        row["combat-offset_ms"],
        flush=True,
    )
    return row


if __name__ == "__main__":
    mid = "scan+height+atlas"
    full = mid + "+gun+count+rows"
    cases = [
        "base",
        "writer",
        "scan",
        "height",
        "scan+height",
        mid,
        "gun+count+rows",
        full,
        "scan+height+writer",
        "scan+height+gun+count+rows+writer",
        mid + "+writer",
    ] + [
        mid + "+gun" + variant + "+writer"
        for variant in ("", "+count", "+rows", "+count+rows")
    ]
    combat = full + "+writer+hearing"
    cases.append(combat)
    # Scanline deadline / extra command budget / weapon window / AI sample age.
    cases.extend(
        combat + "@" + cfg
        for cfg in (
            "24/12/0/2",
            "48/24/0/2",
            "56/40/0/2",
            "60/40/0/2",
            "64/48/0/2",
            "72/48/0/1",
            "72/48/1/1",
            "72/48/2/2",
            "72/48/3/1",
            "60/40/2/1",
            "64/48/2/1",
            "65/48/2/1",
            "68/48/2/1",
            "70/48/2/1",
            "72/48/2/1",
        )
    )
    OUT.mkdir(parents=True, exist_ok=True)
    with ProcessPoolExecutor(4) as pool:
        rows = list(pool.map(measure, cases))
    assert rows[-1]["sha256"] == sha256((OUT / "both.gbc").read_bytes()).hexdigest()
    with (OUT / "object-trials.csv").open("w", newline="") as stream:
        w = csv.DictWriter(stream, fieldnames=rows[0], lineterminator="\n")
        w.writeheader()
        w.writerows(rows)
