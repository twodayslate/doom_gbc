"""Make comparison sheets from the captured emulator frames. Nearest scaling only."""

import numpy as np
from PIL import Image, ImageDraw
from capture90 import OUT
from compare_fast_views import font
from score import difference

N = np.load(OUT / "native.npz")
H = np.load(OUT / "live.npz")
K = np.load(OUT / "probe.npz")
A = np.load(OUT / "actor.npz")
LABELS = [
    "Light panels",
    "Stairs from below",
    "Upper landing",
    "Toxic walkway",
    "Door closed",
    "Door open",
    "Computer room",
    "Starting room",
]


def board(filename, ids, columns, zoom, game=True):
    left = 22
    gap = 16
    w, h = 160 * zoom, (144 if game else 112) * zoom
    width = 2 * left + w * len(columns) + gap * (len(columns) - 1)
    cap = 46 if game else 50
    head = 60
    canvas = Image.new("RGB", (width, head + len(ids) * (h + cap) + 20), "#101214")
    d = ImageDraw.Draw(canvas)
    for c, (name, color, _) in enumerate(columns):
        x = left + c * (w + gap)
        d.text((x, 16), name, font=font(26), fill=color)
        d.rectangle((x, 51, x + w - 1, 53), fill=color)
    for j, k in enumerate(ids):
        y = head + j * (h + cap)
        d.text((left, y + 10), LABELS[k], fill="#c8cdd4", font=font(22))
        y += cap
        for col, (_, _, stack) in enumerate(columns):
            x = left + col * (w + gap)
            canvas.paste(
                Image.fromarray(stack[k]).resize((w, h), Image.Resampling.NEAREST),
                (x, y),
            )
    canvas.save(OUT / filename)


if __name__ == "__main__":
    live = [
        ("Current cartridge", "#e6eaeb", A["normal"]),
        ("Cached on cartridge", "#6bdbc9", A["cache"]),
    ]
    board("gameplay.png", [1, 3, 6], live, 3)
    board("all-gameplay.png", [7, 0, 1, 2, 3, 4, 5, 6], live, 4)
    tri = [
        ("Current cartridge", "#e6eaeb", N["lcd"]),
        ("Cached on cartridge", "#6bdbc9", K["lcd"]),
        ("PC reference · 4×4", "#e0bc86", N["pc"]),
    ]
    board("reference.png", [0, 1, 2, 3, 4, 5, 6], tri, 3, False)
    board("doors.png", [4, 5], tri, 3, False)
    board(
        "material.png",
        [1, 3, 6],
        [tri[0], ("Refitted table", "#e0bc86", np.load(OUT / "refit.npy")), tri[1]],
        3,
        False,
    )
    print(
        "meeting 50%",
        [
            int(((difference(x, N["pc"]) <= 2).mean((1, 2)) >= 0.5).sum())
            for x in [N["lcd"], H["lcd"]]
        ],
    )

    import base64
    import io
    import json
    from pathlib import Path

    def png(data):
        stream = io.BytesIO()
        Image.fromarray(data).save(stream, format="PNG")
        return "data:image/png;base64," + base64.b64encode(stream.getvalue()).decode(
            "ascii"
        )

    notes = [
        "The light panels frame a solid gray rectangle in the current view. The cache adds recessed trim and the seams overhead.",
        "Look at the brown stair edges and the side walls as they recede toward the upper landing.",
        "The rear wall and ceiling are visible beyond the top step. Both versions simplify the floor.",
        "The brown path has a more continuous edge, but the cached image loses contrast under the enemy. Its ledge is easier to see in the current version.",
        "The hazard stripe and panel recesses gain depth. Their shapes and colors still differ from the PC door.",
        "The opening and the distant blue wall are easier to separate. The closed and open door use separate cached views.",
        "The floor stripes converge and the ceiling light separates the two walls. The soldiers use the same native foreground pass.",
    ]
    frames = []
    for i in (1, 6, 3, 0, 2, 4, 5):
        frames.append(
            dict(
                name=LABELS[i],
                note=notes[i],
                old=png(A["normal"][i]),
                cache=png(A["cache"][i]),
                newBG=png(K["lcd"][i]),
                oldBG=png(N["lcd"][i]),
                ref=png(N["pc"][i]),
            )
        )
    html = Path(__file__).with_name("inspect.html").read_text()
    (OUT / "compare.html").write_text(html.replace("FRAME_DATA", json.dumps(frames)))
