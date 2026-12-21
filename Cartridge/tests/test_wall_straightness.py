"""Check finite original Doom wall silhouettes against the published CGB pixels.

The oracle intersects the original IWAD linedefs in double precision, then
projects their original world-height endpoints. It never reads native ray
hits, depths, projection tables, surface IDs, or pending render metadata.

At a fixed height a straight finite wall projects to one screen-space line.
We observe the actual wall raster intervals emitted to the native painter,
constrained by its clip bounds, at native eight-pixel strip centers. Original
finite endpoints and sprites are excluded. This observation reads output
ranges, never the renderer depth/projection inputs. Published BG pixels and
visible RGB extension are reported separately: a palette seam is not a
different world-space edge.
"""

import argparse
import hashlib
import json
import math
import re
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "tools")]
from test_episode_consistency import Camera, Mission, Wad
from test_ledge_visibility import clear_actors, finish_pages
from test_surface_joins import displayed_ink, original_sector
from test_walls import Reference

PROJECTION = 160 * 112 / 168
CASES = tuple(("doorway-rise", 7, 400, -248, yaw)
              for yaw in (84, 86, 88, 90, 92)) + (
                  ("doorway-rise-reverse", 7, 56, -464, 152),)
# One native row for rasterization, plus compressed reciprocal and byte-yaw
# precision. We sample strip centers, so the eight-pixel strip width does not
# justify an additional eight-pixel vertical error.
PIXEL_TOLERANCE = 3.0
COLOR_EXTENSION_TOLERANCE = 2.0


def wall_samples(reference, x, y, yaw, eye):
    """Exact visible original wall/floor and wall/ceiling boundaries."""
    source_by_side = {id(reference.sides[s]): i
                      for i, line in enumerate(reference.lines)
                      for s in line[5:] if s != 65535}
    labels = np.zeros((112, 160), np.uint8)
    source = np.full((112, 160), -1, int)
    all_hits = []
    for col in range(160):
        hits = reference.intersections((x, y), yaw, (col - .5) / 2)
        all_hits.append(hits)
        for row in range(112):
            for depth, _, floor, ceiling, back_floor, back_ceiling, far, side, _, _ in hits:
                z = eye + (56 - row - .5) * depth / PROJECTION
                line = source_by_side[id(side)]
                if z <= floor:
                    labels[row, col], source[row, col] = 1, line
                    break
                if z >= ceiling:
                    labels[row, col], source[row, col] = 2, line
                    break
                opaque = far == 65535 or (z > back_ceiling and back_ceiling < ceiling) or (
                    z < back_floor and back_floor > floor)
                masked = side[4].rstrip(b"\0") != b"-"
                if opaque or masked:
                    labels[row, col], source[row, col] = 4, line
                    break
    edges = {}
    for kind, category in (("floor", 1), ("ceiling", 2)):
        contour = connected_boundary(labels == category, kind)
        projected = np.full(160, np.nan)
        keys = [None] * 160
        for col, row in enumerate(contour):
            if not math.isfinite(row):
                continue
            wall_row = int(row) - 1 if kind == "floor" else int(row)
            if not 0 <= wall_row < 112 or labels[wall_row, col] != 4:
                continue
            line = source[wall_row, col]
            for hit in all_hits[col]:
                depth, _, floor, ceiling, back_floor, back_ceiling, _, side, _, _ = hit
                if source_by_side[id(side)] != line:
                    continue
                # Select the actual projected height corroborated by the
                # independently visible boundary, not a native surface label.
                choices = [(abs(56 + (eye - h) * PROJECTION / depth - row), h)
                           for h in {floor, ceiling, back_floor, back_ceiling}]
                error, height = min(choices)
                if error <= 1.01:
                    projected[col] = 56 + (eye - height) * PROJECTION / depth
                    keys[col] = (int(line), int(height))
                break
        edges[kind] = (projected, keys)
    return labels, edges


def connected_boundary(mask, kind):
    """Read a boundary attached to a visible floor or ceiling, ignoring seams."""
    result = np.full(160, np.nan)
    for col in range(160):
        if kind == "floor" and mask[-1, col]:
            rows = np.flatnonzero(~mask[:, col])
            if rows.size:
                result[col] = rows[-1] + 1
        elif kind == "ceiling" and mask[0, col]:
            rows = np.flatnonzero(~mask[:, col])
            if rows.size:
                result[col] = rows[0]
    return result


def segments(keys):
    result = []
    for col, key in enumerate(keys):
        if key is None:
            continue
        if result and result[-1][-1] == col - 1 and keys[result[-1][-1]] == key:
            result[-1].append(col)
        else:
            result.append([col])
    return result


def measure(ink, rgb, edges, raster=None):
    records = []
    for kind, (expected, keys) in edges.items():
        # Observe the stable unpatterned floor/ceiling ink independently in
        # each column. The same surface can use different palette ink numbers.
        background_row = -1 if kind == "floor" else 0
        ink_edge = connected_boundary(ink == ink[background_row][None, :], kind)
        color = connected_boundary(np.all(rgb == rgb[background_row][None, :, :], axis=-1), kind)
        # An edge tile may preserve the wall palette through the tile boundary
        # while the bitmap already stops the wall. Conversely a uniformly
        # shaded wall may share the background ink number. Only combine the
        # two independently observed edges inside the same eight-row tile;
        # an unrelated seam farther inside the wall is not its silhouette.
        actual = color.copy()
        same_tile = np.isfinite(ink_edge) & np.isfinite(color) & (abs(ink_edge-color) <= 7)
        actual[same_tile] = ink_edge[same_tile]
        pixel_edge = actual.copy()
        if raster is not None:
            actual = connected_boundary(~raster, kind)
        for span in segments(keys):
            # Exclude original finite endpoints; no ray may copy a silhouette
            # across a corner to make a line appear straight.
            cols = np.array([c for c in span[2:-2] if c % 8 == 3], int)
            if len(cols) < 2:
                continue
            target, observed = expected[cols], actual[cols]
            slope, intercept = np.polyfit(cols, target, 1)
            assert np.max(abs(target - (cols * slope + intercept))) < 1e-8
            residual = observed - target
            observed_valid = np.isfinite(observed)
            missing = cols[~observed_valid].tolist()
            errors = residual[observed_valid]
            reversals = []
            for i in range(len(cols) - 1):
                want, got = target[i + 1] - target[i], observed[i + 1] - observed[i]
                if math.isfinite(got) and abs(want) >= 1 and got * want < 0:
                    reversals.append([int(cols[i]), int(cols[i + 1]), float(got)])
            valid_color = np.isfinite(color[cols]) & observed_valid
            record = dict(kind=kind, linedef=keys[span[0]][0], height=keys[span[0]][1],
                visible_span=[span[0], span[-1]], columns=cols.tolist(),
                expected_rows=target.tolist(),
                observed_raster_rows=[float(v) if np.isfinite(v) else None for v in observed],
                missing_painter_columns=missing,
                observed_pixel_rows=[float(v) if np.isfinite(v) else None for v in pixel_edge[cols]],
                slope=float(slope), residual_rows=[float(v) if np.isfinite(v) else None for v in residual],
                max_absolute_error=float(np.max(abs(errors))) if errors.size else None,
                residual_span=float(np.ptp(errors)) if errors.size else None,
                rms_error=float(np.sqrt(np.mean(errors ** 2))) if errors.size else None,
                direction_reversals=reversals,
                visible_color_rows=[float(v) if np.isfinite(v) else None for v in color[cols]],
                visible_color_missing_columns=cols[~valid_color].tolist(),
                max_visible_color_extension=float(np.max(abs(color[cols][valid_color] - observed[valid_color])))
                    if valid_color.any() else None,
                tolerance=PIXEL_TOLERANCE)
            record["painter_passed"] = bool(not missing and max(abs(residual)) <= PIXEL_TOLERANCE and not reversals)
            records.append(record)
    return records



def measure_authored_rail(reference, x, y, yaw, eye, rgb):
    """Measure one visible STARTAN3 trim without prescribing its art height.

    A horizontal authored rail must have one world height along its original
    finite wall. Fit that one height using the independent WAD intersections;
    this does not allow an arbitrary screen-space slope or a separate height
    per strip. A normal one-pixel raster staircase remains valid.
    """
    line = 7
    side_lines = {id(reference.sides[s]): i for i, original in enumerate(reference.lines)
                  for s in original[5:] if s != 65535}
    columns, rows, reciprocal = [], [], []
    for col in range(3, 80, 8):
        hits = [h for h in reference.intersections((x,y),yaw,(col-.5)/2)
                if side_lines[id(h[7])] == line]
        if not hits:
            continue
        patch = rgb[45:76,8*(col//8):8*(col//8)+8].astype(float)
        luma = patch.mean(axis=(1,2))
        row = int(np.argmin(luma))
        # The authored trim is a complete dark horizontal row with a visible
        # contrast on both sides. Dither dots and vertical panel divisions
        # therefore cannot be mistaken for the rail.
        if (row in (0,30) or np.ptp(patch[row],axis=0).max() != 0 or
                luma[row] > 50 or min(luma[row-1],luma[row+1])-luma[row] < 16):
            continue
        columns.append(col)
        rows.append(row+45)
        reciprocal.append(PROJECTION/hits[0][0])
    if len(columns) < 5:
        return dict(linedef=line,columns=columns,checked=False,
                    exclusion="Fewer than five independently visible complete trim rows.")
    q, observed = np.array(reciprocal), np.array(rows,float)
    height = eye-np.sum(q*(observed+.5-56))/np.sum(q*q)
    expected = 56+(eye-height)*q-.5
    residual = observed-expected
    reversals = [[columns[i],columns[i+1],float(observed[i+1]-observed[i])]
                 for i in range(len(columns)-1)
                 if (observed[i+1]-observed[i])*(expected[i+1]-expected[i]) < 0
                 and abs(observed[i+1]-observed[i]) >= 2]
    return dict(linedef=line,columns=columns,checked=True,observed_rows=rows,
                fitted_world_height=float(height),expected_rows=expected.tolist(),
                residual_rows=residual.tolist(),max_absolute_error=float(max(abs(residual))),
                direction_reversals=reversals,tolerance=1.25,
                passed=bool(max(abs(residual)) <= 1.25 and not reversals))


def check(rom_path, wad_path, modes=(1, 3, 0), report=None, evidence=None, strict=True):
    raw = rom_path.read_bytes()
    wad = Wad(wad_path)
    level = Mission(raw, wad, 7)
    reference = Reference(wad, 7)
    # Explicit diagnostic wait; the fixture records misses of its normal deadline.
    camera = Camera(raw, level, 7, readiness_refreshes=900)
    rows = []
    symbols_path = Path(str(rom_path) + ".debug/symbols.noi")
    symbols = {name: int(value,16) for name,value in re.findall(
        r"^DEF (\S+) (0x\w+)$", symbols_path.read_text(), re.M)}
    hook = symbols["_draw_strip_clipped"]
    observation = {"active": False, "mask": np.zeros((112,160),bool), "strips": []}
    def observe_strip(_):
        if not observation["active"]:
            return
        gb = camera.gb
        col = int(gb.memory[0xffa8])
        top = max(int(gb.register_file.C), int(gb.memory[0xff9d]))
        bottom = min(int(gb.register_file.B), int(gb.memory[0xff9e]))
        if 0 <= col < 20 and 0 <= top < bottom <= 112:
            observation["mask"][top:bottom,8*col:8*col+8] = True
            observation["strips"].append([col,top,bottom])
    camera.gb.hook_register(hook>>16,hook&65535,observe_strip,None)
    try:
        for scene, mission, x, y, yaw in CASES:
            floor = reference.sectors[original_sector(reference, wad, mission, x, y)][0]
            labels, edges = wall_samples(reference, x, y, yaw, floor + 41)
            for mode in modes:
                observation["active"] = False
                gb = camera.view(x-level.ox, level.oy-y, yaw, mode, hidden=range(level.objects))
                clear_actors(gb)
                observation["mask"].fill(False)
                observation["strips"] = []
                observation["active"] = True
                finish_pages(gb)
                observation["active"] = False
                ink, rgb = displayed_ink(gb, with_rgb=True)
                records = measure(ink, rgb, edges, observation["mask"])
                for record in records:
                    record["final_color_strictly_checked"] = bool(mode in (1,3) and record["kind"] == "floor")
                    record["final_color_passed"] = (
                        record["max_visible_color_extension"] is not None and
                        not record["visible_color_missing_columns"] and
                        record["max_visible_color_extension"] <= COLOR_EXTENSION_TOLERANCE
                        if record["final_color_strictly_checked"] else None)
                    record["final_color_exclusion"] = None if record["final_color_strictly_checked"] else (
                        "Textured floor pixels can change ink without a geometric boundary." if mode == 0 else
                        "Ceiling palette/ink can coincide with a uniform wall; painter geometry measured, final-color classification diagnostic only.")
                hooked_lcd = gb.screen.ndarray.copy()
                camera.gb.hook_deregister(hook>>16,hook&65535)
                gb = camera.view(x-level.ox, level.oy-y, yaw, mode, hidden=range(level.objects))
                clear_actors(gb)
                finish_pages(gb)
                unchanged = bool(np.array_equal(hooked_lcd,gb.screen.ndarray))
                camera.gb.hook_register(hook>>16,hook&65535,observe_strip,None)
                assert unchanged, ("Read-only painter hook changed final LCD",scene,yaw,mode)
                row = dict(scene=scene, mission=mission, camera=[x, y, yaw], mode=mode,
                           readiness=camera.last_readiness,
                           edge_count=len(records), edges=records, observer_final_LCD_exact=unchanged,
                           emitted_strips=sorted(set(map(tuple,observation["strips"]))))
                row["authored_rail"] = (measure_authored_rail(reference,x,y,yaw,floor+41,rgb)
                    if scene == "doorway-rise" and mode in (1,3) else None)
                rows.append(row)
                if evidence:
                    evidence.mkdir(parents=True, exist_ok=True)
                    stem = f"{scene}-yaw{yaw}-mode{mode}"
                    Image.fromarray(rgb.astype(np.uint8)).save(evidence / f"{stem}-bg.png")
                    np.savez_compressed(evidence / f"{stem}-pixels.npz", ink=ink, rgb=rgb,
                                        original_labels=labels, emitted_wall_mask=observation["mask"])
                    overlay = Image.fromarray(rgb.astype(np.uint8)).resize((640,448),Image.Resampling.NEAREST)
                    draw = ImageDraw.Draw(overlay)
                    for edge in records:
                        for col, want, got in zip(edge["columns"], edge["expected_rows"], edge["observed_raster_rows"]):
                            draw.line((4*col,4*want,4*col+3,4*want),fill=(255,40,40))
                            if got is not None:
                                draw.line((4*col,4*got+1,4*col+3,4*got+1),fill=(40,255,255))
                    overlay.save(evidence / f"{stem}-traces.png")
                print(json.dumps(dict(scene=scene,yaw=yaw,mode=mode,
                    edges=len(records),max_error=max((r["max_absolute_error"] for r in records if r["max_absolute_error"] is not None),default=None),
                    painter_failures=sum(not r["painter_passed"] for r in records),
                    color_failures=sum(r["final_color_passed"] is False for r in records))),flush=True)
    finally:
        camera.gb.stop(save=False)
    result = dict(rom=str(rom_path.resolve()),rom_sha256=hashlib.sha256(raw).hexdigest(),
        artifact_unchanged=rom_path.read_bytes()==raw,
        symbols_sha256=hashlib.sha256(symbols_path.read_bytes()).hexdigest(),
        script_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
        wad=str(wad_path.resolve()),wad_sha256=hashlib.sha256(wad_path.read_bytes()).hexdigest(),
        measurement="Original finite IWAD wall at original floor/ceiling heights versus opaque raster intervals emitted to draw_strip_clipped, constrained by its public clip bounds. No native depth/projection/surface IDs used. Pixels and visible color extension reported separately; decorative seams excluded from geometry.",
        tolerance=PIXEL_TOLERANCE,color_extension_tolerance=COLOR_EXTENSION_TOLERANCE,records=rows,
        observer_all_final_LCD_exact=all(r["observer_final_LCD_exact"] for r in rows),
        checked_edges=sum(r["edge_count"] for r in rows),
        authored_rail_checks=sum(bool(r["authored_rail"] and r["authored_rail"]["checked"]) for r in rows),
        authored_rail_failures=sum(bool(r["authored_rail"] and r["authored_rail"].get("passed") is False) for r in rows),
        failures=[dict(scene=r["scene"],camera=r["camera"],mode=r["mode"],**edge)
                  for r in rows for edge in r["edges"] if not edge["painter_passed"] or edge["final_color_passed"] is False])
    assert result["artifact_unchanged"], "ROM changed during observation"
    assert result["checked_edges"] >= len(CASES)*len(modes), "Incomplete visible wall coverage"
    if report:
        report.parent.mkdir(parents=True,exist_ok=True)
    result["painter_failures"] = sum(not e["painter_passed"] for r in rows for e in r["edges"])
    result["final_color_checks"] = sum(e["final_color_strictly_checked"] for r in rows for e in r["edges"])
    result["final_color_failures"] = sum(e["final_color_passed"] is False for r in rows for e in r["edges"])
    if report:
        report.write_text(json.dumps(result,indent=2)+"\n")
    if strict:
        assert result["authored_rail_checks"] >= 5*sum(m in (1,3) for m in modes), "Authored rails disappeared or lost measurable contrast"
        assert not result["authored_rail_failures"], f'{result["authored_rail_failures"]}/{result["authored_rail_checks"]} authored rail collinearity checks failed'
        assert not result["failures"], f'{len(result["failures"])}/{result["checked_edges"]} original wall silhouette checks failed'
    return result


if __name__ == "__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--rom",type=Path,required=True)
    p.add_argument("--wad",type=Path,required=True)
    p.add_argument("--modes",type=int,nargs="+",default=(1,3,0))
    p.add_argument("--report",type=Path)
    p.add_argument("--evidence",type=Path)
    p.add_argument("--report-only",action="store_true")
    a=p.parse_args()
    check(a.rom,a.wad,tuple(a.modes),a.report,a.evidence,not a.report_only)
