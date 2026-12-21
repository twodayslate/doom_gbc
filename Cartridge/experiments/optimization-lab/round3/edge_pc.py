"""Actual original-PC Doom/v52/physical-edge native comparison.

Uses the retained instrumented original Doom executable and edited actors-
hidden WAD, at exact camera coordinates/yaw and live sector heights. PC
surface-family labels adjudicate stable semantic cores, not RGB equality.
"""
from pathlib import Path
import argparse,collections,hashlib,json,os,re,struct,subprocess,sys
import numpy as np
from PIL import Image,ImageDraw
ROOT=Path(__file__).resolve().parents[3];sys.path[:0]=[str(ROOT/'tests'),str(ROOT/'experiments/optimization-lab')]
from test_episode_consistency import Camera,Mission,Wad
from test_surface_joins import absent_things
from test_source_bsp_render import LinedefOracle,original_map
from test_ledge_visibility import finish_pages,clear_actors
from measure_variant import CASES
p=argparse.ArgumentParser();p.add_argument('--rom',type=Path,required=True);p.add_argument('--out',type=Path,required=True);p.add_argument('--boundaries',type=Path);args=p.parse_args()
O=args.out;O.mkdir(parents=True,exist_ok=True)
W=Path('/tmp/doom-sprite-splicing/doom1.wad');EXE=Path('/private/tmp/doom-surface-joins-clearance/doomgeneric');BASE=ROOT/'build/doom-source-tables-v52.gbc'
o=LinedefOracle(original_map(W));cases=[dict(name=n,pose=[x,y,yaw],opened=opened,boundary=False)for n,x,y,yaw,opened in CASES]
if args.boundaries:
 new=json.loads(args.boundaries.read_text())['records'];old=json.loads((ROOT/'build/optimization-lab/round2/retained-v52/boundary-v52.json').read_text())['records'];chosen=[]
 for x,y in zip(old,new):
  if y.get('result')=='source'and y.get('core_errors',0)<x.get('core_errors',0):chosen.append(y)
 for y in new:
  if len(chosen)>=5:break
  if y.get('result')=='source'and set(y['sectors'])&set(range(24,36))and all(y['line']!=z['line']for z in chosen):chosen.append(y)
 cases.extend(dict(name=f"boundary-line{r['line']}-yaw{r['pose'][2]}",pose=r['pose'],opened=(),boundary=True)for r in chosen)
native={};track_rows=[]
for key,rom in[('v52',BASE),('candidate',args.rom)]:
 raw=rom.read_bytes();m=Mission(raw,Wad(W),1);cam=Camera(raw,m,1,sound=True,readiness_refreshes=900)
 for case in cases:
  x,y,yaw=case['pose'];g=cam.view(x-m.ox,m.oy-y,yaw,1,geometry=True,hidden=range(m.objects),opened=case['opened']);clear_actors(g);finish_pages(g)
  eye=struct.unpack('<b',bytes([g.memory[0xc2d9]]))[0]*8+41
  heights=[[8*struct.unpack('<b',bytes([g.memory[0xc500+8*s+k]]))[0]for k in[0,1]]for s in range(len(o.sectors))]
  rgb=g.screen.ndarray[:112,:,:3].copy();canvas=np.asarray(g.memory[3,0xa800:0xaa30],np.uint8).reshape(20,28)
  native[(key,case['name'])]=dict(eye=eye,heights=heights,rgb=rgb,canvas=canvas)
  Image.fromarray(rgb).save(O/(case['name']+'-'+key+'.png'));np.save(O/(case['name']+'-'+key+'-canvas.npy'),canvas)
  if key=='candidate':
   changes=[(s,h[0]-o.sectors[s][0],h[1]-o.sectors[s][1])for s,h in enumerate(heights)if h[:2]!=list(o.sectors[s][:2])]
   track_rows.append(' '.join(map(str,[x,y,yaw,len(changes),*(v for change in changes for v in change)])))
 cam.gb.stop(save=False)
altered=O/'actors-hidden.wad';altered.write_bytes(absent_things(W));track=O/'cameras';track.write_text('\n'.join(track_rows)+'\n')
env=dict(os.environ,CAMERA_TRACK=str(track.resolve()),POSE_FILE=str((O/'rgb.raw').resolve()),AUDIT_FILE=str((O/'surfaces.raw').resolve()),AUDIT_HIDE_WEAPON='1',GEOMETRY_TRACK='1')
q=subprocess.run([str(EXE),'-iwad',str(altered.resolve()),'-warp','1','1','-skill','3','-nosound','-config',str((O/'doom.cfg').resolve())],cwd=O,env=env,capture_output=True,timeout=45)
(O/'stdout.txt').write_bytes(q.stdout);(O/'stderr.txt').write_bytes(q.stderr);assert q.returncode==0,q.stderr
pixels=np.fromfile(O/'rgb.raw','<u4').reshape(-1,200,320);surfaces=np.fromfile(O/'surfaces.raw',np.uint8).reshape(-1,168,320)
cameras=[list(map(int,m))for m in re.findall(rb'CAM (-?\d+) (-?\d+) (\d+) sector (\d+) floor (-?\d+) eye (-?\d+) ceiling (-?\d+)',q.stderr)]
assert len(cases)==len(cameras)==len(pixels)==len(surfaces)
semantics={0:{1,2,3},1:{1},2:{1},3:{4,5,6},4:{4,5,6},5:{4,5,6},6:{8},7:{1,2,3,4,5,6}}
records=[]
for i,case in enumerate(cases):
 name=case['name'];assert cameras[i][:3]==case['pose']
 rgb=np.stack([(pixels[i,:168]>>shift)&255 for shift in[16,8,0]],axis=-1).astype(np.uint8);pc=Image.fromarray(rgb);pc.save(O/(name+'-pc.png'));np.save(O/(name+'-pc-labels.npy'),surfaces[i])
 stats={};differences=[]
 for key in['v52','candidate']:
  a=native[(key,name)];supported=excluded=0;errors=[]
  for c in range(20):
   for b in range(28):
    px,py=16*c+8,6*b+3
    neighborhood=set(map(int,surfaces[i,max(0,py-3):min(168,py+4),px]))
    if len(neighborhood)!=1 or 0 in neighborhood or 7 in neighborhood:excluded+=1;continue
    label=next(iter(neighborhood));ink=int(a['canvas'][c,b])
    if label in semantics[ink]:supported+=1
    else:errors.append(dict(column=c,band=b,ink=ink,pc_label=label))
  stats[key]=dict(eye=a['eye'],pc_eye=cameras[i][5],matched_eye=a['eye']==cameras[i][5],stable_supported=supported,stable_unsupported=errors,unstable_or_actor_excluded=excluded)
 for c,b in np.argwhere(native[('v52',name)]['canvas']!=native[('candidate',name)]['canvas']):
  px,py=16*int(c)+8,6*int(b)+3;differences.append(dict(column=int(c),band=int(b),before=int(native[('v52',name)]['canvas'][c,b]),after=int(native[('candidate',name)]['canvas'][c,b]),pc_label=int(surfaces[i,py,px])))
 sheet=Image.new('RGB',(1440,376),'#eee');d=ImageDraw.Draw(sheet)
 d.text((8,8),f"Original PC Doom {case['pose']} eye{cameras[i][5]}",fill='black');d.text((488,8),'Native v52 (before)',fill='black');d.text((968,8),'Native exact physical edges (after)',fill='black')
 for j,pic in enumerate([pc,Image.fromarray(native[('v52',name)]['rgb']),Image.fromarray(native[('candidate',name)]['rgb'])]):sheet.paste(pic.resize((480,336),Image.Resampling.NEAREST),(480*j,32))
 sheet.save(O/(name+'-comparison.png'))
 records.append(dict(**case,pc_camera_report=cameras[i],stats=stats,changed_bands=len(differences),differences=differences))
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
report=dict(method=__doc__,rom=str(args.rom),rom_sha256=sha(args.rom),baseline_sha256=sha(BASE),pc_executable=str(EXE),pc_executable_sha256=sha(EXE),original_wad_sha256=sha(W),diagnostic_wad_sha256=sha(altered),camera_track_sha256=sha(track),rgb_sha256=sha(O/'rgb.raw'),surface_labels_sha256=sha(O/'surfaces.raw'),records=records,limitations=['PC labels identify surface families, not native ink/distance shades or RGB equality. Ink7 is deliberately semantically ambiguous.','Stable labels exclude a+-2-native-pixel vertical neighborhood and sprites.','Exact-boundary PC camera-side ties can choose another floor than native per-ray owner seeding; eye mismatch is explicitly recorded and cannot establish fidelity.','This is a bounded fixed-view comparison, not all game frames, movement, audio or hardware validation.'])
(O/'report.json').write_text(json.dumps(report,indent=2)+'\n')
print(json.dumps([dict(name=r['name'],changed=r['changed_bands'],matched_eyes={k:v['matched_eye']for k,v in r['stats'].items()},stable_unsupported={k:len(v['stable_unsupported'])for k,v in r['stats'].items()})for r in records],indent=2))
