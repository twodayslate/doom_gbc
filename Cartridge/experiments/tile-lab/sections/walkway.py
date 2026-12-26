"""Fill the entire walkway yaw sweep with actual LCD captures, including misses."""

import numpy as np
from capture90 import ROM, VIEW_SHARED
from measure90 import camera
import depth
import liquid
import samples
from trial import OUT, PRIOR, save


def sweep(data, paired):
    c = camera(data)
    gb = c.gb
    hits = []
    lcd = []
    try:
        seen = []
        if paired:
            gb.hook_register(*depth.HIT, lambda _: seen.append(True), None)
        for yaw in range(256):
            seen.clear()
            c.view(3824, 1278, yaw, VIEW_SHARED, hidden=range(c.m.objects))
            gb.tick(6, True)
            gb.memory[0xFF40] &= ~2
            gb.tick(1, True)
            lcd.append(gb.screen.ndarray[:112, :, :3].copy())
            hits.append(bool(seen))
    finally:
        gb.stop(save=False)
    return np.array(lcd), np.array(hits)


def run():
    rows, _, _ = samples.load()
    path = sorted((p, h) for p, h in samples.poses(rows) if p[:2] == (3824, 1278))
    assert [p[2] for p, h in path] == list(range(256))
    mask = liquid.coverage(path)[..., 0] >= 2
    report = []
    for tag, rom in [
        ("P", PRIOR),
        ("expanded", OUT / "expanded.gbc"),
        ("stock", ROM),
        ("live", OUT / "live.gbc"),
    ]:
        if tag == "live" and not rom.exists():
            continue
        lcd, hits = sweep(rom.read_bytes(), tag in ("P", "expanded"))
        assert hits.sum() == {"P": 5, "expanded": 21, "stock": 0, "live": 0}[tag]
        np.savez_compressed(OUT / f"path-{tag}.npz", lcd=lcd, hits=hits)
        r, g, b = lcd.astype("i2").transpose(3, 0, 1, 2)
        # Require actual color separation from both other channels.
        green = (g >= 40) & (g - r >= 24) & (g - b >= 24)
        actual = (green & mask).sum((1, 2))
        for title, ix in [
            ("all", np.ones(256, "?")),
            ("cached", hits),
            ("uncached", ~hits),
        ]:
            if not ix.any():
                continue
            result = dict(
                trial=tag,
                draw=title,
                angles=int(ix.sum()),
                green_visible=int((actual[ix] > 0).sum()),
                reference_mask=int(mask[ix].sum()),
                green_in_mask=int(actual[ix].sum()),
                recall=round(100 * actual[ix].sum() / mask[ix].sum(), 3),
                precision=round(100 * actual[ix].sum() / green[ix].sum(), 3)
                if green[ix].any()
                else "",
            )
            print(result, flush=True)
            report.append(result)
        save(report, "walkway.csv")


if __name__ == "__main__":
    run()
