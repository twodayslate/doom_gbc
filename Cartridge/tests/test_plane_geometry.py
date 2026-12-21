"""Compare general floor, step, pit and ceiling coverage with original PC Doom.

The fixture is independent of the native renderer. Its surface labels come
from the original software renderer with pc-surface-capture.patch applied.
The blue-floor masks subtract two original renders differing only in FLAT14's
flat pixels. Geometry, heights, projection and visibility remain unchanged.
No IWAD artwork is stored in the fixture. All non-player Things are disabled.

Regenerate with --capture-pc /path/to/instrumented/doomgeneric --wad doom1.wad.
"""

import argparse
import json
import os
import struct
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np

from benchmark_flat_depth import native_surfaces
from test_episode_consistency import Camera, Mission, ROOT, Wad
from test_ledge_visibility import clear_actors, expand, finish_pages


FIXTURE = Path(__file__).parent / "fixtures/pc-plane-geometry.npz"
MODES = (1, 0, 3)
GEOMETRY_CASES = (
    (6, -1144, -1528, 128, "ceiling expansion"),
    (6, 1224, -744, 160, "diagonal stairs"),
    (7, 1448, -728, 188, "coplanar material"),
    (8, 440, 4872, 64, "tall pit"),
)
MATERIAL_CAMERAS = ((1448, -728, 184), (1448, -728, 188), (1448, -728, 192))


def capture(wad_path, executable, output=FIXTURE):
    """Record original PC labels and paired visible FLAT14 masks."""
    raw = wad_path.read_bytes()
    _, count, directory = struct.unpack_from("<4sII", raw)
    lumps = list(struct.iter_unpack("<II8s", raw[directory:directory+16*count]))
    absent = bytearray(raw)
    for mission in range(1, 10):
        marker = next(i for i, v in enumerate(lumps)
                      if v[2].rstrip(b"\0") == f"E1M{mission}".encode())
        offset, size, _ = lumps[marker+1]
        for at in range(offset, offset+size, 10):
            if struct.unpack_from("<h", absent, at+6)[0] != 1:
                struct.pack_into("<h", absent, at+8, 0)

    with TemporaryDirectory() as directory:
        work = Path(directory)

        def render(mission, poses, data):
            wad = work / "reference.wad"
            wad.write_bytes(data)
            track = work / "cameras"
            track.write_text("".join(f"{x} {y} {a}\n" for x, y, a in poses))
            rgb, labels = work / "rgb", work / "labels"
            subprocess.run(
                [str(executable), "-iwad", str(wad), "-warp", "1", str(mission),
                 "-skill", "3", "-nosound", "-config", str(work / "doom.cfg")],
                cwd=work, check=True, capture_output=True, timeout=90,
                env=dict(os.environ, CAMERA_TRACK=str(track), POSE_FILE=str(rgb),
                         AUDIT_FILE=str(labels)))
            return (np.fromfile(rgb, "<u4").reshape(-1, 200, 320)[:, :168],
                    np.fromfile(labels, np.uint8).reshape(-1, 168, 320))

        missions, cameras, names, surfaces = [], [], [], []
        for mission, x, y, yaw, label in GEOMETRY_CASES:
            poses = [(x, y, (yaw+delta) % 256) for delta in (-4, 0, 4)]
            _, labels = render(mission, poses, absent)
            missions.extend([mission]*len(poses))
            cameras.extend(poses)
            names.extend([label]*len(poses))
            surfaces.extend(labels)
        flat, size, _ = next(v for v in lumps if v[2].rstrip(b"\0") == b"FLAT14")
        versions = []
        for color in (0, 255):
            data = bytearray(absent)
            data[flat:flat+size] = bytes([color])*size
            pixels, labels = render(7, MATERIAL_CAMERAS, data)
            versions.append(pixels)
        blue = (versions[0] != versions[1]) & (labels == 1)
    yy = np.floor((np.arange(112)+.5)*1.5).astype(int)
    xx = 2*np.arange(160)+1
    np.savez_compressed(
        output, missions=np.array(missions, dtype=np.uint8),
        cameras=np.array(cameras, dtype="<i2"), names=np.array(names),
        surfaces=np.array(surfaces),
        material_cameras=np.array(MATERIAL_CAMERAS, dtype="<i2"),
        material_pc=blue, material_native=blue[:, yy[:, None], xx[None, :]],
        material_floor=(labels == 1)[:, yy[:, None], xx[None, :]])


def displayed_surfaces(gb, mode):
    """Classify displayed BG tile centers; actors are absent from these views."""
    if mode:
        return native_surfaces(gb, False)
    # In textured mode walls use VRAM bank zero; plane patterns and sky use
    # bank one. Read the actual LCD page rather than in-progress depth arrays.
    page = 0x9c00 if gb.memory[0xff40] & 8 else 0x9800
    tile, attr = [np.asarray(gb.memory[b, page:page+448]).reshape(14, 32)[:, :20]
                  for b in (0, 1)]
    bank, pal = (attr & 8) != 0, attr & 7
    below = np.indices(tile.shape)[0]*8+4 >= 56
    actual = np.full(tile.shape, 4, dtype=np.uint8)
    actual[bank & below] = 1
    actual[bank & ~below & (pal == 5)] = 2
    actual[bank & ~below & (pal == 0)] = 3
    return actual



def displayed_floor_inks(gb):
    """Read actual BG inks; a mixed palette alone does not identify material."""
    lcd = gb.memory[0xff40]
    page = 0x9c00 if lcd & 8 else 0x9800
    tiles, attrs = [np.asarray(gb.memory[b, page:page+448]).reshape(14, 32)
                    for b in (0, 1)]
    vram = np.asarray([gb.memory[b, 0x8000:0x9800] for b in (0, 1)])
    y, x = np.indices((112, 160))
    tile, attr = tiles[y//8, x//8], attrs[y//8, x//8]
    if not lcd & 16:
        tile = np.where(tile < 128, tile+256, tile)
    row = np.where(attr & 64, 7-y%8, y%8)
    bit = np.where(attr & 32, x%8, 7-x%8)
    bank, address = (attr >> 3) & 1, tile*16+2*row
    ink = ((vram[bank, address] >> bit) & 1) | (((vram[bank, address+1] >> bit) & 1) << 1)
    previous = gb.memory[0xff68]
    raw = []
    for index in range(64):
        gb.memory[0xff68] = index
        raw.append(gb.memory[0xff69])
    gb.memory[0xff68] = previous
    colors = (np.asarray(raw[::2], np.uint16) |
              (np.asarray(raw[1::2], np.uint16) << 8)).reshape(8, 4)
    return attr & 7, ink, colors

def check(rom, wad, report=None):
    data = rom.read_bytes()
    fixture = np.load(FIXTURE)
    records, failures = [], []
    missions = fixture["missions"]
    for number in (6, 7, 8):
        level = Mission(data, wad, number)
        camera = Camera(data, level, number)
        try:
            def view(pose, mode):
                x, y, yaw = map(int, pose)
                gb = camera.view(x-level.ox, level.oy-y, yaw, mode,
                                 hidden=range(level.objects))
                clear_actors(gb)
                finish_pages(gb)
                return gb

            for i in np.flatnonzero(missions == number):
                pose = fixture["cameras"][i]
                source = fixture["surfaces"][i].copy()
                source[source == 7] = 0  # The original weapon covers geometry.
                source = np.minimum(source, 4)
                blocks = source.reshape(14, 12, 20, 16).transpose(0, 2, 1, 3)
                expected = blocks[:, :, 6, 9]
                stable = (blocks == expected[:, :, None, None]).mean((2, 3)) >= .95
                for mode in MODES:
                    actual = displayed_surfaces(view(pose, mode), mode)
                    for kind in (1, 2, 3, 4):
                        core = stable & (expected == kind)
                        total = int(core.sum())
                        if total < 8:
                            continue
                        missing = int((core & (actual != kind)).sum())
                        row = dict(mission=number, camera=list(map(int, pose)),
                                   scene=str(fixture["names"][i]), mode=mode,
                                   surface=kind, core=total, missing=missing)
                        records.append(row)
                        if missing > max(2, int(total*.03)):
                            failures.append(row)
            if number == 7:
                for pose, mask, floor in zip(fixture["material_cameras"],
                        fixture["material_native"], fixture["material_floor"]):
                    core = mask & ~expand(~mask, 4)
                    other = floor & ~mask
                    other &= ~expand(~other, 4)
                    assert core.sum() >= 200, (pose, int(core.sum()))
                    for mode in MODES:
                        gb = view(pose, mode)
                        pal, ink, colors = displayed_floor_inks(gb)
                        raw_palette = pal == 3
                        # Shared blue/dry cuts use ink0 for the dry deck,
                        # ink1 for blue floor and ink2 for its blue border.
                        # This is corroborated by independent FLAT14-only
                        # PC renders and original source-sector rays.
                        shown = raw_palette & ((ink == 1) | (ink == 2))
                        missing = int((core & ~shown).sum())
                        row = dict(mission=7, camera=list(map(int, pose)),
                                   scene="coplanar blue floor", mode=mode,
                                   surface="FLAT14", core=int(core.sum()), missing=missing,
                                   raw_palette_missing=int((core & ~raw_palette).sum()))
                        records.append(row)
                        if missing > max(2, int(core.sum()*.03)):
                            failures.append(row)
                        spilled = int((other & shown).sum())
                        row = dict(mission=7, camera=list(map(int, pose)),
                                   scene="nonblue coplanar floor", mode=mode,
                                   surface="other floor", core=int(other.sum()), missing=spilled,
                                   raw_palette_spilled=int((other & raw_palette).sum()))
                        records.append(row)
                        if spilled > max(2, int(other.sum()*.03)):
                            failures.append(row)
                        mixed_dry = other & raw_palette & (ink == 0)
                        if mixed_dry.any():
                            # A palette alias must preserve the original dry
                            # material, including textured lighting profiles.
                            mismatched = int(mixed_dry.sum()) if colors[3, 0] != colors[5, 2] else 0
                            row = dict(mission=7, camera=list(map(int, pose)),
                                       scene="mixed dry floor color", mode=mode,
                                       surface="dry palette alias", core=int(mixed_dry.sum()),
                                       missing=mismatched,
                                       mixed_rgb555=int(colors[3, 0]),
                                       dry_rgb555=int(colors[5, 2]))
                            records.append(row)
                            if mismatched:
                                failures.append(row)
        finally:
            camera.gb.stop(save=False)
    if report:
        report.write_text(json.dumps(dict(records=records, failures=failures), indent=2))
    for row in failures:
        print(row)
    assert not failures, f"{len(failures)} original-PC plane coverage checks failed"
    print("All 45 general-plane views preserve original PC material, stairs, pit and ceiling coverage.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--rom", type=Path, default=ROOT / "build/doom.gbc")
    parser.add_argument("--wad", type=Path, required=True)
    parser.add_argument("--capture-pc", type=Path)
    parser.add_argument("--report", type=Path)
    args = parser.parse_args()
    if args.capture_pc:
        capture(args.wad.resolve(), args.capture_pc.resolve())
    else:
        check(args.rom, Wad(args.wad), args.report)
