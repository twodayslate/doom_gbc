"""Keep elevated monsters visible without exposing them through opaque walls.

The independent PC masks contain only sprite coverage, not IWAD artwork. They
were captured with the original software renderer and pc-surface-capture.patch
at the two poses which previously lost the entire ledge Imp.
"""

import argparse
import io
import math
import re
import struct
from pathlib import Path

import numpy as np
from PIL import Image

from test_episode_consistency import Camera, Mission, ROOT, Wad
from test_sprite_visibility import set_thinker


FIXTURE = Path(__file__).parent / "fixtures/pc-ledge-repro.npz"
CAMERAS = ((3024, -3278, 28), (3024, -3278, 32),
           (3187, -3300, 28), (3187, -3300, 32))
# Original spawn followed by legal positions recorded while the native Imp
# pursued the player for 1,200 refreshes inside the original sector polygon.
POSITIONS = ((3440, -3472), (3362, -3518), (3380, -3500),
             (3366, -3526), (3388, -3496), (3404, -3492))
MODES = (5, 1, 0, 3)  # Fast Play, colored geometry, textured and monochrome.


def finish_pages(gb, actor=None):
    """Wait for both real LCD pages, keeping only the staged AI motionless."""
    for _ in range(2):
        page = gb.memory[0xff40] & 8
        for _ in range(240):
            # A previously queued page may consume the first request. Keep
            # requesting until this phase actually publishes another page.
            gb.memory[0xc1a6] = 1
            gb.memory[0xc19b] = 100
            if actor is not None:
                set_thinker(gb, actor, delay=200)
            gb.tick(1, True)
            if gb.memory[0xff40] & 8 != page:
                break
        else:
            raise AssertionError("The staged world page was never published")
    # The wall page can precede a deferred software sprite composition. A
    # fixture must settle that work before relocating Things or comparing LCD
    # pixels; two wall flips alone can still expose an intermediate page.
    for _ in range(120):
        if actor is not None:
            set_thinker(gb, actor, delay=200)
        # Keep the staged camera alive throughout settling on damaging floors.
        gb.memory[0xc19b] = 100
        gb.tick(1, True)


def clear_actors(gb):
    # Camera hides the authored Things. Also remove appended corpses so the
    # before/after image contains exactly one actor, without replacing scenery.
    count = int.from_bytes(gb.memory[0xc102:0xc104], "little")
    for i in range(count):
        gb.memory[4, 0xd004 + 6*i] = 255
    gb.memory[0xc271:0xc273] = [0, 0]
    gb.memory[0xccf0:0xccf2] = [255, 255]


def stage_imp(gb, level, position):
    actor = 2
    x, y = position
    gb.memory[4, 0xd00c:0xd012] = struct.pack("<HHBB", x-level.ox, level.oy-y, 2, 60)
    gb.memory[4, 0xd900:0xd902] = [actor, 0]
    gb.memory[0xc271:0xc273] = [1, 0]
    if gb.memory[0xc2ff] == 5:
        # Fast Play reads a second, compact list after ACTIVE. The fixture
        # started without actors, so rebuild that list for the staged pose.
        gb.memory[4, 0xd902:0xd904] = [actor, 0]
        gb.memory[4, 0xd8ff] = 1
        gb.memory[0xcd19] = 1  # COMMAND_VIEW_DIRTY
    gb.memory[0xccf0:0xccf2] = [255, 255]
    set_thinker(gb, actor, delay=200)
    finish_pages(gb, actor)


def projected_bounds(camera, position):
    x, y, yaw = camera
    dx, dy = position[0]-x, position[1]-y
    angle = -yaw * math.tau / 256
    depth = dx*math.cos(angle) + dy*math.sin(angle)
    lateral = dx*math.sin(angle) - dy*math.cos(angle)
    center = 80 + 80*lateral/depth
    # All cameras stand on the original -24-unit walkway. The Imp stands on
    # the +96-unit ledge and is 56 units tall. Bounds include pose padding.
    foot = 56 + (-24+41-96)*107/depth
    top = foot - 56*107/depth
    radius = 24*107/depth
    return (max(0, math.floor(center-radius-5)), max(0, math.floor(top-4)),
            min(160, math.ceil(center+radius+5)), min(112, math.ceil(foot+5)))


def expand(mask, radius=2):
    padded = np.pad(mask, radius)
    h, w = mask.shape
    return np.logical_or.reduce([
        padded[y:y+h, x:x+w]
        for y in range(2*radius+1) for x in range(2*radius+1)
    ])


def check_occluded_imp(cam, level, mode, objects_address):
    # Original linedefs 460 and 268 put opaque walls between this camera and
    # the ledge. The actor still projects into the middle of the screen.
    gb = cam.view(3576-level.ox, level.oy+3096, 78, mode,
                  hidden=range(level.objects))
    clear_actors(gb)
    finish_pages(gb)
    empty = gb.screen.ndarray[:112, :, :3].copy()
    state = io.BytesIO()
    gb.save_state(state)
    stage_imp(gb, level, POSITIONS[0])
    unhooked = gb.screen.ndarray[:112, :, :3].copy()
    changed = np.any(unhooked != empty, axis=2)
    changed[75:, 62:96] = False
    assert not changed.any(), ("Imp leaked through an opaque wall", mode, int(changed.sum()))

    # detect() clears seen_count while rebuilding this scratch list. A fixed
    # LCD tick can stop in that intermediate phase. Observe the completed
    # projection at its actual consumer, then verify the observer preserved
    # the independently captured, unhooked LCD output exactly.
    state.seek(0)
    gb.load_state(state)
    projections = []

    def projected(_):
        projections.append(tuple(
            int.from_bytes(gb.memory[0xc208+9*i:0xc20a+9*i], "little")
            for i in range(min(gb.memory[0xc23e], 6))))

    bank, address = objects_address >> 16, objects_address & 65535
    gb.hook_register(bank, address, projected, None)
    try:
        stage_imp(gb, level, POSITIONS[0])
    finally:
        gb.hook_deregister(bank, address)
    assert projections and any(2 in ids for ids in projections), (
        "Occlusion fixture left the field of view", mode, projections)
    assert np.array_equal(gb.screen.ndarray[:112, :, :3], unhooked), (
        "Projection observer changed the displayed frame", mode)


def check(rom, wad, symbols=None):
    data = rom.read_bytes()
    symbols = symbols or Path(str(rom) + ".debug/symbols.noi")
    objects_address = int(re.search(r"DEF _video_objects (0x[0-9a-fA-F]+)",
                                    symbols.read_text())[1], 16)
    level = Mission(data, wad, 1)
    cam = Camera(data, level, 1)
    with np.load(FIXTURE) as fixture:
        pc_camera = tuple(fixture["camera"])
        pc_masks = {
            tuple(position): np.asarray(Image.fromarray(mask.astype("uint8")).resize(
                (160, 112), Image.Resampling.NEAREST), dtype=bool)
            for position, mask in zip(fixture["imps"], fixture["masks"])
        }
    checks = 0
    try:
        for mode in MODES:
            for camera in CAMERAS:
                x, y, yaw = camera
                gb = cam.view(x-level.ox, level.oy-y, yaw, mode,
                              hidden=range(level.objects))
                clear_actors(gb)
                finish_pages(gb)
                empty = gb.screen.ndarray[:112, :, :3].copy()
                state = io.BytesIO()
                gb.save_state(state)
                for position in POSITIONS:
                    state.seek(0)
                    gb.load_state(state)
                    stage_imp(gb, level, position)
                    scene = gb.screen.ndarray[:112, :, :3].copy()
                    changed = np.any(scene != empty, axis=2)
                    x0, y0, x1, y1 = projected_bounds(camera, position)
                    visible = int(changed[y0:y1, x0:x1].sum())
                    args = (mode, camera, position)
                    assert visible >= 16, ("Elevated Imp disappeared", args, visible)

                    # Palette ownership can change the whole intersecting tile,
                    # but unrelated scenery must stay stable. Ignore gun sway.
                    allowed = np.zeros((112, 160), dtype=bool)
                    allowed[y0//8*8:min(112, (y1+7)//8*8),
                            x0//8*8:min(160, (x1+7)//8*8)] = True
                    allowed[75:, 62:96] = True
                    assert not np.any(changed & ~allowed), ("Unrelated scenery changed", args)

                    if camera == pc_camera and position in pc_masks:
                        original_mask = pc_masks[position]
                        mask = expand(original_mask)
                        overlap = changed & mask
                        assert overlap.sum() >= 16, ("Missing original Doom silhouette", args,
                                                     int(overlap.sum()))
                        if mode != 3:
                            # Recoloring an entire tile leaves only the dark
                            # sprite background. Require brighter body ink at
                            # the independently captured original silhouette.
                            rgb = scene.astype(int)
                            body = ((rgb[:, :, 0] >= 128) &
                                    (rgb[:, :, 0] > rgb[:, :, 1]+10) &
                                    (rgb[:, :, 0] > rgb[:, :, 2]+10))
                            body_pixels = int(np.count_nonzero(body & changed & original_mask))
                            assert body_pixels >= 8, (
                                "Imp body lost its foreground contrast", args,
                                body_pixels)
                    checks += 1
            check_occluded_imp(cam, level, mode, objects_address)
    finally:
        cam.gb.stop(save=False)
    print(f"Passed {checks} elevated views across {len(MODES)} modes, "
          f"{len(MODES)} opaque walls and {len(MODES)*len(pc_masks)} PC silhouettes.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--rom", type=Path, default=ROOT / "build/doom.gbc")
    parser.add_argument("--wad", type=Path, required=True)
    parser.add_argument("--symbols", type=Path)
    args = parser.parse_args()
    check(args.rom, Wad(args.wad), args.symbols)
