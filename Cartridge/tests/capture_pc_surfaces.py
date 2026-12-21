"""Record the reference surface at each native tile center using the instrumented PC renderer."""

import argparse
import os
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np
from benchmark_flat_depth import FIXTURE
from test_episode_consistency import Mission, Wad


def capture(rom, wad_path, executable, output):
    wad = Wad(wad_path)
    data = rom.read_bytes()
    samples = {}
    for mission in range(1, 10):
        level = Mission(data, wad, mission)
        poses = list(level.rooms())
        samples[f"p{mission}"] = np.array(poses, dtype="<i2")
        with TemporaryDirectory() as directory:
            work = Path(directory)
            track = work / "cameras"
            track.write_text(
                "".join(
                    f"{x + level.ox} {level.oy - y} {yaw}\n" for _, x, y, yaw in poses
                )
            )
            surface = work / "surfaces.raw"
            subprocess.run(
                [
                    executable,
                    "-iwad",
                    wad_path,
                    "-warp",
                    "1",
                    str(mission),
                    "-skill",
                    "3",
                    "-nosound",
                    "-config",
                    work / "doom.cfg",
                ],
                cwd=work,
                check=True,
                capture_output=True,
                timeout=90,
                env=dict(
                    os.environ,
                    CAMERA_TRACK=str(track),
                    POSE_FILE=str(work / "rgb.raw"),
                    AUDIT_FILE=str(surface),
                ),
            )
            masks = np.fromfile(surface, dtype=np.uint8).reshape(len(poses), 168, 320)
            centers = masks[:, 6::12, 9::16].copy()
            centers[centers == 7] = 0  # Sprites and the player's weapon cover geometry.
            samples[f"m{mission}"] = np.minimum(
                centers, 4
            )  # Group upper, lower and solid walls.
    np.savez_compressed(output, **samples)


def capture_stairwell(wad_path, executable, output):
    """Subtract one Thing per reference run, without changing the original IWAD."""
    import struct
    from test_stairwell_depth import POSES, THINGS, TURN_POSES

    def render(path, work):
        env = dict(
            os.environ,
            CAMERA_TRACK=str(work / "cameras"),
            POSE_FILE=str(work / "rgb.raw"),
            AUDIT_FILE=str(work / "surfaces.raw"),
        )
        subprocess.run(
            [
                executable,
                "-iwad",
                path,
                "-warp",
                "1",
                "1",
                "-skill",
                "3",
                "-nosound",
                "-config",
                work / "doom.cfg",
            ],
            cwd=work,
            env=env,
            check=True,
            capture_output=True,
            timeout=90,
        )
        return np.fromfile(work / "surfaces.raw", np.uint8).reshape(-1, 168, 320)

    original = wad_path.read_bytes()
    _, count, directory = struct.unpack_from("<4sII", original)
    lumps = list(
        struct.iter_unpack("<II8s", original[directory : directory + 16 * count])
    )
    marker = next(i for i, lump in enumerate(lumps) if lump[2].rstrip(b"\0") == b"E1M1")
    body, size, name = lumps[marker + 1]
    assert name.rstrip(b"\0") == b"THINGS"
    with TemporaryDirectory() as directory:
        work = Path(directory)
        (work / "cameras").write_text(
            "".join(f"{x} {y} {angle}\n" for x, y, angle in POSES)
        )
        reference = render(wad_path, work)
        actors = []
        flags = []
        for x, y, _ in THINGS:
            matches = [
                offset
                for offset in range(body, body + size, 10)
                if struct.unpack_from("<hh", original, offset) == (x, y)
            ]
            assert len(matches) == 1
            flags.append(matches[0] + 8)
            copy = bytearray(original)
            struct.pack_into(
                "<h", copy, matches[0] + 8, 0
            )  # Clear all skill flags for this Thing.
            absent = work / "absent.wad"
            absent.write_bytes(copy)
            pixels = (reference == 7) & (render(absent, work) != 7)
            actors.append(pixels.sum((1, 2)))
        (work / "cameras").write_text("".join(f"{x} {y} {a}\n" for x,y,a in TURN_POSES))
        isolated = []
        for keep in [None, *flags]:
            copy = bytearray(original)
            for flag in flags:
                if flag != keep:
                    struct.pack_into("<h", copy, flag, 0)
            absent.write_bytes(copy)
            # Exclude the foreground weapon in both renderers. The first
            # 114 of 168 PC rows correspond to 76 of 112 GBC rows.
            sprite_pixels = render(absent, work) == 7
            if keep is None:
                background = sprite_pixels
            else:
                ink = sprite_pixels & ~background
                isolated.append(np.stack([ink.sum((1, 2)), ink[:, :114].sum((1, 2))], axis=-1))
    np.savez_compressed(
        output,
        actors=np.array(actors, dtype="<u2"),
        isolated=np.array(isolated, dtype="<u2"),
        surfaces=reference[:, 6::12, 9::16],
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--rom", type=Path)
    parser.add_argument("--stairwell", action="store_true")
    parser.add_argument("--wad", required=True, type=Path)
    parser.add_argument("--reference-executable", required=True, type=Path)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    if args.stairwell:
        from test_stairwell_depth import FIXTURE as STAIRWELL_FIXTURE

        capture_stairwell(
            args.wad.resolve(),
            args.reference_executable.resolve(),
            args.output or STAIRWELL_FIXTURE,
        )
    else:
        if args.rom is None:
            parser.error("the episode capture requires --rom")
        capture(
            args.rom,
            args.wad.resolve(),
            args.reference_executable.resolve(),
            args.output or FIXTURE,
        )
