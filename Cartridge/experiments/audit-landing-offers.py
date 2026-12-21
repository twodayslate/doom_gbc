"""Audit offered landing faces against independent original-map rays.

This observes the real native lower-wall draw calls, before texture/shading
selection. It detects missing geometry offers even when another wall behind
the gap has the same palette. It does not prove final compositing correctness.
"""

import argparse
import hashlib
import json
import re
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "tests"), str(ROOT / "tools")]
from test_episode_consistency import Camera, Mission, Wad, position
from test_ledge_visibility import clear_actors, finish_pages
from test_walls import Reference
from test_surface_joins import original_sector

POSES = [(x, y, yaw) for x in (235, 218, 195)
         for y in (-3248, -3232, -3216) for yaw in (120, 128, 136)]
MODES = (1, 0, 3)
LANDING = 35


def definitions(path):
    return {name: int(value, 16) for name, value in
            re.findall(r"^DEF (\S+) (0x[0-9A-Fa-f]+)$", path.read_text(), re.M)}


def draw_strip_address(data, symbols):
    if '_draw_strip' in symbols:
        address=symbols['_draw_strip']
        return address>>16,address&65535
    if '_draw_strip_clipped' in symbols:
        address=symbols['_draw_strip_clipped']
        return address>>16,address&65535
    # Static draw_strip lacks a public NOI symbol. Locate its distinct entry:
    # ldh a,(ffd5); or a; jr z; push bc; push de; call clip; pop de/bc; cp b.
    bank = symbols["_draw_native_columns"] >> 16
    payload = data[bank * 0x4000:(bank + 1) * 0x4000]
    matches = list(re.finditer(rb"\xf0\xd5\xb7\x28.\xc5\xd5\xcd..\xd1\xc1\xb8", payload, re.S))
    assert len(matches) == 1, ("Unique native draw_strip entry", bank, len(matches))
    return bank, 0x4000 + matches[0].start()


def visible_landing(reference, pose, eye):
    """Visible lower-wall owner from finite IWAD segments, never native arrays."""
    masks = np.zeros((20, 112), dtype=bool)
    for col in range(20):
        hits = reference.intersections(pose[:2], pose[2], 4 * col + 1.5)
        for y in range(112):
            for depth, _u, floor, ceiling, far_floor, far_ceiling, far, side, _flags, _axis in hits:
                z = eye + (56 - (y + .5)) * depth / (320 / 3)
                # A front floor or ceiling terminates this pixel's visibility.
                if z <= floor or z >= ceiling:
                    break
                if far == 65535:
                    break
                if z > far_ceiling and far_ceiling < ceiling:
                    break
                if z < far_floor and far_floor > floor:
                    masks[col, y] = reference.sides[far][-1] == LANDING
                    break
                if side[4].rstrip(b"\0") != b"-":
                    break
    # Keep two LCD pixels away from a projected face boundary. Quantization
    # should not turn a well-inside landing sample into a different surface.
    core = masks.copy()
    core[:, :2] = core[:, -2:] = False
    for delta in (-2, -1, 1, 2):
        core &= np.roll(masks, delta, axis=1)
    return masks, core


def ranges(mask):
    positions = np.flatnonzero(mask)
    if not len(positions):
        return []
    starts = np.r_[0, np.flatnonzero(np.diff(positions) > 1) + 1]
    ends = np.r_[starts[1:] - 1, len(positions) - 1]
    return [[int(positions[a]), int(positions[b]) + 1] for a, b in zip(starts, ends)]


def audit(rom, wad_path, symbols_path, output):
    raw = rom.read_bytes()
    wad = Wad(wad_path)
    level, reference = Mission(raw, wad, 1), Reference(wad, 1)
    symbols = definitions(symbols_path)
    strip = draw_strip_address(raw, symbols)
    present = symbols["_video_present"]
    camera = Camera(raw, level, 1)
    gb = camera.gb
    pending, frames, target = [], [], [None]

    def strip_hook(_):
        pose = target[0]
        if pose is None or gb.memory[0xffd5] != 1:
            return
        if position(gb) != (pose[0] - level.ox, level.oy - pose[1]) or gb.memory[0xc197] != pose[2]:
            return
        reg = gb.register_file
        near, far = gb.memory[0xd40e:0xd410]
        if far != LANDING:
            return
        pending.append((int(gb.memory[0xffa8]), int(near), int(far),
                        int(reg.C), int(reg.B), int(gb.memory[0xff9d]),
                        int(gb.memory[0xff9e]), int(gb.memory[0xce03])))

    def present_hook(_):
        if pending:
            frames.append(sorted(set(pending)))
            pending.clear()

    gb.hook_register(*strip, strip_hook, None)
    gb.hook_register(present >> 16, present & 65535, present_hook, None)
    records = []
    try:
        for pose in POSES:
            # A 16-unit grid cell can be blocked while the original point is
            # inside its open half. Camera height must come from original BSP
            # geometry, independently of the renderer's coarse grid.
            sector = original_sector(reference, wad, 1, pose[0], pose[1])
            eye = int(reference.sectors[sector][0]) + 41
            exact, core = visible_landing(reference, pose, eye)
            for mode in MODES:
                target[0] = pose
                pending.clear()
                frames.clear()
                camera.view(pose[0] - level.ox, level.oy - pose[1], pose[2], mode,
                            hidden=range(level.objects))
                clear_actors(gb)
                finish_pages(gb)
                assert frames, ("No full-frame landing offers captured", pose, mode)
                offers = frames[-1]
                coverage = np.zeros((20, 112), dtype=bool)
                for col, near, far, top, bottom, clip_top, clip_bottom, depth in offers:
                    if col >= 20:
                        continue
                    # These are offers, not final pixels. Source crests may
                    # trim them farther inside draw_strip; that is a separate
                    # consumer check. Respect its basic viewport clips here.
                    coverage[col, max(top, clip_top):min(bottom, clip_bottom, 112)] = True
                missing = core & ~coverage
                records.append({"pose": list(pose), "mode": mode, "eye": eye,
                    "expected_samples": int(exact.sum()),
                    "core_samples": int(core.sum()), "missing_core_samples": int(missing.sum()),
                    "missing_columns": [{"column": c, "lcd_x": [8*c, 8*c+8],
                        "expected_rows": ranges(exact[c]), "missing_core_rows": ranges(missing[c])}
                        for c in range(20) if missing[c].any()],
                    "offers": [{"column": c, "near": n, "far": f, "top": t,
                        "bottom": b, "clip_top": ct, "clip_bottom": cb, "depth_bin": z}
                        for c, n, f, t, b, ct, cb, z in offers],
                    "captured_full_frames": len(frames)})
    finally:
        gb.stop(save=False)
    failures = [r for r in records if r["missing_core_samples"]]
    report = {"rom": str(rom.resolve()), "rom_sha256": hashlib.sha256(raw).hexdigest(),
              "symbols": str(symbols_path.resolve()), "wad": str(wad_path.resolve()),
              "draw_strip_hook": {"bank": strip[0], "address": strip[1]},
              "method": "Finite original-map rays at native 8px column centers; compare visible landing lower-wall interiors with actual native draw_strip offers, grouped at video_present. Does not validate final pixel composition.",
              "case_count": len(records), "failing_cases": len(failures),
              "missing_core_samples": sum(r["missing_core_samples"] for r in records),
              "records": records}
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps({k: report[k] for k in ("rom_sha256", "case_count", "failing_cases", "missing_core_samples")}))
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--rom", type=Path, required=True)
    parser.add_argument("--wad", type=Path, required=True)
    parser.add_argument("--symbols", type=Path)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    audit(args.rom, args.wad, args.symbols or Path(str(args.rom) + ".debug/symbols.noi"), args.output)
