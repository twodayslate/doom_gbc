"""Measure visible step crests at original Doom sector junctions, pixel by pixel.

An ordinary wall/floor label misses a blank dark tile which still belongs to a
wall palette. This test instead checks that a PC-visible lower-wall crest has
visible edge ink within two native pixels, including every column at a join.
The independent fixture comes from original Doom with only lower-wall draws
labelled 8. Original WAD rays identify the joined sidedefs and corroborate their
visible heights. Neither native depth arrays nor native boundary data select
or define the expected contour. The fixture contains labels, not IWAD artwork.

To regenerate, apply fixtures/pc-surface-join-capture.patch after the existing
pc-surface-capture.patch to a private PC reference checkout, build it, then run
  python test_surface_joins.py --wad doom1.wad --capture-pc /path/to/doomgeneric
The PC weapon and all non-player Things are hidden for geometry measurement.
Native probes decode the actual published BG page under the foreground weapon.
"""
import argparse
import hashlib
import json
import math
import os
import struct
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np
from PIL import Image

from test_episode_consistency import Camera, Mission, ROOT, Wad
from test_ledge_visibility import clear_actors, finish_pages
from test_walls import Reference, level_chunks, name

FIXTURE = Path(__file__).parent / 'fixtures/pc-surface-joins.npz'
METADATA = FIXTURE.with_suffix('.json')
MODES = (1, 3, 0)
PROJECTION = 160*112/168
# Original-WAD coordinates, native yaw, and original joined linedefs. These
# fixed cameras predate the new native join pass; their expected image is PC.
BASE_CASES = (
    (1, 235, -3248, 124, (91, 95), 'Hangar landing left turn'),
    (1, 235, -3248, 128, (91, 95), 'Hangar landing reported join'),
    (1, 235, -3248, 132, (91, 95), 'Hangar landing right turn'),
    (1, 235, -3232, 128, (91, 95), 'Hangar landing center'),
    (1, 235, -3216, 128, (91, 92), 'Hangar landing opposite corner'),
    (1, 325, -3232, 128, (91, 95), 'Hangar landing lower approach'),
    (1, 1368, -3144, 0, (164, 165), 'Hangar side platform'),
    (2, 104, 344, 192, (394, 395), 'Nuclear Plant three-sector join'),
    (2, 40, -8, 192, (115, 116), 'Nuclear Plant shallow step'),
    (3, -3144, -840, 64, (282, 283), 'Toxin Refinery raised step'),
    (3, -1224, -2328, 224, (485, 486), 'Toxin Refinery angled platform'),
    (4, -488, -120, 192, (616, 618), 'Command Control tall platform'),
    (5, -760, 1240, 192, (806, 807), 'Phobos Lab shallow join'),
    (6, 280, 1192, 128, (679, 680), 'Central Processing platform'),
    (6, 1960, -56, 64, (282, 283), 'Central Processing angled step'),
    (7, 1272, -504, 128, (426, 427), 'Computer Station shallow join'),
    (7, -728, 408, 128, (885, 886), 'Computer Station tall platform'),
    (8, 520, 2776, 32, (225, 226), 'Phobos Anomaly three-height join'),
    (8, 40, -216, 0, (13, 14), 'Phobos Anomaly entrance join'),
    (9, -568, 1224, 32, (490, 491), 'Military Base near shallow join'),
    (9, -504, 1288, 32, (470, 471), 'Military Base angled shallow join'),
    (2, 187, 328, 144, (391, 392), 'Nuclear Plant visible three-sector join'),
    (3, -868, -2129, 56, (486, 487), 'Toxin Refinery visible angled platform'),
    (4, -492, 87, 56, (616, 618), 'Command Control visible tall platform'),
    (7, -924, 447, 56, (885, 886), 'Computer Station visible tall platform'),
    (8, 459, -220, 24, (17, 18), 'Phobos Anomaly visible entrance join'),
    (9, -389, 1209, 48, (472, 473), 'Military Base visible shallow join'),
)

CAMERAS = Path(__file__).parent / 'fixtures/pc-surface-join-cameras.json'
SURVEY = json.loads(CAMERAS.read_text())['cases']
CASES = list(BASE_CASES)
_known = {(c[0], *c[1:4], tuple(sorted(c[4]))) for c in CASES}
for _record in SURVEY:
    _case = _record['case']
    _key = (_case[0], *_case[1:4], tuple(sorted(_case[4])))
    if _key not in _known:
        _known.add(_key)
        CASES.append((*_case[:4], tuple(_case[4]), _case[5]))
CASES = tuple(CASES)
SURVEY_BY_CASE = {(r['case'][0], *r['case'][1:4], tuple(sorted(r['case'][4]))): r
                  for r in SURVEY}


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def original_sector(reference, wad, number, x, y):
    chunks = level_chunks(wad, 1, number)
    nodes = list(struct.iter_unpack('<12h2H', chunks['NODES']))
    segs = list(struct.iter_unpack('<6H', chunks['SEGS']))
    leaves = [reference.sides[reference.lines[segs[first][3]][5+segs[first][4]]][-1]
              for _, first in struct.iter_unpack('<2H', chunks['SSECTORS'])]
    node = len(nodes)-1
    while not node & 0x8000:
        nx, ny, dx, dy, *_, right, left = nodes[node]
        node = left if (x-nx)*dy <= (y-ny)*dx else right
    return leaves[node & 0x7fff]


def original_contour(reference, wad, case, pc):
    """Select only the independently visible joined lower-wall crest."""
    number, x, y, yaw, targets, _label = case
    common = set(reference.lines[targets[0]][:2]) & set(reference.lines[targets[1]][:2])
    assert len(common) == 1, case
    vx, vy = reference.vertices[common.pop()]
    angle = -yaw*math.tau/256
    dx, dy = vx-x, vy-y
    depth = dx*math.cos(angle)+dy*math.sin(angle)
    screen = 80+80*(dx*math.sin(angle)-dy*math.cos(angle))/depth
    sector = original_sector(reference, wad, number, x, y)
    eye = reference.sectors[sector][0]+41
    side_lines = {side: i for i, line in enumerate(reference.lines)
                  for side in line[5:] if side != 65535}
    side_ids = {id(side): i for i, side in enumerate(reference.sides)}
    crest = np.full(160, np.nan, np.float32)
    source = np.full(160, -1, np.int16)
    projected = np.full(160, np.nan, np.float32)
    xx = 2*np.arange(160)+1
    yy = np.floor((np.arange(112)+.5)*1.5).astype(int)
    pc_native = pc[yy[:, None], xx[None, :]]
    for col in range(max(0, math.floor(screen)-12), min(160, math.ceil(screen)+13)):
        hits = reference.intersections((x, y), yaw, (col-.5)/2)
        candidates = []
        for hit in hits:
            z, _u, floor, ceil, higher, _hc, far, side, *_ = hit
            line = side_lines[side_ids[id(side)]]
            if line not in targets or far == 65535 or higher <= floor:
                continue
            top = 56+(eye-higher)*PROJECTION/z
            foot = 56+(eye-floor)*PROJECTION/z
            if not 4 <= top <= 104 or foot-top < 3:
                continue
            # Confirm the original ray really reaches this lower face just
            # below its crest; a foreground floor or wall can hide the join.
            visible = None
            row = top+min(2.0, (foot-top)/2)
            for h in hits:
                d, _u, f, c, bf, bc, other, current, *_ = h
                world_z = eye+(56-row)*d/PROJECTION
                if world_z <= f or world_z >= c:
                    break
                if other == 65535:
                    break
                if world_z < bf and bf > f:
                    visible = side_lines[side_ids[id(current)]]
                    break
                if world_z > bc and bc < c:
                    break
                if name(current[4]) != '-':
                    break
            if visible != line:
                continue
            # Original PC labels corroborate the crest at full pixel sampling.
            # Nearest-neighbor center sampling changes a boundary by <=1 row.
            rows = []
            for r in range(max(1, math.floor(top)-2), min(109, math.ceil(top)+3)):
                if pc_native[r, col] == 8 and pc_native[r-1, col] != 8:
                    if np.count_nonzero(pc_native[r:min(112, r+3), col] == 8) >= 2:
                        rows.append(r)
            if rows:
                candidates.append((abs(min(rows, key=lambda r:abs(r-top))-top),
                                   min(rows, key=lambda r:abs(r-top)), top, line))
        if candidates:
            _, row, top, line = min(candidates)
            crest[col], projected[col], source[col] = row, top, line
    return crest, projected, source, pc_native, dict(
        original_sector=sector, eye=eye, join=[vx, vy], projected_join_x=screen,
        selected_columns=int(np.isfinite(crest).sum()))


def absent_things(wad_path):
    raw = bytearray(wad_path.read_bytes())
    _, count, directory = struct.unpack_from('<4sII', raw)
    lumps = list(struct.iter_unpack('<II8s', raw[directory:directory+16*count]))
    for number in range(1, 10):
        marker = next(i for i, row in enumerate(lumps)
                      if row[2].rstrip(b'\0') == f'E1M{number}'.encode())
        offset, size, _ = lumps[marker+1]
        for at in range(offset, offset+size, 10):
            if struct.unpack_from('<h', raw, at+6)[0] != 1:
                struct.pack_into('<h', raw, at+8, 0)
    return raw


def capture(wad_path, executable, output=FIXTURE):
    """Capture only original lower-wall labels; geometry/art are unchanged."""
    wad = Wad(wad_path)
    crests, projected, sources, labels, cases, records = [], [], [], [], [], []
    rejected = []
    with TemporaryDirectory() as directory:
        work = Path(directory)
        altered = work/'reference.wad'; altered.write_bytes(absent_things(wad_path))
        for number in range(1, 10):
            local = [(i, c) for i, c in enumerate(CASES) if c[0] == number]
            track = work/'cameras'; track.write_text(''.join(
                f'{c[1]} {c[2]} {c[3]}\n' for _, c in local))
            surface = work/'surfaces.raw'
            subprocess.run([str(executable), '-iwad', str(altered), '-warp', '1',
                            str(number), '-skill', '3', '-nosound', '-config',
                            str(work/'doom.cfg')], cwd=work, check=True,
                           capture_output=True, timeout=90, env=dict(os.environ,
                           CAMERA_TRACK=str(track), POSE_FILE=str(work/'rgb.raw'),
                           AUDIT_FILE=str(surface), AUDIT_HIDE_WEAPON='1'))
            frames = np.fromfile(surface, np.uint8).reshape(-1, 168, 320)
            assert np.any(frames == 8), 'PC reference needs pc-surface-join-capture.patch'
            reference = Reference(wad, number)
            for (index, case), pc in zip(local, frames):
                crest, raw, source, label, record = original_contour(reference, wad, case, pc)
                entry = dict(index=index, mission=number, camera=list(case[1:4]),
                             lines=list(case[4]), scene=case[5], **record)
                catalog = SURVEY_BY_CASE.get((number,*case[1:4],tuple(sorted(case[4]))), {})
                entry['kind'] = catalog.get('kind', 'joined rises')
                if 'canonical_owner' in catalog:
                    entry['canonical_owner'] = catalog['canonical_owner']
                if record['selected_columns'] < 8:
                    rejected.append(entry)
                    continue
                records.append(entry); cases.append(index); crests.append(crest)
                projected.append(raw); sources.append(source); labels.append(label)
    np.savez_compressed(output, cases=np.array(cases, np.uint16),
        crests=np.array(crests), projected=np.array(projected),
        source_lines=np.array(sources), labels=np.array(labels, np.uint8))
    metadata = dict(wad=str(wad_path), wad_sha256=sha(wad_path),
        pc_renderer=str(executable), pc_renderer_sha256=sha(executable),
        capture_patch_sha256=sha(Path(__file__).parent/'fixtures/pc-surface-join-capture.patch'),
        case_catalog_sha256=hashlib.sha256(json.dumps(CASES).encode()).hexdigest(),
        cases=records, rejected=rejected,
        labels={'8':'original lower wall','1':'floor','2':'ceiling','3':'sky'},
        native_measurement='Published BG edge ink within two pixels of original visible crest; no native depth data.')
    output.with_suffix('.json').write_text(json.dumps(metadata, indent=2)+'\n')
    covered = {CASES[i][0] for i in cases}
    print(f'Captured {len(cases)} original lower-face joins across {len(covered)} maps; {len(rejected)} candidates not sufficiently visible.')
    assert set(CASES[i][0] for i in cases) == set(range(1, 10)), rejected


def displayed_ink(gb, with_rgb=False):
    """Decode every actual BG pixel, including bank, flip and signed tile IDs."""
    lcd = gb.memory[0xff40]
    page = 0x9c00 if lcd & 8 else 0x9800
    tiles, attrs = [np.asarray(gb.memory[b, page:page+448]).reshape(14,32)
                    for b in (0,1)]
    vram = np.asarray([gb.memory[b, 0x8000:0x9800] for b in (0,1)])
    y, x = np.indices((112,160))
    tile, attr = tiles[y//8,x//8], attrs[y//8,x//8]
    if not lcd & 16:
        tile = np.where(tile < 128, tile+256, tile)
    row = np.where(attr & 64, 7-y%8, y%8)
    bit = np.where(attr & 32, x%8, 7-x%8)
    bank = (attr >> 3) & 1
    address = tile*16+2*row
    ink = ((vram[bank,address] >> bit)&1) | (((vram[bank,address+1] >> bit)&1)<<1)
    if with_rgb:
        # Read the real CGB palette through its public I/O ports. Restore the
        # index register so observation cannot change the next palette write.
        previous = gb.memory[0xff68]
        raw = []
        for index in range(64):
            gb.memory[0xff68] = index
            raw.append(gb.memory[0xff69])
        gb.memory[0xff68] = previous
        packed = np.asarray(raw[::2], np.uint16) | (np.asarray(raw[1::2], np.uint16)<<8)
        colors = np.stack([(packed>>shift)&31 for shift in (0,5,10)], axis=-1).reshape(8,4,3)*8
        assert len(np.unique(colors.reshape(-1,3), axis=0)) > 4, 'CGB palette was inaccessible'
        return ink, colors[attr&7,ink].astype(np.int16)
    return ink


def visible_edges(rgb, col, target, radius=2):
    """Find visible height edges without prescribing a material's bright ink.

    Average each two-row band to cancel the stationary alternating dither.
    A real edge may be bright or dark; at least one channel must change by
    one CGB color quantum (8/255). A constant missing-face tile has zero
    contrast, even though its palette still classifies it as a wall.
    """
    result = []
    for row in range(max(2,target-radius), min(110,target+radius+1)):
        above = rgb[row-2:row,col].mean(0)
        below = rgb[row:row+2,col].mean(0)
        contrast = float(np.max(np.abs(above-below)))
        if contrast >= 8:
            result.append((row,contrast))
    return result


def intervals(values):
    result=[]
    for x in values:
        if result and x == result[-1][-1]+1:result[-1].append(int(x))
        else:result.append([int(x)])
    return [[v[0],v[-1]] for v in result]


def check(rom_path, wad_path, fixture_path=FIXTURE, report=None, evidence=None, mission=None):
    fixture=np.load(fixture_path);data=rom_path.read_bytes();wad=Wad(wad_path)
    artifact_sha=hashlib.sha256(data).hexdigest()
    metadata=json.loads(fixture_path.with_suffix('.json').read_text())
    assert metadata['wad_sha256'] == sha(wad_path), 'Fixture WAD mismatch'
    assert metadata['case_catalog_sha256'] == hashlib.sha256(json.dumps(CASES).encode()).hexdigest(), 'Fixture camera catalog mismatch'
    covered = {CASES[int(i)][0] for i in fixture['cases']}
    assert covered == set(range(1,10)) or mission in covered, ('Incomplete reference fixture', covered)
    rows=[];failures=[]
    reference_cases = {r['index']:r for r in metadata['cases']}
    for number in range(1,10):
        if mission is not None and number != mission:
            continue
        level=Mission(data,wad,number);camera=Camera(data,level,number)
        try:
            for i,index in enumerate(fixture['cases']):
                case=CASES[int(index)]
                if case[0]!=number:continue
                _,x,y,yaw,lines,scene=case;crest=fixture['crests'][i]
                valid=np.flatnonzero(np.isfinite(crest))
                for mode in MODES:
                    gb=camera.view(x-level.ox,level.oy-y,yaw,mode,hidden=range(level.objects))
                    clear_actors(gb);finish_pages(gb);ink,rgb=displayed_ink(gb,with_rgb=True)
                    missing=[];observed={};nearest={}
                    for col in valid:
                        target=int(crest[col]);found=visible_edges(rgb,col,target)
                        if not found:
                            missing.append(int(col))
                            wider=visible_edges(rgb,col,target,radius=12)
                            if wider:nearest[int(col)]=min(wider,key=lambda r:abs(r[0]-target))[0]
                        else:observed[int(col)]=min(found,key=lambda r:abs(r[0]-target))[0]
                    holes=intervals(missing);longest=max((b-a+1 for a,b in holes),default=0)
                    row=dict(mission=number,camera=[x,y,yaw],scene=scene,lines=list(lines),mode=mode,
                             kind=reference_cases[int(index)]['kind'],
                             columns=len(valid),missing=len(missing),holes=holes,longest_hole=longest,
                             expected_crest_rows={int(c):float(crest[c]) for c in valid},observed_crest_rows=observed,
                             nearest_edge_rows_outside_tolerance=nearest)
                    rows.append(row)
                    # Isolated holes can be the visible stipple in grayscale.
                    # A continuous four-pixel loss is a complete native ray
                    # lane and must not disappear inside a wall-family label.
                    if longest>3:
                        failures.append(row)
                        print({k:row[k] for k in ('mission','camera','mode','columns','missing','holes')}, flush=True)
                        if evidence:
                            evidence.mkdir(parents=True,exist_ok=True)
                            stem=f'm{number}-case{int(index)}-mode{mode}'
                            Image.fromarray(gb.screen.ndarray[:112,:,:3]).save(evidence/f'{stem}-native.png')
                            colors=np.array([[0,0,0],[40,60,40],[35,40,55],[100,120,140],[80,80,80],[80,80,80],[80,80,80],[120,30,30],[190,170,110]],np.uint8)
                            Image.fromarray(colors[fixture['labels'][i]]).save(evidence/f'{stem}-pc-labels.png')
        finally:camera.gb.stop(save=False)
    result=dict(artifact=str(rom_path.resolve()),sha256=artifact_sha,
        artifact_unchanged=sha(rom_path)==artifact_sha,
        script_sha256=sha(Path(__file__)),
        fixture=str(fixture_path.resolve()),fixture_sha256=sha(fixture_path),
        wad_sha256=sha(wad_path),measurement='Crest visibility and projected row, not RGB similarity or wall-family classification.',
        checked=len(rows),missions=sorted(covered) if mission is None else [mission],failures=failures,records=rows)
    if report:report.write_text(json.dumps(result,indent=2)+'\n')
    assert result['artifact_unchanged'], 'Cartridge changed during the audit'
    assert not failures, f'{len(failures)}/{len(rows)} pixel-level original lower-wall join checks failed'
    print(f'All {len(rows)} pixel-level lower-wall joins retain visible original crests in all three modes.')


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--rom',type=Path,default=ROOT/'build/doom-shared-planes.gbc')
    p.add_argument('--wad',type=Path,required=True)
    p.add_argument('--fixture',type=Path,default=FIXTURE)
    p.add_argument('--capture-pc',type=Path)
    p.add_argument('--report',type=Path)
    p.add_argument('--evidence',type=Path)
    p.add_argument('--mission',type=int,choices=range(1,10))
    a=p.parse_args()
    if a.capture_pc:capture(a.wad.resolve(),a.capture_pc.resolve(),a.fixture)
    else:check(a.rom,a.wad,a.fixture,a.report,a.evidence,a.mission)
