"""Exercise the compiled optics ROM through the joypad and rendered display."""

import json
from pathlib import Path
from statistics import mean
from PIL import Image, ImageDraw, ImageFont
from pyboy import PyBoy
from calibrate import OUT


def press(g, key):
    g.button(key, delay=2)
    g.tick(11, True)


def targets(g):
    oam = bytes(g.memory[0xFE00:0xFE30])
    return [oam[i + 1] if oam[i] else None for i in (0, 16, 32)]


def center_visible(g):
    # All other objects are outside the middle third of this view.
    r = g.screen.ndarray[38:78, 60:100, :3].astype(int)
    light = (r[:, :, 0] > 220) & (r[:, :, 2] < 140)
    return bool(light.any())


def pan_test(g, old):
    press(g, "start")
    if old:
        press(g, "a")
    for _ in range(16):
        press(g, "left")
    errors = []
    paired = []
    for step in range(-16, 17):
        if step != -16:
            press(g, "right")
        scroll = g.memory[0xFF43]
        assert scroll == 48 + 5 * step // 2, (step, scroll)
        for i, actual in enumerate(targets(g)):
            expect = 72 + 56 * i - scroll
            if (i == 1 and old) or expect < 8 or expect > 152:
                continue
            assert actual is not None
            # Verify the target core in the actual framebuffer too.
            r, gc, b = map(int, g.screen.ndarray[54 if i == 1 else 61, actual, :3])
            assert r > 210 and gc > 155 and b < 160, (step, i, actual, r, gc, b)
            errors.append(abs(actual - expect))
            if i != 1:
                paired.append(abs(actual - expect))
    return dict(
        checked=len(errors),
        max_px=max(errors),
        mean_px=round(mean(errors), 3),
        outer_count=len(paired),
        outer_max_px=max(paired),
        outer_mean_px=round(mean(paired), 3),
    )


def distance_test(g, old, blocked):
    press(g, "start")
    if old:
        press(g, "a")
    if blocked:
        press(g, "b")
    for _ in range(6):
        press(g, "down")
    for z in range(400, 127, -8):
        if z != 400:
            press(g, "up")
        expected = z <= (176 if old else 352) and (not blocked or z <= 192)
        assert center_visible(g) == expected, (old, blocked, z, targets(g))
        assert (targets(g)[1] is not None) == expected
    return 35


def comparison(g):
    def font(size):
        for path in [
            "/System/Library/Fonts/Supplemental/Arial Bold.ttf",
            "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
        ]:
            if Path(path).exists():
                return ImageFont.truetype(path, size)
        return ImageFont.load_default(size=size)

    panel = Image.new("RGB", (1344, 624), "#0c111c")
    d = ImageDraw.Draw(panel)
    d.text((22, 14), "Projection check    /    352 units", font=font(26), fill="#edf2fa")
    d.text(
        (1321, 21),
        "Native GBC frames     ·     4× scale",
        anchor="ra",
        font=font(18),
        fill="#adbbcb",
    )
    for i, label in enumerate(
        ["Perspective sprites    /    Short cutoff", "Angular sprites    /    Size-based cutoff"]
    ):
        press(g, "start")
        if i == 0:
            press(g, "a")
        assert targets(g) == ([31, None, 129] if i == 0 else [24, 80, 136])
        shot = g.screen.image.convert("RGB")
        shot.save(OUT / ("baseline.png" if i == 0 else "angular.png"))
        x = 24 + 656 * i
        d.text((x, 58), label, font=font(22), fill="#60e9d3" if i else "#bdc8d8")
        panel.paste(shot.crop((0, 0, 160, 112)).resize((640, 448), 0), (x, 100))
        d.text(
            (x, 569),
            [
                "Outer targets are 7 px inward. Center is culled.",
                "All three targets line up with the cyan guides.",
            ][i],
            font=font(21),
            fill="#e6ebf0",
        )
    panel.save(OUT / "comparison.png")


def main():
    g = PyBoy(str(OUT / "optics.gbc"), window="null", sound_emulated=False, cgb=True)
    try:
        g.set_emulation_speed(0)
        g.tick(150, True)
        comparison(g)
        result = {name: pan_test(g, old) for name, old in [("prior", True), ("corrected", False)]}
        assert result["prior"]["outer_count"] == result["corrected"]["outer_count"] == 46
        assert result["corrected"]["max_px"] <= 1
        result["distance_checks"] = sum(
            distance_test(g, o, b) for o in [True, False] for b in [True, False]
        )
        print(result)
        (OUT / "results.json").write_text(json.dumps(result, indent=2) + "\n")
    finally:
        g.stop(save=False)


if __name__ == "__main__":
    main()
