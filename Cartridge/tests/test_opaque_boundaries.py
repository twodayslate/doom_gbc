"""Check legal views around a finite diagonal wall endpoint against PC Doom.

Original P_CheckPosition, player dimensions and TryMove opening/step rules
corroborate the four fixed camera footprints. A legacy blocked camera remains
in the fixture as an explicitly excluded control. Surface labels come from
actual original PC rasterization; no native depth or cell metadata defines
the expected frame. Regenerate with an original-PC reference carrying the
surface, lower-wall and clearance capture patches from tests/fixtures.
"""

import argparse
import hashlib
import importlib.util
import json
import os
import struct
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np
from PIL import Image

from test_episode_consistency import Camera, Mission, ROOT, Wad
from test_ledge_visibility import clear_actors, finish_pages
from test_plane_geometry import displayed_surfaces
from test_surface_joins import absent_things, original_sector
from test_walls import Reference

FIXTURE = Path(__file__).parent / 'fixtures/pc-opaque-boundaries.npz'
CENTERS = ((-1136, -1520), (-1128, -1512), (-1144, -1512), (-1160, -1512))
POSES = tuple((x, y, yaw) for x, y in CENTERS for yaw in (124, 128, 132))
CONTROLS = tuple((-1144, -1528, yaw) for yaw in (124, 128, 132))
MODES = (1, 3, 0)


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def source_rays(reference, pose):
    """Retain the actual finite sidedefs reached by each native lane center."""
    lines = {side: i for i, line in enumerate(reference.lines)
             for side in line[5:] if side != 65535}
    side_ids = {id(side): i for i, side in enumerate(reference.sides)}
    result = []
    for col in range(20):
        hits = []
        for depth, _u, _f, _c, _bf, _bc, far, side, *_ in reference.intersections(
                pose[:2], pose[2], 4*col+1.5):
            hits.append(dict(linedef=lines[side_ids[id(side)]],
                             near=side[-1], far=(reference.sides[far][-1]
                                                if far != 65535 else None),
                             perpendicular_world_units=depth))
            if far == 65535:
                break
        result.append(dict(column=col, lcd_x=8*col+4, intersections=hits))
    return result


def capture(wad_path, executable, output=FIXTURE, evidence=None):
    """Render fixed original-map cameras and preserve original collision proof."""
    helper = ROOT / 'experiments/audit-surface-join-clearance.py'
    spec = importlib.util.spec_from_file_location('original_clearance', helper)
    clearance = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(clearance)
    wad = Wad(wad_path)
    reference = Reference(wad, 6)
    poses = POSES+CONTROLS
    evidence = evidence or ROOT / 'build/edge-join-audit/legal-opaque-reference'
    evidence.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory() as directory:
        work = Path(directory)
        altered = work / 'actors-hidden.wad'
        altered.write_bytes(absent_things(wad_path))
        track = work / 'cameras'
        track.write_text(''.join(f'{x} {y} {a}\n' for x, y, a in poses))
        rgb, surfaces, collisions = (work / n for n in ('rgb.raw', 'surfaces.raw', 'clearance.txt'))
        subprocess.run([str(executable), '-iwad', str(altered), '-warp', '1', '6',
                        '-skill', '3', '-nosound', '-config', str(work / 'doom.cfg')],
                       cwd=work, capture_output=True, check=True, timeout=90,
                       env=dict(os.environ, CAMERA_TRACK=str(track), POSE_FILE=str(rgb),
                                AUDIT_FILE=str(surfaces), AUDIT_HIDE_WEAPON='1',
                                AUDIT_CLEARANCE_FILE=str(collisions)))
        labels = np.fromfile(surfaces, np.uint8).reshape(-1, 168, 320)
        pixels = np.fromfile(rgb, '<u4').reshape(-1, 200, 320)
        rows = [list(map(int, line.split())) for line in collisions.read_text().splitlines()]
        assert len(labels) == len(pixels) == len(rows) == len(poses)
        records = []
        for index, (pose, row) in enumerate(zip(poses, rows)):
            x, y, yaw, clear, fit, head, step, base, support, ceil, drop, radius, height, blocker = row
            assert tuple((x, y, yaw)) == pose and (radius, height) == (16, 56)
            sector = original_sector(reference, wad, 6, x, y)
            inside, boundary = clearance.bounded_sectors(reference, x, y)
            bounded = sector in inside or sector in boundary
            eligible = bool(bounded and clear and fit and head and step and base == support)
            assert eligible == (index < len(POSES)), (index, pose, row)
            records.append(dict(index=index, mission=6, camera=pose,
                category='legal footprint at reference eye' if eligible else 'blocked legacy control',
                native_assertions_eligible=eligible, original_sector=sector,
                containing_sectors=inside, boundary_sectors=boundary,
                original_check_position=bool(clear), opening_fits=bool(fit),
                head_fits=bool(head), step_reachable=bool(step), floor=base,
                support_floor=support, ceiling=ceil, drop_floor=drop,
                eye=base+41, radius=radius, height=height,
                blocking_linedef=blocker if blocker >= 0 else None,
                finite_source_rays=source_rays(reference, pose)))
            frame = pixels[index, :168]
            color = np.stack([(frame >> shift) & 255 for shift in (16, 8, 0)], axis=-1).astype(np.uint8)
            Image.fromarray(color).save(evidence / f'pc-case{index}.png')
        # Original pixels stay in local build evidence, not the portable label fixture.
        for source in (rgb, surfaces, collisions, track):
            (evidence / source.name).write_bytes(source.read_bytes())
    np.savez_compressed(output, cameras=np.asarray(poses, '<i2'), surfaces=labels,
                        eligible=np.arange(len(poses)) < len(POSES))
    metadata = dict(mission=6, wad_sha256=sha(wad_path), pc_renderer=str(executable),
        pc_renderer_sha256=sha(executable), fixture_sha256=sha(output),
        original_pixels_sha256=sha(evidence / 'rgb.raw'),
        original_surface_labels_sha256=sha(evidence / 'surfaces.raw'),
        original_collision_log_sha256=sha(evidence / 'clearance.txt'),
        capture_patches={name: sha(Path(__file__).parent / 'fixtures' / name)
                         for name in ('pc-surface-capture.patch',
                                      'pc-surface-join-capture.patch',
                                      'pc-surface-join-clearance.patch')},
        method='Fixed cameras, actual original PC pixel/surface output and original player collision; finite original WAD rays. Native geometry never selects expected labels.',
        labels={'1': 'floor', '2': 'ceiling', '3': 'sky', '4-6': 'wall', '8': 'lower wall'},
        scene='Central Processing diagonal wall endpoint and ceiling opening',
        cases=records)
    output.with_suffix('.json').write_text(json.dumps(metadata, indent=2)+'\n')
    (evidence / 'capture.json').write_text(json.dumps(metadata, indent=2)+'\n')
    print(f'Preserved {len(POSES)} legal reference views and {len(CONTROLS)} blocked controls.')


def check(rom, wad_path, report=None, evidence=None):
    data = rom.read_bytes()
    fixture = np.load(FIXTURE)
    metadata = json.loads(FIXTURE.with_suffix('.json').read_text())
    assert metadata['wad_sha256'] == sha(wad_path)
    assert metadata['fixture_sha256'] == sha(FIXTURE)
    assert [tuple(map(int, p)) for p in fixture['cameras']] == list(POSES+CONTROLS)
    wad = Wad(wad_path)
    level = Mission(data, wad, 6)
    camera = Camera(data, level, 6)
    records, failures = [], []
    if evidence:
        evidence.mkdir(parents=True, exist_ok=True)
    try:
        for i in np.flatnonzero(fixture['eligible']):
            pose = tuple(map(int, fixture['cameras'][i]))
            source = np.minimum(fixture['surfaces'][i], 4)
            blocks = source.reshape(14, 12, 20, 16).transpose(0, 2, 1, 3)
            expected = blocks[:, :, 6, 9]
            stable = (blocks == expected[:, :, None, None]).mean((2, 3)) >= .95
            for mode in MODES:
                x, y, yaw = pose
                gb = camera.view(x-level.ox, level.oy-y, yaw, mode, hidden=range(level.objects))
                clear_actors(gb)
                finish_pages(gb)
                actual = displayed_surfaces(gb, mode)
                native_eye = int.from_bytes(bytes([gb.memory[0xc2d9]]), 'little', signed=True)*8+41
                assert native_eye == metadata['cases'][i]['eye'], (pose, native_eye)
                if evidence:
                    Image.fromarray(gb.screen.ndarray[:112, :, :3]).save(evidence / f'case{i}-mode{mode}.png')
                    np.savez_compressed(evidence / f'case{i}-mode{mode}-surfaces.npz',
                                        actual=actual, original=expected, stable=stable)
                for kind in (1, 2, 3, 4):
                    core = stable & (expected == kind)
                    total = int(core.sum())
                    if total < 8:
                        continue
                    missing = int((core & (actual != kind)).sum())
                    row = dict(index=int(i), mission=6, camera=pose, mode=mode, surface=kind,
                               core=total, missing=missing, original_eye=native_eye,
                               practical_category=metadata['cases'][i]['category'])
                    records.append(row)
                    if missing > max(2, int(total*.03)):
                        failures.append(row)
    finally:
        camera.gb.stop(save=False)
    result = dict(rom=str(rom.resolve()), rom_sha256=sha(rom), fixture_sha256=sha(FIXTURE),
        wad_sha256=sha(wad_path), asserted_native_views=len(POSES)*len(MODES),
        excluded_controls=[r for r in metadata['cases'] if not r['native_assertions_eligible']],
        method='Actual published native surface coverage compared with original PC stable surface interiors. Original legal clearance and finite source rays are retained in fixture metadata. Same95%stable interiors and3%/2cell coverage criterion as original general-plane test.',
        records=records, failures=failures)
    if report:
        report.write_text(json.dumps(result, indent=2)+'\n')
    print(json.dumps(dict(rom_sha256=result['rom_sha256'], native_views=result['asserted_native_views'],
                         failed_surface_checks=len(failures), excluded_blocked_controls=len(CONTROLS))))
    assert not failures, f'{len(failures)} legal original-PC surface coverage checks failed'


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--rom', type=Path, default=ROOT / 'build/doom.gbc')
    parser.add_argument('--wad', type=Path, required=True)
    parser.add_argument('--capture-pc', type=Path)
    parser.add_argument('--report', type=Path)
    parser.add_argument('--evidence', type=Path)
    args = parser.parse_args()
    if args.capture_pc:
        capture(args.wad.resolve(), args.capture_pc.resolve(), evidence=args.evidence)
    else:
        check(args.rom, args.wad, args.report, args.evidence)
