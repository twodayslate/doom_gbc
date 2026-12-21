"""Classify synthetic join cameras using the original Doom player collision code.

The PC reference needs fixtures/pc-surface-join-clearance.patch applied after
pc-surface-join-capture.patch. It observes original P_CheckPosition on the
player (16-unit radius, 56-unit height) and the original P_TryMove height/step
conditions, without moving actors or activating linedefs. Rendering reports
are retained unchanged; this adds practical-player eligibility metadata.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from collections import Counter

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT/'tests'), str(ROOT/'tools')]
from test_surface_joins import CASES, absent_things, Wad, Reference, original_sector


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def bounded_sectors(reference, x, y):
    """Original finite sector polygons, independent of unbounded BSP leaves.

    A teleported camera outside a map can have a BSP sector and pass local
    P_CheckPosition while no real player can reach it. Count crossings of
    original finite sector boundaries and retain exact boundary ties.
    """
    parity = Counter()
    on_boundary = set()
    for ai, bi, _flags, _special, _tag, front, back in reference.lines:
        near = reference.sides[front][-1]
        far = reference.sides[back][-1] if back != 65535 else None
        if near == far:
            continue
        ax, ay = reference.vertices[ai]
        bx, by = reference.vertices[bi]
        owners = (near,) if far is None else (near, far)
        if ((x-ax)*(by-ay) == (y-ay)*(bx-ax) and
                min(ax,bx)<=x<=max(ax,bx) and min(ay,by)<=y<=max(ay,by)):
            on_boundary.update(owners)
        if (ay>y) != (by>y):
            crossing = ax+(y-ay)*(bx-ax)/(by-ay)
            if crossing > x:
                parity.update(owners)
    return sorted(s for s,n in parity.items() if n%2), sorted(on_boundary)


def capture(executable, wad, fixture, audit, output):
    reference = json.loads(fixture.with_suffix('.json').read_text())
    assert reference['wad_sha256'] == sha(wad)
    rendering = json.loads(audit.read_text())
    by_pose = {(r['mission'], tuple(r['camera']), tuple(r['lines'])):r
               for r in reference['cases']}
    cases = []
    source_wad = Wad(wad)
    with TemporaryDirectory() as temporary:
        work = Path(temporary)
        altered = work/'actors-hidden.wad'
        altered.write_bytes(absent_things(wad))
        for number in range(1,10):
            selected = [r for r in reference['cases'] if r['mission']==number]
            source_reference = Reference(source_wad, number)
            track = work/'cameras'
            track.write_text(''.join(f'{r["camera"][0]} {r["camera"][1]} {r["camera"][2]}\n'
                                     for r in selected))
            observations = work/'clearance.txt'
            observations.unlink(missing_ok=True)
            process = subprocess.run([str(executable),'-iwad',str(altered),
                '-warp','1',str(number),'-skill','3','-nosound','-config',str(work/'doom.cfg')],
                cwd=work, capture_output=True, text=True, check=True, timeout=90,
                env=dict(os.environ,CAMERA_TRACK=str(track),POSE_FILE='/dev/null',
                         AUDIT_FILE='/dev/null',AUDIT_HIDE_WEAPON='1',
                         AUDIT_CLEARANCE_FILE=str(observations)))
            rows = [list(map(int,line.split())) for line in observations.read_text().splitlines()]
            assert len(rows)==len(selected),(number,len(rows),len(selected))
            for entry,row in zip(selected,rows):
                (x,y,yaw,clear,fit,head,step,base,floor,ceiling,drop,radius,height,blocker)=row
                assert [x,y,yaw]==entry['camera'] and (radius,height)==(16,56)
                reasons=[]
                if not clear:reasons.append('body crosses a blocking linedef')
                if not fit:reasons.append('floor-to-ceiling opening below 56 units')
                if not head:reasons.append('ceiling below player head at reference floor')
                if not step:reasons.append('required floor rise above 24 units')
                inside,boundary=bounded_sectors(source_reference,x,y)
                source_sector=original_sector(source_reference,source_wad,number,x,y)
                bounded=source_sector in inside or source_sector in boundary
                if not bounded:reasons.append('camera is outside its original finite sector polygon')
                practical=bool(bounded and clear and fit and head and step)
                category=('outside bounded original sector' if not bounded else
                          'blocked synthetic camera' if not practical else
                          'legal footprint with raised support eye' if floor!=base else
                          'legal footprint at reference eye')
                cases.append(dict(index=entry['index'],mission=number,camera=[x,y,yaw],
                    lines=entry['lines'],scene=entry['scene'],kind=entry['kind'],
                    original_sector=source_sector,containing_original_sectors=inside,
                    original_sector_boundaries=boundary,inside_original_sector_polygon=bounded,
                    original_check_position=bool(clear),opening_fits=bool(fit),
                    head_fits=bool(head),step_reachable=bool(step),
                    practical_player_footprint=practical,category=category,
                    original_sector_floor=base,support_floor=floor,ceiling=ceiling,
                    support_eye_delta=floor-base,drop_floor=drop,
                    blocking_linedef=blocker if blocker>=0 else None,reasons=reasons))
    lookup={(r['mission'],tuple(r['camera']),tuple(r['lines'])):r for r in cases}
    categories=Counter(r['category']for r in cases)
    per_mode=Counter();by_map={}
    for number in range(1,10):
        local=[r for r in cases if r['mission']==number]
        records=[r for r in rendering['records']if r['mission']==number]
        eligible=[r for r in records if lookup[number,tuple(r['camera']),tuple(r['lines'])]['practical_player_footprint']]
        reference_eye=[r for r in eligible if lookup[number,tuple(r['camera']),tuple(r['lines'])]['support_eye_delta']==0]
        by_map[number]=dict(cameras=len(local),categories=dict(Counter(r['category']for r in local)),
            raw_mode_checks=len(records),raw_failed=sum(r['longest_hole']>3 for r in records),
            legal_footprint_mode_checks=len(eligible),legal_footprint_failed=sum(r['longest_hole']>3 for r in eligible),
            reference_eye_mode_checks=len(reference_eye),reference_eye_failed=sum(r['longest_hole']>3 for r in reference_eye))
    annotated=[]
    for r in rendering['records']:
        identity=lookup[r['mission'],tuple(r['camera']),tuple(r['lines'])]
        if r['longest_hole']>3:per_mode[identity['category']]+=1
        annotated.append(dict(**r,clearance_category=identity['category'],
                              practical_player_footprint=identity['practical_player_footprint'],
                              support_eye_delta=identity['support_eye_delta']))
    result=dict(method='Original finite-sector containment plus actual original P_CheckPosition on player and P_TryMove floor/ceiling and 24-unit rise checks. Actors hidden. Square 16-unit bbox, 56-unit height. This excludes BSP leaves extending into out-of-map void; local legality still is not a proof of route reachability. Support-eye shifts retained separately.',
        pc_renderer=str(executable),pc_renderer_sha256=sha(executable),
        instrumentation_patch_sha256=sha(ROOT/'tests/fixtures/pc-surface-join-clearance.patch'),
        wad_sha256=sha(wad),fixture=str(fixture),fixture_sha256=sha(fixture),
        rendering_audit=str(audit),rendering_audit_sha256=sha(audit),
        native_rom_sha256=rendering['sha256'],cases=len(cases),categories=dict(categories),
        failed_mode_checks_by_category=dict(per_mode),by_mission=by_map,
        camera_records=cases,annotated_rendering_records=annotated)
    output.parent.mkdir(parents=True,exist_ok=True)
    output.write_text(json.dumps(result,indent=2)+'\n')
    print(json.dumps({k:result[k]for k in('cases','categories','failed_mode_checks_by_category','by_mission')},indent=2))
    return result


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--pc-renderer',type=Path,required=True)
    parser.add_argument('--wad',type=Path,required=True)
    parser.add_argument('--fixture',type=Path,default=ROOT/'tests/fixtures/pc-surface-joins.npz')
    parser.add_argument('--audit',type=Path,required=True)
    parser.add_argument('--output',type=Path,required=True)
    args=parser.parse_args()
    capture(args.pc_renderer.resolve(),args.wad.resolve(),args.fixture.resolve(),args.audit.resolve(),args.output.resolve())
