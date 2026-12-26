"""Measure the extra paired cache builds independently of the 16 single-factor trials."""

import hashlib
import numpy as np
import paired
from matrix import (
    CONTROLS,
    OUT,
    actor_checks,
    build,
    capture,
    metrics,
    play,
    save,
    speed,
)


def run():
    results = []
    routes = []
    baseline = np.load(OUT / "stock.npz")["lcd"]
    for tag, partner in [("P", "C"), ("SEP", "SEC")]:
        b = bytearray(build(partner))
        paired.apply(b)
        b[334:336] = bytes(2)
        b[334:336] = (sum(b) & 65535).to_bytes(2, "big")
        data = bytes(b)
        (OUT / (tag + ".gbc")).write_bytes(data)
        d = capture(False, data)
        rgb = np.array(d["lcd"])
        np.testing.assert_array_equal(rgb, np.load(OUT / (partner + ".npz"))["lcd"])
        ref = np.load(OUT / "reference.npz")
        np.testing.assert_array_equal(
            np.asarray(d["poses"])[:, :5], ref["poses"][:, :5]
        )
        np.savez(OUT / (tag + ".npz"), lcd=rgb, actor=actor_checks(data, False))
        record = dict(
            trial=tag,
            **metrics(rgb, ref["pc"], ref["edges"]),
            changed=int((rgb != baseline).any((1, 2, 3)).sum()),
        )
        for route, keys in CONTROLS:
            row, _ = play(data, partner + "D", route, keys)
            repeat, hits = play(data, partner + "D", route, keys, True)
            assert row == repeat
            assert 0 <= hits["depth"] - hits["compressed"] <= 1
            print(tag, route, row["world_fps"], hits, flush=True)
            routes.append(dict(trial=tag, route=route, **row, **hits))
            record[route] = row["world_fps"]
        record.update(forced=speed(data, 192), sha256=hashlib.sha256(data).hexdigest())
        results.append(record)
        print(record, flush=True)
    save(results, "paired_summary.csv")
    save(routes, "paired_controller.csv")


if __name__ == "__main__":
    run()
