"""Use the complete v89 camera and sector history to cross-check both v90 paths."""

from pathlib import Path
from tempfile import TemporaryDirectory

import record_hangar
from shade import OUT, save
from verify_motion import Reference, Scene


def camera_history(folder_root=OUT):
    scenes = []

    def setup(gb):
        def sample(_):
            scenes.append(Scene.read(gb.memory))

        gb.hook_register(233, 0x7E8A, sample, None)

    source = Path("build/graphics-v89/textured-play-v89.gbc")
    # capture verifies the exact historical ROM, route and successful exit.
    with TemporaryDirectory(dir=folder_root) as folder:
        record_hangar.capture(source, Path(folder), setup=setup)
    print("captured", len(scenes), flush=True)
    assert len(scenes) == 1734
    return scenes


def run():
    scenes = camera_history()
    baseline = Reference(OUT / "shade_steps.gbc")
    rom = OUT / "lanes.gbc"
    candidate = Reference(rom, rom)
    clips = 0
    try:
        for i, scene in enumerate(scenes):
            before, after = baseline.read(scene), candidate.read(scene)
            for k, a, b in zip(
                ("depth and clips", "tiles", "attributes", "light"),
                before,
                after,
                strict=True,
            ):
                assert a == b, (i, k, scene.pose.hex(), scene.yaw)
            clips += (len(after[0]) - 101) // 3
    finally:
        baseline.c.gb.stop(save=False)
        candidate.c.gb.stop(save=False)
    counts = dict(
        draws=len(scenes),
        origins=len({s.pose[4:] for s in scenes}),
        eyes=len({s.eye for s in scenes}),
        clips=clips,
        matched_pairs=len(scenes) * 280,
    )
    print(counts)
    save("replay", [counts])


if __name__ == "__main__":
    run()
