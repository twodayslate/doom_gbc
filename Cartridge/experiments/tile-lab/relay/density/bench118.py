"""Compare directional sampling and edge rendering independently at 40 rays."""

import argparse
from decimal import Decimal
from unittest.mock import patch

import bench117 as widths
from build118 import BEFORE, OUT
from compare_fast_views import font
from PIL import Image, ImageDraw
from report90 import fmt
from score import pair, scores
from views116 import SCENES

LABELS = {
    "before": "Before  ·  40 rays",
    "dense": "Denser cache",
    "edges": "Tile edges",
    "both": "Denser cache + edges",
}
TITLE = "Hangar   /   Cache density and tile edges"


def effects():
    """Pair each scene across builds, including the conditional effect of each change."""
    rows = {r["build"]: r for r in widths.surface.read("summary")}
    cameras = {tag: {} for tag in LABELS}
    for r in widths.surface.read("views"):
        if r["test"] == "forced" and r["target"] == "pc4":
            key = r["view"], r["x"], r["y"], r["yaw"]
            assert key not in cameras[r["build"]]
            cameras[r["build"]][key] = Decimal(r["agreement"])
    for tag, scenes in cameras.items():
        assert len(scenes) == 123 and scenes.keys() == cameras["before"].keys()
        # Per-view and pooled scores each round to four decimal places.
        mean = sum(scenes.values()) / len(scenes)
        assert abs(mean - Decimal(rows[tag]["pc4_grid_pct"])) <= Decimal("0.0001")
    changes = []
    for base, tag in (
        ("before", "dense"),
        ("before", "edges"),
        ("before", "both"),
        ("dense", "both"),
        ("edges", "both"),
    ):
        deltas = [cameras[tag][k] - cameras[base][k] for k in cameras[base]]
        change = dict(
            base=base,
            build=tag,
            improved=sum(v > 0 for v in deltas),
            tied=deltas.count(0),
            declined=sum(v < 0 for v in deltas),
        )
        for metric in (
            "pc4_grid_pct",
            "pc4_grid_exact_pct",
            "native_grid_pct",
            "boundary_pct",
            "six_route_mean_fps",
            "continuous_fps",
            "combat_fps",
            "stairs_fps",
            "walkway_fps",
        ):
            field = metric.replace("_pct", "_pp")
            change[field] = Decimal(rows[tag][metric]) - Decimal(rows[base][metric])
        changes.append(change)
    widths.grid.save("effects", changes)


def highlights():
    """Show both ends of the measured distribution at useful LCD scale."""
    values = {
        (r["view"], r["build"]): Decimal(r["agreement"])
        for r in widths.surface.read("views")
        if r["test"] == "forced" and r["target"] == "pc4"
    }
    cases = [v for v in widths.grid.shots()[0] if v.background]

    def delta(v):
        return values[v.name, "both"] - values[v.name, "before"]

    cases.sort(key=delta, reverse=True)
    selected = cases[:2] + cases[-1:]
    atlas = Image.new("RGB", (1024, 960), "#101720")
    d = ImageDraw.Draw(atlas)

    def write(x, y, s, size, c="#eaf2ff", anchor="la"):
        d.text((x, y), s, fill=c, font=font(size), anchor=anchor)

    write(16, 13, "Hangar    /    The biggest changes", 28)
    write(1008, 18, "123 matched views", 20, "#aac0d8", "ra")
    tags = ("pc", "before", "both")
    colors = ("#c6daed", "#ffc17a", "#74decc")
    for j, label in enumerate(
        ("Original PC", "Before   /   40 rays", "After   /   Both changes")
    ):
        x = 16 + j * 336
        write(x, 62, label, 23, colors[j])
        d.rectangle((x, 95, x + 319, 97), fill=colors[j])
    frames = {k: widths.grid.capture(k, selected, "forced")[0] for k in tags[1:]}
    for i, v in enumerate(selected):
        y = 110 + 268 * i
        write(16, y, SCENES.get(v.name, v.name), 21)
        for j, k in enumerate(tags):
            x = 16 + 336 * j
            data = v.pc if j == 0 else frames[k][v.name]
            if j:
                ref = pair(v.pc, data, "pc-4x4")[0]
                assert (
                    abs(scores(ref, data)["match_pct"] - float(values[v.name, k]))
                    < 0.0001
                )
                write(x, y, fmt(str(values[v.name, k])) + "%", 21, colors[j])
            if j == 2:
                change = delta(v)
                write(
                    x + 320,
                    y,
                    f"{change:+.2f} pts",
                    20,
                    colors[j] if change > 0 else "#ff9f9a",
                    "ra",
                )
            atlas.paste(
                Image.fromarray(data).resize((320, 224), Image.Resampling.NEAREST),
                (x, y + 31),
            )
    write(
        16,
        919,
        "PC shown at full width. Scores use 4 × 4 averaging with a two-level RGB555 tolerance.",
        19,
        "#b4c6da",
    )
    atlas.save(OUT / "highlights.png")


def run(task):
    # Keep the v117 capture protocol, timing hooks, manifest checks and recorder.
    # Four entries give a 2 × 2 video with the same 3× LCD scaling as v117.
    with patch.multiple(widths, BEFORE=BEFORE, OUT=OUT, LABELS=LABELS, TITLE=TITLE):
        widths.run(task)
    if task == "report":
        with (
            patch.multiple(
                widths.surface,
                OUT=OUT,
                ROMS={
                    tag: BEFORE if tag == "before" else OUT / (tag + ".gbc")
                    for tag in LABELS
                },
                LABELS=LABELS,
            ),
            widths.surface.experiment(),
        ):
            effects()
            highlights()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "task", choices=("scores", "time", "controls", "report", "video")
    )
    run(parser.parse_args().task)
