"""Compare old/new native aim-query cycles from identical CGB RAM snapshots.

Each ROM must have a matching hitscan.lst and symbols.noi. Every returned list
is checked against the independent projection reference and the other ROM.
Elapsed candidate cycles include the original timer interrupt work.
"""
from pathlib import Path
import argparse,io,sys,re,struct,hashlib,csv,random,statistics,json
parser=argparse.ArgumentParser(description=__doc__)
parser.add_argument('--old',type=Path,required=True)
parser.add_argument('--new',type=Path,required=True)
parser.add_argument('--old-listing',type=Path,required=True)
parser.add_argument('--new-listing',type=Path,required=True)
parser.add_argument('--old-symbols',type=Path)
parser.add_argument('--new-symbols',type=Path)
parser.add_argument('--wad',type=Path,required=True)
parser.add_argument('--output',type=Path,required=True)
parser.add_argument('--root',type=Path,help='Cartridge source root; inferred from this script or cwd')
parser.add_argument('--missions',type=int,nargs='+',choices=range(1,10),default=list(range(1,10)))
args=parser.parse_args()
ROOT=args.root or next((p for p in (*Path(__file__).resolve().parents,Path.cwd()) if (p/'tests/test_cartridge.py').exists()),None)
assert ROOT is not None,'Provide --root pointing to Cartridge'
sys.path[:0]=[str(ROOT/'experiments'),str(ROOT/'tests')]
from check_aim_projections import projected
from benchmark_sprite_splits import Camera,Mission,Wad,encounter
from pyboy import PyBoy
versions={}
metadata={'clock_hz':8388608,'timer_interrupts_included':True,'missions':args.missions,'versions':{}}
for label,path,list_path,sym_path in [('before',args.old,args.old_listing,args.old_symbols),('after',args.new,args.new_listing,args.new_symbols)]:
 if sym_path is None:
  sym_path=Path(str(path)+'.debug/symbols.noi')
  if not sym_path.exists():sym_path=path.parent/'game.noi'
 rom=path.read_bytes();sy=sym_path.read_text();listing=list_path.read_text()
 off={m[2]:int(m[1],16) for m in re.finditer(r'^\s*([0-9A-F]{8})\s+\d+ (_\w+)::?$',listing,re.M)}
 link=int(re.search(r'^DEF _player_hitscan 0x(\w+)',sy,re.M)[1],16);bank,pc=divmod(link,65536);base=pc-off['_player_hitscan'];cp=base+off['_candidates']
 calls=[base+int(m[1],16) for m in re.finditer(r'^\s*([0-9A-F]{8})[^\n]*\bcall\s+_candidates$',listing,re.M)]
 assert all(rom[bank*16384+a-16384:bank*16384+a-16384+3]==struct.pack('<BH',0xcd,cp) for a in calls)
 versions[label]=(rom,bank,cp)
 digest=hashlib.sha256(rom).hexdigest()
 metadata['versions'][label]={'rom':str(path.resolve()),'sha256':digest,'listing':str(list_path.resolve()),'symbols':str(sym_path.resolve()),'bank':bank,'candidate_pc':cp}
 print(label,digest,bank,hex(cp),flush=True)
args.output.parent.mkdir(parents=True,exist_ok=True)
args.output.with_suffix('.metadata.json').write_text(json.dumps(metadata,indent=2)+'\n')
sine=tuple(map(int,re.findall(r'-?\d+',(ROOT/'plugins/phobos/engine/include/sin128.inc').read_text().split('={',1)[1])))
rows=[];failures=[];rand=random.Random(221907)
wad=Wad(args.wad)
for mission in args.missions:
 newrom,newbank,newpc=versions['after'];level=Mission(newrom,wad,mission);cam=Camera(newrom,level,mission,sound=True)
 oldgb=None
 try:
  newgb=cam.view(*encounter(level)[2:],1);snapshot=[None];starts={};results={};active=[None];finished=[False]
  def newentry(_):
   try:
    starts['after']=newgb._cycles()
    if snapshot[0] is None:snapshot[0]=io.BytesIO();newgb.save_state(snapshot[0])
   except Exception as exc:failures.append(exc)
  newgb.hook_register(newbank,newpc,newentry,None)
  newgb.memory[0xc198:0xc19a]=[0,63];newgb.button_press('a')
  for _ in range(180):
   newgb.tick(1,False,True)
   if failures:raise failures[0]
   if snapshot[0] is not None:break
  assert snapshot[0] is not None
  newgb.button_release('a')
  oldrom,oldbank,oldpc=versions['before'];oldgb=PyBoy(io.BytesIO(oldrom),window='null',sound_emulated=True);oldgb.set_emulation_speed(0)
  def oldentry(_):starts['before']=oldgb._cycles()
  oldgb.hook_register(oldbank,oldpc,oldentry,None)
  trap_pc=0xcea0
  def callback(label):
   gb=oldgb if label=='before' else newgb
   def trap(_):
    if not finished[0]:
     try:
      r=active[0];n=gb.register_file.B*256+gb.register_file.C
      raw=bytes(gb.memory[3,0xa400:0xa400+8*n]) if n else b''
      records=[row[:4] for row in struct.iter_unpack('<HhhBB',raw)]
      expected=list(projected(gb,r,sine))
      assert records==expected,(mission,label,r,n,len(expected),records,expected)
      results[label]=(gb._cycles()-starts[label],n,raw)
     except Exception as exc:failures.append(exc)
     finished[0]=True
   return trap
  for label,gb in [('before',oldgb),('after',newgb)]:
   gb.memory[trap_pc:trap_pc+3]=[0,0x18,0xfd];gb.hook_register(0,trap_pc,callback(label),None)
  poses=[encounter(level)[2:4]];oy,ox=(level.open & (level.raw>=0)).nonzero();k=rand.randrange(len(ox));poses.append((int(ox[k])*16+8,int(oy[k])*16+8))
  for x,y in poses:
   headings=[0,1,31,32,63,64,65,95,127,128,129,159,191,192,193,223,255]+[rand.randrange(256) for _ in range(7)]
   for yaw in headings:
    for r in (64,65,1050,2048):
     for label,gb in [('before',oldgb),('after',newgb)]:
      _,bank,pc=versions[label];snapshot[0].seek(0);gb.load_state(snapshot[0])
      gb.memory[0xc182:0xc186]=struct.pack('<HH',x,y);gb.memory[0xc197]=yaw
      gb.memory[trap_pc:trap_pc+3]=[0xdb,0x18,0xfd]
      sp=gb.register_file.SP-2;gb.memory[sp:sp+2]=struct.pack('<H',trap_pc);gb.register_file.SP=sp
      gb.memory[0x2000]=bank;gb.memory[0x3000]=0;gb.memory[0xff90]=bank;gb.memory[0xcd0f]=0
      gb.register_file.D=r>>8;gb.register_file.E=r&255;gb.register_file.A=yaw;gb.register_file.PC=pc
      active[0]=r;finished[0]=False
      for _ in range(30):
       gb.tick(1,False,True)
       if finished[0]:break
      assert finished[0],('timeout',mission,label,r,yaw,hex(gb.register_file.PC))
      if failures:raise failures[0]
     before,nb,rawb=results['before'];after,na,rawa=results['after']
     assert nb==na and rawb==rawa,('old/new list differs',mission,r,yaw)
     rows.append((mission,x,y,yaw,r,nb,before,after,round(before/after,6),round(100*(before-after)/before,6)))
  print('PASS paired',mission,'cases',len(rows),'saved',round(statistics.mean((r[6]-r[7])/r[6] for r in rows if r[0]==mission)*100,2),'percent',flush=True)
  with args.output.open('w',newline='') as f:
   w=csv.writer(f);w.writerow(['mission','x','y','yaw','range','targets','old_cycles','new_cycles','speedup','cycles_saved_percent']);w.writerows(rows)
 finally:
  cam.gb.stop(save=False)
  if oldgb:oldgb.stop(save=False)
for reach in (64,65,1050,2048):
 r=[x for x in rows if x[4]==reach];old=[x[6] for x in r];new=[x[7] for x in r];save=[x[9] for x in r]
 print('SUMMARY',reach,'cases',len(r),'old median',statistics.median(old),'new median',statistics.median(new),'median saved percent',statistics.median(save),'p95 saved percent',sorted(save)[int(.95*(len(save)-1))],'wins',sum(x[7]<x[6] for x in r),flush=True)
print('PASS identical old/new lists for',len(rows),'paired native calls',flush=True)
