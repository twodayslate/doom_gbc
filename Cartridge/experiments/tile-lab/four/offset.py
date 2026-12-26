"""Repeat the same turn 32 map units ahead to measure coverage falloff."""

from matrix import OUT, VIEW_SHARED, camera, measure, save, depth, delta


def test(data, tag, keys, observe):
    c = camera(data)
    count = [0] * 3
    try:
        gb = c.view(1856, 1584, 192, VIEW_SHARED)
        if observe:
            for i, where in enumerate([depth.BSP, depth.HIT, (249, delta.HIT)]):
                if i == 1 and tag not in ("D", "CD", "P", "SECD", "SEP"):
                    continue
                if i == 2 and tag not in ("C", "CD", "P", "SECD", "SEP"):
                    continue

                def record(n):
                    count[n] += 1

                gb.hook_register(*where, record, i)
        result = measure(gb, keys, 300)
        assert result["frames"] == 300 and not result["overflow"]
        return result, count
    finally:
        c.gb.stop(save=False)


if __name__ == "__main__":
    rows = []
    for tag in ["stock", "S", "E", "C", "D", "SECD", "P", "SEP"]:
        data = (OUT / (tag + ".gbc")).read_bytes()
        for keys in [["right"], ["right", "a"]]:
            row, _ = test(data, tag, keys, False)
            again, (bsp, d, c) = test(data, tag, keys, True)
            assert row == again
            rows.append(
                dict(
                    trial=tag,
                    keys="+".join(keys),
                    **row,
                    bsp=bsp,
                    depth=d,
                    compressed=c,
                )
            )
            print(tag, keys, row["world_fps"], bsp, d, c)
    save(rows, "offset.csv")
