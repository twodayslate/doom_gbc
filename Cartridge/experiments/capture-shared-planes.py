"""Capture native emulator frames at matching original-map camera poses."""
import argparse
import hashlib
import json
import sys
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "tests"), str(ROOT / "tools")]
from test_episode_consistency import Camera, Mission, Wad, position
from test_ledge_visibility import clear_actors, finish_pages

CASES = (
    ("hangar-path", 1, 3024, -3278, 28),
    ("hangar-path-turn", 1, 3128, -3368, 48),
    ("command-control-bank", 4, 680, -296, 33),
)


def capture(rom, wad, output, label):
    raw = rom.read_bytes()
    records = []
    for name, number, x, y, yaw in CASES:
        level = Mission(raw, wad, number)
        camera = Camera(raw, level, number)
        try:
            gb = camera.view(x-level.ox, level.oy-y, yaw, 1,
                             hidden=range(level.objects))
            clear_actors(gb)
            finish_pages(gb)
            assert position(gb) == (x-level.ox, level.oy-y)
            assert gb.memory[0xc197] == yaw
            assert gb.memory[0xc2ff] == 1
            path = output / f"{name}-{label}.png"
            Image.fromarray(gb.screen.ndarray[:112, :, :3].copy()).save(path)
            records.append({"case": name, "mission": number,
                "original_camera": [x, y, yaw], "mode": "dithered+color",
                "actors_hidden": True, "pixel_dimensions": [160, 112],
                "view_floor": int.from_bytes([gb.memory[0xc2d9]], "little", signed=True),
                "file": str(path.resolve()),
                "png_sha256": hashlib.sha256(path.read_bytes()).hexdigest()})
        finally:
            camera.gb.stop(save=False)
    return {"rom": str(rom.resolve()), "sha256": hashlib.sha256(raw).hexdigest(),
            "captures": records}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--before", type=Path, required=True)
    parser.add_argument("--after", type=Path, required=True)
    parser.add_argument("--wad", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    wad = Wad(args.wad)
    records = {label: capture(rom, wad, args.output, label)
               for label, rom in (("before", args.before), ("after", args.after))}
    (args.output / "walkway-captures.json").write_text(json.dumps(records, indent=2)+"\n")
    print(json.dumps({label: {"sha256": row["sha256"], "captures": len(row["captures"])}
                      for label, row in records.items()}))
