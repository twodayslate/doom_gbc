import sys

from bench import rom
from PIL import Image
from scene import Camera, D, m, points

locations = [
    ("entry", 192),
    ("entry", 216),
    ("entry", 162),
    ("pool", 61),
    ("computer", 14),
    ("computer", 100),
    ("door", 0),
    ("stairs", 64),
    ("stairs", 160),
    ("zigzag", 28),
    ("zigzag", 9),
    ("east", 129),
]


def snap(tag):
    data = rom(tag)
    cam = Camera(data, m, 1, sound=True, readiness_refreshes=900)
    try:
        for n, angle in locations:
            gb = cam.view(*points[n], angle, 5, hidden=range(m.objects))
            gb.tick(24, True)
            gb.screen.image.crop((0, 0, 160, 112)).save(D / f"{tag}-{n}-{angle}.png")
    finally:
        cam.gb.stop(save=False)
    grid = Image.new("RGB", (3 * 324, 4 * 228), "#171c23")
    for i, (name, angle) in enumerate(locations):
        grid.paste(
            Image.open(D / f"{tag}-{name}-{angle}.png").resize((320, 224), 0),
            (i % 3 * 324, i // 3 * 228),
        )
    grid.save(D / (tag + "-sheet.png"))


if __name__ == "__main__":
    for tag in sys.argv[1:]:
        snap(tag)
