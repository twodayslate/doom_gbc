"""Check three upper-wall regressions against original Doom and native offers.

The reference tags original upper-wall draws 9, preserving original geometry.
Finite original WAD rays and those labels define visible face interiors. Native
hooks observe real accepted draw_strip calls and query decisions, grouped at
video_present. They do not define expected geometry or prove final texture
composition. An unhooked pass checks identical native frame output first.

Capture with a private PC checkout carrying pc-surface-capture.patch, then
pc-surface-join-capture.patch and pc-upper-offer-capture.patch. A separate
clearance renderer additionally carries pc-surface-join-clearance.patch.
"""
import argparse
import hashlib
import json
import os
import re
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / 'tests'), str(ROOT / 'tools')]
from test_episode_consistency import Camera, Mission, Wad, position
from test_ledge_visibility import clear_actors, finish_pages
from test_surface_joins import absent_things, displayed_ink, original_sector
from test_walls import Reference, name

FIXTURE = ROOT / 'tests/fixtures/pc-upper-offers.npz'
MODES = (1, 0, 3)
PROJECTION = 320 / 3
# Original WAD coordinates, native yaw, joined original linedefs, far owner.
# The first M8 failure is at 223/226, not the different corner 226/228 toward
# which the initial exploratory camera happened to be aimed.
CASES = (
    (3, -2433, -955, 72, (349, 350), 156, 'Toxin Refinery ceiling fork'),
    (8, 389, 2638, 240, (223, 226), 31, 'Phobos Anomaly left ceiling fork'),
    (8, 389, 2638, 248, (228, 229), 31, 'Phobos Anomaly right ceiling fork'),
)
NEIGHBORS = (('reported', 0, 0, 0), ('yaw_minus4', 0, 0, -4),
             ('yaw_plus4', 0, 0, 4), ('x_minus4', -4, 0, 0),
             ('x_plus4', 4, 0, 0))


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def catalog():
    return [dict(case=i, neighbor=label, mission=n, camera=[x+dx, y+dy, (yaw+dyaw) % 256],
                 lines=list(lines), owner=owner, scene=scene)
            for i, (n, x, y, yaw, lines, owner, scene) in enumerate(CASES)
            for label, dx, dy, dyaw in NEIGHBORS]


def catalog_sha():
    return hashlib.sha256(json.dumps(catalog(), sort_keys=True).encode()).hexdigest()


def point_in_sector(reference, sector, x, y):
    """Reject BSP's unbounded leaves using actual finite sector boundaries."""
    inside = False
    for a, b, _flags, _kind, _tag, right, left in reference.lines:
        owners = [reference.sides[s][-1] if s != 65535 else -1 for s in (right, left)]
        if owners[0] == owners[1] or sector not in owners:
            continue
        ax, ay = reference.vertices[a]; bx, by = reference.vertices[b]
        cross = (x-ax)*(by-ay)-(y-ay)*(bx-ax)
        if cross == 0 and min(ax, bx) <= x <= max(ax, bx) and min(ay, by) <= y <= max(ay, by):
            return True
        if (ay > y) != (by > y) and x < ax+(y-ay)*(bx-ax)/(by-ay):
            inside = not inside
    return inside


def independent_faces(reference, entry, pc):
    """20 native center rays, corroborated by original upper-wall pixels."""
    x, y, yaw = entry['camera']
    sector = original_sector(reference, reference.wad, entry['mission'], x, y)
    eye = reference.sectors[sector][0]+41
    side_lines = {side: i for i, line in enumerate(reference.lines)
                  for side in line[5:] if side != 65535}
    side_ids = {id(side): i for i, side in enumerate(reference.sides)}
    native = pc[np.floor((np.arange(112)+.5)*1.5).astype(int)[:, None],
                (2*np.arange(160)+1)[None, :]]
    mask = np.zeros((20, 112), bool)
    near = np.full((20, 112), -1, np.int16)
    line_map = near.copy()
    depth_map = np.full((20, 112), np.nan, np.float32)
    for column in range(20):
        hits = reference.intersections((x, y), yaw, 4*column+1.5)
        for row in range(112):
            for depth, _u, floor, ceil, bf, bc, far, side, *_ in hits:
                world_z = eye+(56-(row+.5))*depth/PROJECTION
                if world_z <= floor or world_z >= ceil or far == 65535:
                    break
                if world_z < bf and bf > floor:
                    break
                if world_z > bc and bc < ceil:
                    line = side_lines[side_ids[id(side)]]
                    if (reference.sides[far][-1] == entry['owner'] and
                            line in entry['lines'] and native[row, 8*column+4] == 9):
                        mask[column, row] = True
                        near[column, row] = side[-1]
                        line_map[column, row] = line
                        depth_map[column, row] = depth/4
                    break
                if name(side[4]) != '-':
                    break
    # One row inside both boundaries preserves the short 8-world-unit M3
    # upper face and the clipped M8 face without scoring a quantized boundary.
    core = mask & np.roll(mask, -1, axis=1) & np.roll(mask, 1, axis=1)
    core[:, 0] = core[:, -1] = False
    return mask, core, near, line_map, depth_map, native, dict(
        original_sector=sector, original_eye=eye,
        inside_original_sector_polygon=point_in_sector(reference, sector, x, y))


def clearance_record(row):
    x, y, yaw, clear, fit, head, step, base, floor, ceil, drop, radius, height, blocker = row
    assert (radius, height) == (16, 56)
    return dict(camera=[x, y, yaw], original_check_position=bool(clear),
        opening_fits=bool(fit), head_fits=bool(head), step_reachable=bool(step),
        bsp_floor=base, support_floor=floor, support_eye_delta=floor-base,
        ceiling=ceil, drop_floor=drop, radius=radius, height=height,
        blocking_linedef=blocker if blocker >= 0 else None,
        local_practical_footprint=bool(clear and fit and head and step))


def capture(wad_path, renderer, clearance_renderer, fixture):
    wad = Wad(wad_path); entries = catalog()
    masks, cores, near_maps, line_maps, depths, labels, records = [], [], [], [], [], [], []
    with TemporaryDirectory() as directory:
        work = Path(directory); altered = work/'actors-hidden.wad'
        altered.write_bytes(absent_things(wad_path))
        for number in sorted({e['mission'] for e in entries}):
            selected = [e for e in entries if e['mission'] == number]
            track = work/'cameras'
            track.write_text(''.join(f'{e["camera"][0]} {e["camera"][1]} {e["camera"][2]}\n' for e in selected))
            surface, clearance = work/'surfaces.raw', work/'clearance.txt'
            clearance.unlink(missing_ok=True)
            common = dict(os.environ, CAMERA_TRACK=str(track), POSE_FILE='/dev/null', AUDIT_HIDE_WEAPON='1')
            for executable, environment in ((renderer, dict(common, AUDIT_FILE=str(surface))),
                    (clearance_renderer, dict(common, AUDIT_FILE='/dev/null', AUDIT_CLEARANCE_FILE=str(clearance)))):
                subprocess.run([str(executable), '-iwad', str(altered), '-warp', '1', str(number),
                    '-skill', '3', '-nosound', '-config', str(work/'doom.cfg')], cwd=work,
                    check=True, capture_output=True, timeout=90, env=environment)
            frames = np.fromfile(surface, np.uint8).reshape(-1, 168, 320)
            checks = [clearance_record(list(map(int, row.split()))) for row in clearance.read_text().splitlines()]
            assert len(frames) == len(checks) == len(selected)
            assert np.any(frames == 9), 'Upper-wall PC instrumentation tag9 missing'
            reference = Reference(wad, number)
            for entry, pc, check in zip(selected, frames, checks):
                assert entry['camera'] == check['camera']
                mask, core, near, source, depth, label, origin = independent_faces(reference, entry, pc)
                practical = check['local_practical_footprint'] and origin['inside_original_sector_polygon']
                eligible = practical and check['support_eye_delta'] == 0 and bool(core.any())
                masks.append(mask); cores.append(core); near_maps.append(near)
                line_maps.append(source); depths.append(depth); labels.append(label)
                records.append(dict(**entry, **origin, clearance=check,
                    practical_player_footprint=practical, reference_eye_eligible=eligible,
                    visible_samples=int(mask.sum()), core_samples=int(core.sum()),
                    expected_columns=np.flatnonzero(core.any(1)).tolist()))
    assert len(records) == 15
    assert all(r['reference_eye_eligible'] for r in records if r['neighbor'] == 'reported'), records
    fixture.parent.mkdir(parents=True, exist_ok=True)
    np.savez_compressed(fixture, masks=np.array(masks), cores=np.array(cores),
                        near=np.array(near_maps), source_lines=np.array(line_maps),
                        depths=np.array(depths), labels=np.array(labels))
    provenance = dict(wad_sha256=sha(wad_path), catalog_sha256=catalog_sha(),
        pc_renderer=str(renderer), pc_renderer_sha256=sha(renderer),
        clearance_renderer=str(clearance_renderer), clearance_renderer_sha256=sha(clearance_renderer),
        instrumentation_patches={n:sha(ROOT/'tests/fixtures'/n) for n in
            ('pc-surface-capture.patch', 'pc-surface-join-capture.patch',
             'pc-upper-offer-capture.patch', 'pc-surface-join-clearance.patch')},
        method='Original software-renderer upper-wall tag9 and finite WAD rays. Actual original P_CheckPosition/P_TryMove clearance plus finite sector polygon containment. Non-player Things hidden. Every requested neighbor is retained, including ineligible probes.',
        cases=records)
    fixture.with_suffix('.json').write_text(json.dumps(provenance, indent=2)+'\n')
    print(json.dumps(dict(captured=len(records), eligible=sum(r['reference_eye_eligible'] for r in records))))


def definitions(path):
    return {n:int(v, 16) for n, v in re.findall(r'^DEF (\S+) (0x[0-9A-Fa-f]+)$', path.read_text(), re.M)}


def hook_addresses(raw, symbols):
    bank = symbols['_draw_native_columns'] >> 16
    payload = raw[bank*0x4000:(bank+1)*0x4000]
    queries = list(re.finditer(rb'\x21\x0e\xd4\x5e\x2c\x56\xcd..\xb7', payload, re.S))
    assert len(queries) == 1, ('Native query hook signature changed', len(queries))
    # Accepted, viewport-clipped pixel span after both early returns, before
    # the texture renderer rounds its tile interior. This still measures an
    # actual geometry offer, not final pixels or texture descriptor accuracy.
    if '_draw_strip_clipped' in symbols:
        clipped = symbols['_draw_strip_clipped']
        assert clipped >> 16 == bank, 'Upper offer moved to another code bank'
        start = (clipped & 65535)-0x4000
        assert payload[start:start+3] == bytes.fromhex('f09db9')
        assert payload[start+6:start+9] == bytes.fromhex('f09eb8')
        assert payload[start+12:start+18] == bytes.fromhex('7891c8d8f0d5')
        strip_address = (clipped & 65535)+16
    else:
        strips = list(re.finditer(rb'\xf0\xd5\xb7\x28.\xc5\xd5\xcd..\xd1\xc1\xb8', payload, re.S))
        assert len(strips) == 1, ('Native strip hook signature changed', len(strips))
        start = strips[0].start()
        assert payload[start+28:start+34] == bytes.fromhex('7891c8d8f0d5')
        strip_address = 0x4000+start+32
    return bank, strip_address, 0x4000+queries[0].start()+9


def ranges(mask):
    indices = np.flatnonzero(mask); result = []
    for value in indices:
        if result and value == result[-1][1]:result[-1][1] += 1
        else:result.append([int(value), int(value)+1])
    return result


def audit(rom, wad_path, symbols_path, fixture, output):
    raw = rom.read_bytes(); wad = Wad(wad_path); metadata = json.loads(fixture.with_suffix('.json').read_text())
    assert metadata['wad_sha256'] == sha(wad_path)
    assert metadata['catalog_sha256'] == catalog_sha()
    expected = np.load(fixture); symbols = definitions(symbols_path)
    bank, strip_address, query_address = hook_addresses(raw, symbols)
    present = symbols['_video_present']; unhooked, records = {}, []
    for number in sorted({e['mission'] for e in metadata['cases']}):
        level = Mission(raw, wad, number)
        selected = [(i,e) for i,e in enumerate(metadata['cases']) if e['mission'] == number]
        # Fresh emulator, no breakpoints or ROM overrides beyond the shared
        # test camera/hidden Things fixture. Preserve the exact artifact hash.
        camera = Camera(raw, level, number)
        try:
            for index, entry in selected:
                x, y, yaw = entry['camera']
                for mode in MODES:
                    gb = camera.view(x-level.ox, level.oy-y, yaw, mode, hidden=range(level.objects))
                    clear_actors(gb); finish_pages(gb)
                    _ink, rgb = displayed_ink(gb, True)
                    floor = int(gb.memory[0xc2d9]); floor -= 256 if floor >= 128 else 0
                    unhooked[index, mode] = dict(bg_sha256=hashlib.sha256(rgb.tobytes()).hexdigest(),
                        player=list(position(gb)), view_floor_bin=floor, eye=floor*8+41,
                        matches_original_eye=floor*8+41==entry['original_eye'])
        finally:camera.gb.stop(save=False)
        camera = Camera(raw, level, number); gb = camera.gb
        pending_offers, pending_queries, frames, target = [], [], [], [None]
        def valid_pose():
            entry = target[0]
            return entry is not None and position(gb) == (entry['camera'][0]-level.ox, level.oy-entry['camera'][1]) and gb.memory[0xc197] == entry['camera'][2]
        def strip_hook(_):
            if not valid_pose() or gb.memory[0xffd5] != 0:return
            near, far = gb.memory[0xd40e:0xd410]
            if far != target[0]['owner']:return
            reg = gb.register_file
            pending_offers.append((int(gb.memory[0xffa8]), int(near), int(far),
                int(reg.C), int(reg.B), int(gb.memory[0xce03])))
        def query_hook(_):
            if not valid_pose():return
            near, far = gb.memory[0xd40e:0xd410]
            if far == target[0]['owner']:
                pending_queries.append((int(gb.memory[0xffa8]), int(near), int(far),
                    int(gb.register_file.A), int(gb.memory[0xcec1]), int(gb.memory[0xcec3])))
        def present_hook(_):
            if pending_offers or pending_queries:
                frames.append((sorted(set(pending_offers)), sorted(set(pending_queries))))
                pending_offers.clear(); pending_queries.clear()
        gb.hook_register(bank, strip_address, strip_hook, None)
        gb.hook_register(bank, query_address, query_hook, None)
        gb.hook_register(present >> 16, present & 65535, present_hook, None)
        try:
            for index, entry in selected:
                x, y, yaw = entry['camera']; core = expected['cores'][index]
                for mode in MODES:
                    target[0] = entry; pending_offers.clear(); pending_queries.clear(); frames.clear()
                    camera.view(x-level.ox, level.oy-y, yaw, mode, hidden=range(level.objects))
                    clear_actors(gb); finish_pages(gb)
                    assert frames, ('No upper-wall frame observed', entry, mode)
                    offers, queries = frames[-1]; coverage = np.zeros((20,112), bool)
                    # Tolerance applies only to a real upper-face offer into
                    # the expected owner at the independently expected depth
                    # and front ceiling, excluding an unrelated wall behind.
                    for column, near, far, top, bottom, depth in offers:
                        if column >= 20 or near >= len(level.native):continue
                        for row in range(max(0,top-2),min(112,bottom+2)):
                            source_near = int(expected['near'][index,column,row])
                            if source_near < 0:continue
                            if (abs(depth-float(expected['depths'][index,column,row])) <= 3 and
                                    level.native[near][1]*8 == level.sectors[source_near][1]):
                                coverage[column,row] = True
                    missing = core & ~coverage
                    _ink, rgb = displayed_ink(gb, True)
                    native_sha = hashlib.sha256(rgb.tobytes()).hexdigest()
                    same = native_sha == unhooked[index,mode]['bg_sha256']
                    records.append(dict(case=entry['case'], neighbor=entry['neighbor'], mission=number,
                        camera=entry['camera'], lines=entry['lines'], owner=entry['owner'], mode=mode,
                        reference_eye_eligible=entry['reference_eye_eligible'],
                        practical_player_footprint=entry['practical_player_footprint'],
                        core_samples=int(core.sum()), missing_core_samples=int(missing.sum()),
                        missing_columns=[dict(column=c,lcd_x=[8*c,8*c+8],missing_rows=ranges(missing[c])) for c in range(20) if missing[c].any()],
                        offers=[dict(column=c,near=n,far=f,top=t,bottom=b,depth_bin=z) for c,n,f,t,b,z in offers],
                        queries=[dict(column=c,near=n,far=f,depth_bin=z,status=s,source_near=a) for c,n,f,z,s,a in queries],
                        captured_full_frames=len(frames), unhooked=unhooked[index,mode],
                        hooked_bg_sha256=native_sha, hook_output_matches_unhooked=same))
        finally:gb.stop(save=False)
    failures = [r for r in records if r['reference_eye_eligible'] and r['missing_core_samples']]
    mismatches = [r for r in records if not r['hook_output_matches_unhooked']]
    eye_mismatches = [r for r in records if r['reference_eye_eligible'] and not r['unhooked']['matches_original_eye']]
    result = dict(rom=str(rom.resolve()), rom_sha256=hashlib.sha256(raw).hexdigest(),
        artifact_unchanged=sha(rom)==hashlib.sha256(raw).hexdigest(), symbols_sha256=sha(symbols_path),
        fixture_sha256=sha(fixture), fixture_metadata_sha256=sha(fixture.with_suffix('.json')),
        script_sha256=sha(Path(__file__)), wad_sha256=sha(wad_path),
        measurement='Original finite-ray upper-face interiors corroborated by PC tag9, versus accepted native upper draw_strip offers. Full-frame offers and query decisions observed on a second identical run. Unhooked RGB identity is checked. Does not prove final texture pegging/compositing.',
        original_cases=3, probes=len(metadata['cases']), checked=len(records),
        failing_eligible_checks=len(failures), hook_output_mismatches=len(mismatches),
        native_eye_mismatches=len(eye_mismatches),
        records=records)
    output.parent.mkdir(parents=True,exist_ok=True); output.write_text(json.dumps(result,indent=2)+'\n')
    print(json.dumps({k:result[k] for k in ('rom_sha256','probes','checked','failing_eligible_checks','hook_output_mismatches')}))
    assert result['artifact_unchanged'], 'Cartridge changed during audit'
    assert not mismatches, 'Instrumentation changed native output'
    assert not eye_mismatches, 'Native camera height differs from original reference'
    assert not failures, f'{len(failures)} upper-wall geometry offer checks failed; see report'
    return result


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--rom', type=Path)
    p.add_argument('--wad', type=Path, required=True)
    p.add_argument('--symbols', type=Path)
    p.add_argument('--fixture', type=Path, default=FIXTURE)
    p.add_argument('--capture-pc', type=Path)
    p.add_argument('--pc-clearance-renderer', type=Path)
    p.add_argument('--output', type=Path)
    a = p.parse_args()
    if a.capture_pc:
        assert a.pc_clearance_renderer, '--pc-clearance-renderer is required for fixture capture'
        capture(a.wad.resolve(), a.capture_pc.resolve(), a.pc_clearance_renderer.resolve(), a.fixture)
    else:
        assert a.rom and a.output, '--rom and --output are required for native audit'
        audit(a.rom, a.wad, a.symbols or Path(str(a.rom)+'.debug/symbols.noi'), a.fixture, a.output)
