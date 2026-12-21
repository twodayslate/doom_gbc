"""Original PC Doom adjudication of boundary-seeding oracle disagreements."""
from pathlib import Path
import hashlib,json,os,re,subprocess,sys,struct,math,collections
import numpy as np
from PIL import Image,ImageDraw
R=Path(__file__).resolve().parents[3];sys.path[:0]=[str(R/'tests')]
from test_episode_consistency import Camera,Mission,Wad
from test_surface_joins import absent_things
from test_source_bsp_render import LinedefOracle,original_map
from test_ledge_visibility import finish_pages
O=R/'build/optimization-lab/round2/stairs/pc-check';O.mkdir(parents=True,exist_ok=True)
W=Path('/tmp/doom-sprite-splicing/doom1.wad');EXE=Path('/private/tmp/doom-surface-joins-clearance/doomgeneric');ROM=R/'build/optimization-lab/round2/stairs/seed/diagnostic.gbc'
boundaries=json.loads((R/'build/optimization-lab/round2/stairs/boundary-seed.json').read_text());cases=[r for r in boundaries['records']if r.get('result')=='source'and r['core_errors']]
altered=O/'actors-hidden.wad';altered.write_bytes(absent_things(W));track=O/'cameras';track.write_text(''.join(f"{r['pose'][0]} {r['pose'][1]} {r['pose'][2]} 0\n"for r in cases))
env=dict(os.environ,CAMERA_TRACK=str(track),POSE_FILE=str(O/'rgb.raw'),AUDIT_FILE=str(O/'surfaces.raw'),AUDIT_HIDE_WEAPON='1',GEOMETRY_TRACK='1');q=subprocess.run([str(EXE),'-iwad',str(altered),'-warp','1','1','-skill','3','-nosound','-config',str(O/'doom.cfg')],cwd=O,env=env,capture_output=True,timeout=45);(O/'stdout.txt').write_bytes(q.stdout);(O/'stderr.txt').write_bytes(q.stderr);assert q.returncode==0,q.stderr
pixels=np.fromfile(O/'rgb.raw','<u4').reshape(-1,200,320);surfaces=np.fromfile(O/'surfaces.raw',np.uint8).reshape(-1,168,320);cameras=[list(map(int,m))for m in re.findall(rb'CAM (-?\d+) (-?\d+) (\d+) sector (\d+) floor (-?\d+) eye (-?\d+) ceiling (-?\d+)',q.stderr)];assert len(cameras)==len(cases)==len(pixels)==len(surfaces)
raw=ROM.read_bytes();m=Mission(raw,Wad(W),1);cam=Camera(raw,m,1,sound=True,readiness_refreshes=900);o=LinedefOracle(original_map(W));records=[]
for i,r in enumerate(cases):
 x,y,yaw=r['pose'];assert cameras[i][:3]==r['pose'];g=cam.view(x-m.ox,m.oy-y,yaw,1,geometry=True,hidden=range(m.objects));finish_pages(g)
 eye=struct.unpack('b',bytes([g.memory[0xc2d9]]))[0]*8+41;assert eye==r['eye'];canvas=np.asarray(g.memory[3,0xa800:0xaa30],np.uint8).reshape(20,28);heights=[[8*struct.unpack('b',bytes([g.memory[0xc500+8*s+k]]))[0]for k in [0,1]]for s in range(len(o.sectors))]
 mismatches=[]
 for col in range(20):
  angle=-yaw*math.tau/256;screen=(4+8*col-80)/80;rx=math.cos(angle)+screen*math.sin(angle);ry=math.sin(angle)-screen*math.cos(angle);ray=o.ray(x+0.0001*rx,y+0.0001*ry,yaw,col,heights)
  for hit in ray['hits']:
   hit['t']+=0.0001
   if abs(hit['t']-round(hit['t']))<1e-7:hit['t']=float(round(hit['t']))
  fl,ce=heights[ray['owner']]
  if not fl<eye<ce:continue
  for band in range(28):
   py=4*band+2;expected=o.surface(ray,eye,py);neighbors=[o.surface(ray,eye,py+d)for d in [-2.25,2.25]];key=lambda t:(t['kind'],t['sector'],t['line'],t['ink'])
   if expected['kind']=='unbounded' or ray['endpoint_tie'] or any(key(t)!=key(expected)for t in neighbors):continue
   if expected['ink']==canvas[col,band]:continue
   label=int(surfaces[i,6*band+3,16*col+8]);ink=int(canvas[col,band]);native_semantics={0:{2,3,1},1:{1},2:{1},3:{4,5,6},4:{4,5,6},5:{4,5,6},6:{8},7:{1,2,3,4,5,6}}[ink]
   oracle_semantics={'floor':{1},'ceiling':{2,3},'wall':{4,5,6},'riser':{8},'soffit':{4,5,6}}[expected['kind']]
   # A sample has bounded native-pixel disagreement if PC labels are mixed
   # across the same +-2.25-native-pixel neighborhood excluded analytically.
   neighborhood=set(map(int,surfaces[i,max(0,round((py-2.25)*1.5)):min(168,round((py+2.25)*1.5)+1),16*col+8]))
   mismatches.append(dict(col=col,band=band,ink=ink,expected=expected,pc_label=label,pc_neighborhood=sorted(neighborhood),native_semantic_supported=label in native_semantics,analytic_semantic_supported=label in oracle_semantics,pc_semantic_stable=len(neighborhood)==1))
 rgb=np.stack([(pixels[i,:168]>>shift)&255 for shift in [16,8,0]],axis=-1).astype(np.uint8);pc=Image.fromarray(rgb);native=Image.fromarray(g.screen.ndarray[:112,:,:3].copy());name=f"line{r['line']}-yaw{yaw}";pc.save(O/(name+'-pc.png'));native.save(O/(name+'-native.png'));np.save(O/(name+'-pc-labels.npy'),surfaces[i]);np.save(O/(name+'-native-canvas.npy'),canvas)
 sheet=Image.new('RGB',(960,376),'#eee');d=ImageDraw.Draw(sheet);d.text((8,8),f"Original PC Doom {r['pose']} eye{cameras[i][5]}",fill='black');d.text((488,8),f"Native seeded geometry eye{eye}",fill='black');sheet.paste(pc.resize((480,336),Image.Resampling.NEAREST),(0,32));sheet.paste(native.resize((480,336),Image.Resampling.NEAREST),(480,32));sheet.save(O/(name+'-comparison.png'))
 records.append(dict(line=r['line'],pose=r['pose'],native_eye=eye,pc_camera_report=cameras[i],matched_eye=eye==cameras[i][5],analytic_disagreements=len(mismatches),adjudication=dict(collections.Counter(('native'if t['native_semantic_supported']and not t['analytic_semantic_supported']else'analytic'if t['analytic_semantic_supported']and not t['native_semantic_supported']else'both'if t['analytic_semantic_supported']and t['native_semantic_supported']else'neither')for t in mismatches)),mismatches=mismatches))
cam.gb.stop(save=False)
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
report=dict(method=__doc__,rom_sha256=sha(ROM),pc_executable=str(EXE),pc_executable_sha256=sha(EXE),original_wad_sha256=sha(W),diagnostic_wad_sha256=sha(altered),camera_track_sha256=sha(track),rgb_sha256=sha(O/'rgb.raw'),surface_labels_sha256=sha(O/'surfaces.raw'),records=records,limitations=['Native exact-boundary initial sector uses infinitesimal per-ray BSP classification; original PC still uses its source camera-side tie.','PC semantic labels show surface family, not pixel/RGB/distance-shade identity.','Sources with eye mismatch cannot adjudicate native fidelity; record them explicitly.','Generated PC/native images are genuine rasterizer/emulator frames, not reconstruction.']);(O/'report.json').write_text(json.dumps(report,indent=2)+'\n');print(json.dumps(dict(cases=len(records),matched_eyes=sum(r['matched_eye']for r in records),analytic_disagreements=sum(r['analytic_disagreements']for r in records),adjudication=dict(sum((collections.Counter(r['adjudication'])for r in records),collections.Counter()))),indent=2))
