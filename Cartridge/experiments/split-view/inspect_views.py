from project import OUT
from pathlib import Path
from compare_fast_views import references, font, errors, CASES
from PIL import Image, ImageDraw
from scene import raw, wad, Camera, Mission
import csv
import sys

v89 = Path("build/graphics-v89/textured-play-v89.gbc")


def rom(name):
    if name == "v84":
        return raw
    if name == "v89":
        return v89.read_bytes()
    return (OUT / (name + ".gbc")).read_bytes()


def capture(name):
    mode = 7 if name == "v89" else 5
    data = rom(name)
    m = Mission(data, wad, 1)
    cam = Camera(data, m, 1, sound=False, readiness_refreshes=900)
    views = {}
    try:
        for tag, x, y, angle, opened in [("E1M1", 1056, -3616, 192, ()), *CASES]:
            gb = cam.view(
                x - m.ox,
                m.oy - y,
                angle,
                mode,
                hidden=range(len(m.actors)) if tag != "E1M1" else (),
                opened=opened,
            )
            gb.tick(6, True)
            views[tag] = gb.screen.image.convert("RGB").crop((0, 0, 160, 112))
            views[tag].save(OUT / f"{name}-{tag}.png")
    finally:
        cam.gb.stop(save=False)
    return views


def comparison(names, scale=1, file="contact"):
    labels = {"v89": "Textured Play  /  v89", "v84": "Fast Play  /  v84"}
    for n in (20, 40, 80):
        labels[f"view{n}"] = f"16-unit grid  /  {n}"
        labels[f"dense{n}"] = f"8-unit grid  /  {n}"
    if "densePaint" in names:
        labels.update(
            dense80="Before   /   dense80", densePaint="After   /   material pass"
        )
    ref = references(Path("build/source-bsp/pc-reference"))
    frames = [capture(name) for name in names]
    h, w = 112 * scale, 160 * scale
    line = h + 34
    im = Image.new(
        "RGB", (16 + (w + 12) * (len(names) + 1), 44 + line * len(frames[0])), "#101620"
    )
    draw = ImageDraw.Draw(im)
    with (OUT / (file + ".csv")).open("w") as s:
        wr = csv.writer(s)
        wr.writerow(["view", "build", "mae", "tile_mae"])
        for i, (name, shots) in enumerate(
            zip(["PC reference", *names], [ref, *frames])
        ):
            left = 14 + (w + 12) * i
            draw.text(
                (left, 10),
                labels.get(name, name) if scale > 1 else name,
                font=font(17),
                fill="#55e1cf" if i == len(names) else "white",
            )
            for j, tag in enumerate(frames[0]):
                y = 37 + line * j
                if i == 0:
                    draw.text((left, y + 1), tag, font=font(15), fill="#acbbd2")
                fr = shots[tag]
                im.paste(fr.resize((w, h), Image.Resampling.NEAREST), (left, y + 22))
                if i:
                    wr.writerow([tag, name, *errors(ref[tag], fr)])
    im.save(OUT / (file + ".png"))


if __name__ == "__main__" and sys.argv[1:] == ["--surfaces"]:
    comparison(["v89", "dense80", "densePaint"], 1, "materials-small")
    comparison(["dense80", "densePaint"], 2, "materials")
elif __name__ == "__main__":
    comparison(
        sys.argv[1:]
        or ["v89", "view20", "view40", "view80", "dense20", "dense40", "dense80"]
    )
    if not sys.argv[1:]:
        comparison(["v89", "view80", "dense80"], 2, "comparison")
