"""Original-PC surface labels for remaining host portal/oracle disagreements.

The candidate is a host portal replay, not a native renderer. PC frames are
genuine captures from the instrumented original rasterizer. Semantic support
does not establish RGB equality, shade fidelity, or complete geometry parity.
"""
from pathlib import Path
from fractions import Fraction as F
from collections import Counter
import hashlib
import json
import os
import re
import subprocess
import sys
import numpy as np
from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parents[3]
sys.path[:0] = [str(ROOT/'tests'),str(Path(__file__).parent)]
from test_surface_joins import absent_things
from portal_replay import QOracle
from test_source_bsp_render import original_map

OUT = ROOT/'build/optimization-lab/round3/portal/pc-check'
WAD = Path('/tmp/doom-sprite-splicing/doom1.wad')
EXE = Path('/private/tmp/doom-surface-joins-clearance/doomgeneric')
INPUT = ROOT/'build/optimization-lab/round3/portal/replay/records.json'


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    OUT.mkdir(parents=True,exist_ok=True)
    cases = [r for r in json.loads(INPUT.read_text()) if r['result'].get('pc_core_mismatches')]
    # This selection currently has no moving heights; stop rather than silently
    # comparing an authored PC view against an altered portal fixture.
    assert len(cases)==108
    assert all(not r['opened'] and not r['changes'] for r in cases)
    altered = OUT/'actors-hidden.wad'
    altered.write_bytes(absent_things(WAD))
    track = OUT/'cameras'
    track.write_text(''.join('%d %d %d 0\n'%tuple(r['pose']) for r in cases))
    result = subprocess.run([str(EXE),'-iwad',str(altered),'-warp','1','1','-skill','3',
                             '-nosound','-config',str(OUT/'doom.cfg')],cwd=OUT,
                            env=dict(os.environ,CAMERA_TRACK=str(track),GEOMETRY_TRACK='1',
                                     POSE_FILE=str(OUT/'rgb.raw'),AUDIT_FILE=str(OUT/'surfaces.raw'),
                                     AUDIT_HIDE_WEAPON='1'),capture_output=True,timeout=60)
    (OUT/'stdout.txt').write_bytes(result.stdout)
    (OUT/'stderr.txt').write_bytes(result.stderr)
    assert result.returncode==0,result.stderr
    pixels=np.fromfile(OUT/'rgb.raw','<u4').reshape(-1,200,320)
    labels=np.fromfile(OUT/'surfaces.raw',np.uint8).reshape(-1,168,320)
    cameras=[list(map(int,m))for m in re.findall(rb'CAM (-?\d+) (-?\d+) (\d+) sector (\d+) floor (-?\d+) eye (-?\d+) ceiling (-?\d+)',result.stderr)]
    assert len(cameras)==len(cases)==len(pixels)==len(labels)
    oracle=QOracle(original_map(WAD))
    sine=list(map(int,(ROOT/'plugins/phobos/engine/include/source_trig.inc').read_text().split('{')[1].split('}')[0].split(',')))
    family={'floor':{1},'ceiling':{2,3},'wall':{4,5,6},'riser':{8},'soffit':{4,5,6},'unbounded':{0}}
    # Inks0/7 can represent several surface families. Keep them explicitly
    # ambiguous; support at these inks is weaker than wall/riser support.
    ink_family={0:{1,2,3},1:{1},2:{1},3:{4,5,6},4:{4,5,6},5:{4,5,6},6:{8},7:{1,2,3,4,5,6}}
    records=[]
    palette=np.array([(32,40,48),(72,96,112),(144,168,160),(224,232,200)],np.uint8)
    pairs=[(1,1),(0,1),(1,2),(1,2),(2,2),(2,3),(3,3),(0,0)]
    for i,row in enumerate(cases):
        x,y,yaw=row['pose'];eye=row['result']['eye'];assert cameras[i][:3]==row['pose']
        cs,sn=sine[(yaw+64)&255],sine[yaw]
        oracle.cs,oracle.sn=cs/256,-sn/256
        # Use independent original polygon winding at an exact rational
        # one-sided ray limit, never the mesh's cell/sector selection.
        den=1<<96
        rays=[((80*cs-(8*c-76)*sn)*den-sn,(-80*sn-(8*c-76)*cs)*den-cs)for c in range(20)]
        oracle.owner_override=[oracle.sector_at(F(x)+F(rx,1<<192),F(y)+F(ry,1<<192))for rx,ry in rays]
        ref,core,expected,*_=oracle.reference(x,y,yaw,eye)
        canvas=np.asarray(row['result']['canvas'],np.uint8)
        mismatches=[]
        for col in range(20):
            for band in range(28):
                if not core[col,band] or canvas[col,band]==ref[col,band]:
                    continue
                label=int(labels[i,6*band+3,16*col+8]);ink=int(canvas[col,band]);kind=expected[col][band]['kind']
                py=4*band+2
                vertical=labels[i,max(0,round((py-2.25)*1.5)):min(168,round((py+2.25)*1.5)+1),16*col+8]
                # Also retain a small horizontal neighborhood to expose
                # Q256-angle/source-PC trigonometry or wall-edge ambiguity.
                square=labels[i,max(0,round((py-2.25)*1.5)):min(168,round((py+2.25)*1.5)+1),
                              max(0,16*col+8-5):min(320,16*col+8+6)]
                mismatches.append(dict(col=col,band=band,ink=ink,expected=expected[col][band],pc_label=label,
                                       candidate_semantic_supported=label in ink_family[ink],
                                       analytic_semantic_supported=label in family[kind],ambiguous_candidate_ink=ink in(0,7),
                                       pc_vertical_labels=sorted(set(map(int,vertical))),
                                       pc_square_labels=sorted(set(map(int,square.ravel())))))
        rgb=np.stack([(pixels[i,:168]>>shift)&255 for shift in(16,8,0)],axis=-1).astype(np.uint8)
        Image.fromarray(rgb).save(OUT/('%03d-pc.png'%i))
        np.save(OUT/('%03d-pc-labels.npy'%i),labels[i])
        # This second panel is expressly a host replay visualization.
        host=np.zeros((112,160,3),np.uint8)
        for c in range(20):
            for b in range(28):
                a,z=pairs[int(canvas[c,b])]
                host[b*4:b*4+4,c*8:c*8+8]=palette[a]
                host[b*4:b*4+4:2,c*8:c*8+8:2]=palette[z]
        sheet=Image.new('RGB',(960,376),'#eee');draw=ImageDraw.Draw(sheet)
        draw.text((8,8),'Original PC Doom: %s, eye%d'%(row['pose'],cameras[i][5]),fill='black')
        draw.text((488,8),'Host portal replay (not native), eye%d'%eye,fill='black')
        sheet.paste(Image.fromarray(rgb).resize((480,336),Image.Resampling.NEAREST),(0,32))
        sheet.paste(Image.fromarray(host).resize((480,336),Image.Resampling.NEAREST),(480,32))
        sheet.save(OUT/('%03d-comparison.png'%i))
        counts=Counter('both'if m['candidate_semantic_supported']and m['analytic_semantic_supported']else
                       'candidate'if m['candidate_semantic_supported']else
                       'analytic'if m['analytic_semantic_supported']else'neither'for m in mismatches)
        records.append(dict(index=i,name=row['name'],pose=row['pose'],candidate_eye=eye,pc_camera=cameras[i],
                            matched_eye=eye==cameras[i][5],original_core_mismatches=len(mismatches),
                            filtered_core_mismatches=row['result']['pc_core_mismatches'],adjudication=dict(counts),mismatches=mismatches))
    totals=Counter()
    support=Counter()
    stable=[]
    for r in records:
        if not r['matched_eye']:
            continue
        totals.update(r['adjudication'])
        for m in r['mismatches']:
            support['original_core_samples']+=1
            if m['candidate_semantic_supported']:
                support['candidate_supported_ambiguous'if m['ambiguous_candidate_ink']else'candidate_supported_unambiguous']+=1
                if len(m['pc_square_labels'])==1:
                    support['candidate_supported_stable_square_ambiguous'if m['ambiguous_candidate_ink']else'candidate_supported_stable_square_unambiguous']+=1
            else:
                support['candidate_unsupported']+=1
            if not m['candidate_semantic_supported'] and len(m['pc_square_labels'])==1:
                stable.append(dict(index=r['index'],name=r['name'],pose=r['pose'],**m))
    report=dict(method=__doc__,input_sha256=sha(INPUT),original_wad_sha256=sha(WAD),
                pc_executable=str(EXE),pc_executable_sha256=sha(EXE),diagnostic_wad_sha256=sha(altered),
                camera_track_sha256=sha(track),rgb_sha256=sha(OUT/'rgb.raw'),labels_sha256=sha(OUT/'surfaces.raw'),
                cases=len(records),matched_eyes=sum(r['matched_eye']for r in records),adjudication_matched_eyes=dict(totals),
                selected_filtered_core_mismatches=sum(r['filtered_core_mismatches']for r in records),
                adjudicated_original_core_mismatches=sum(r['original_core_mismatches']for r in records),
                matched_eye_surface_family_support=dict(support),
                unsupported_stable_square_samples=stable,records=records,
                limitations=['Host portal output only; native implementation requires its own evidence.',
                             'Only the108 remaining conservative-oracle mismatch cases are captured; no complete-level fidelity claim.',
                             'Scored samples here use the original three-probe core mask, including its known narrow-portal limitations.',
                             'Selected cases contain filtered conservative-core mismatches, but adjudication scores the larger original three-probe mismatch population; the two counts must not be substituted for each other.',
                             'Only candidate/analytic disagreement samples are adjudicated, not every pixel/core sample even within these captured views.',
                             'Actual PC trigonometry differs from native Q256; both vertical and square neighborhoods are recorded.',
                             'PC labels group solid/upper wall families; inks0/7 are semantically ambiguous.',
                             'Surface-family support cannot verify sector identity, depth, shade or RGB fidelity; a stable label neighborhood is not proof of complete geometry agreement.',
                             'Eye-mismatched exact boundary views are retained and excluded from adjudication totals.'])
    (OUT/'report.json').write_text(json.dumps(report,indent=2)+'\n')
    print(json.dumps({k:v for k,v in report.items()if k not in('records','limitations','unsupported_stable_square_samples')},indent=2))
    print('unsupported stable square samples:',len(stable))


if __name__=='__main__':
    main()
