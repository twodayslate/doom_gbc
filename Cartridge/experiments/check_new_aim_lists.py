"""Check newly generated native aim lists and measure their elapsed cycles.

Run with the ROM's matching SDCC hitscan.lst, for example:
  python experiments/check_new_aim_lists.py --rom build/doom-combat.gbc \
    --listing /path/to/matching/hitscan.lst --wad /path/to/doom1.wad \
    --output-dir build/aim-list-check

Both actual weapon callers are checked immediately after candidates() returns.
Additional native calls start from snapshots captured at candidate entry; this
avoids hijacking a renderer or interrupt midway through a bank switch.
"""
from pathlib import Path
import argparse, csv, hashlib, io, json, random, re, struct, sys, statistics
ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT/'experiments'),str(ROOT/'tests')]
from check_aim_projections import projected
from benchmark_sprite_splits import Camera,Mission,Wad,encounter

parser=argparse.ArgumentParser(description=__doc__,formatter_class=argparse.RawDescriptionHelpFormatter)
parser.add_argument('--rom',type=Path,required=True)
parser.add_argument('--listing',type=Path,required=True,help='Matching SDCC hitscan.lst')
parser.add_argument('--symbols',type=Path,help='Defaults to ROM.debug/symbols.noi, then sibling game.noi')
parser.add_argument('--output-dir',type=Path,required=True)
parser.add_argument('--wad',type=Path,required=True)
parser.add_argument('--missions',type=int,nargs='+',default=list(range(1,10)),choices=range(1,10))
parser.add_argument('--refreshes',type=int,default=145,help='Refreshes per real weapon cycle')
args=parser.parse_args()
ART=args.output_dir.resolve();ART.mkdir(parents=True,exist_ok=True)
ROM=args.rom.resolve()
data=ROM.read_bytes()
symbol_path=args.symbols or Path(str(ROM)+'.debug/symbols.noi')
if not symbol_path.exists():symbol_path=ROM.parent/'game.noi'
symbols=symbol_path.read_text()
listing=args.listing.read_text()
sine=tuple(map(int,re.findall(r'-?\d+',(ROOT/'plugins/phobos/engine/include/sin128.inc').read_text().split('={',1)[1])))
def symbol(name):
    address=int(re.search(r'^DEF _'+name+r' 0x(\w+)',symbols,re.M)[1],16)
    return divmod(address,65536)
offsets={m[2]:int(m[1],16) for m in re.finditer(r'^\s*([0-9A-F]{8})\s+\d+ (_\w+)::?$',listing,re.M)}
bank,player=symbol('player_hitscan')
base=player-offsets['_player_hitscan']
candidate=base+offsets['_candidates']
post_calls=[base+int(m[1],16)+3 for m in re.finditer(r'^\s*([0-9A-F]{8})[^\n]*\bcall\s+_candidates$',listing,re.M)]
assert len(post_calls)==2,(base,candidate,post_calls)
assert 0x4000<=candidate<0x8000 and all(0x4000<=a<0x8000 for a in post_calls)
# Check link base against both exported functions, and verify each hook is
# immediately after CALL candidates in this exact linked ROM.
rocket_bank,rocket=symbol('rocket_aim')
assert rocket_bank==bank and rocket-offsets['_rocket_aim']==base,'Listing and ROM symbols disagree'
for pc in post_calls:
    assert data[bank*0x4000+pc-0x4000-3:bank*0x4000+pc-0x4000]==struct.pack('<BH',0xcd,candidate),('Listing does not match ROM',hex(pc))
digest=hashlib.sha256(data).hexdigest()
print('ROM SHA256',digest,'bank',bank,'candidate',hex(candidate),'post_calls',[hex(a) for a in post_calls],flush=True)
(ART/'native_candidate_metadata.json').write_text(json.dumps({'rom':str(ROM),'sha256':digest,'listing':str(args.listing.resolve()),'symbols':str(symbol_path.resolve()),'bank':bank,'candidate_pc':candidate,'post_call_pcs':post_calls,'cycles_include_timer_interrupts':True,'missions':args.missions,'refreshes_per_weapon':args.refreshes},indent=2)+'\n')
counts={}
failures=[]
costs={}

def check(gb,reach,label,mission):
    n=gb.register_file.B*256+gb.register_file.C
    expected=list(projected(gb,reach,sine))
    raw=bytes(gb.memory[3,0xa400:0xa400+8*n]) if n else b''
    actual=[row[:4] for row in struct.iter_unpack('<HhhBB',raw)]
    assert actual==expected,(mission,label,reach,gb.memory[0xc197],n,len(expected),actual,expected)
    key=mission,label,reach
    c,t=counts.get(key,(0,0));counts[key]=(c+1,t+n)

wad=Wad(args.wad)
rand=random.Random(221907)
for mission in args.missions:
    level=Mission(data,wad,mission)
    camera=Camera(data,level,mission,sound=True)
    try:
        gb=camera.view(*encounter(level)[2:],1)
        reach=[None]
        start_cycle=[0]
        clean_state=[None]
        def enter(_):
            try:
                reach[0]=gb.register_file.D*256+gb.register_file.E
                start_cycle[0]=gb._cycles()
                if clean_state[0] is None:
                    clean_state[0]=io.BytesIO();gb.save_state(clean_state[0])
            except Exception as exc:failures.append(exc)
        def after(context):
            try:
                check(gb,reach[0],context,mission)
                costs.setdefault((mission,context,reach[0]),[]).append(gb._cycles()-start_cycle[0])
            except Exception as exc:failures.append(exc)
        gb.hook_register(bank,candidate,enter,None)
        gb.hook_register(bank,post_calls[0],after,'rocket_after_call')
        gb.hook_register(bank,post_calls[1],after,'hitscan_after_call')
        # Exercise the actual weapon dispatch and each caller after its first list.
        for weapon in (0,5,1,2,3,4):
            gb.button_release('a');gb.button_release('right');gb.tick(10,False,True)
            gb.memory[0xc198:0xc19a]=[weapon,63]
            gb.memory[0xc19d:0xc1a0]=[200,200,200]
            gb.button_press('a');gb.button_press('right')
            for frame in range(args.refreshes):
                gb.memory[0xc19b]=200
                gb.tick(1,False,True)
                if failures:raise failures[0]
        gb.button_release('a');gb.button_release('right')
        # Fresh snapshots validate native lists independently of target hits,
        # pellet behavior and the in-batch projection cache.
        assert clean_state[0] is not None,('No natural candidates call',mission)
        state=clean_state[0]
        def trap(_):
            if not finished[0]:
                try:
                    check(gb,native_reach[0],'direct_native',mission)
                    costs.setdefault((mission,'direct_native',native_reach[0]),[]).append(gb._cycles()-start_cycle[0])
                except Exception as exc:failures.append(exc)
                finished[0]=True
        # A fixed-WRAM NOP followed by JR is the direct call's return destination.
        # Advancing beyond the hook before jumping back avoids a PyBoy tight-loop
        # hook/HALT issue. Timer interrupts remain enabled as in the saved state.
        trap_pc=0xcea0
        gb.memory[trap_pc:trap_pc+3]=[0x00,0x18,0xfd]
        gb.hook_register(0,trap_pc,trap,None)
        native_reach=[0];finished=[False]
        # Two authentic map positions, cardinal and boundary headings, and seeded
        # random headings cover all quadrants and both melee ranges per map.
        poses=[encounter(level)[2:4]]
        open_y,open_x=(level.open & (level.raw>=0)).nonzero()
        k=rand.randrange(len(open_x));poses.append((int(open_x[k])*16+8,int(open_y[k])*16+8))
        for x,y in poses:
            for yaw in [0,1,31,32,63,64,65,95,127,128,129,159,191,192,193,223,255]+[rand.randrange(256) for _ in range(7)]:
                for r in (64,65,1050,2048):
                    state.seek(0);gb.load_state(state)
                    gb.memory[0xc182:0xc186]=struct.pack('<HH',x,y)
                    gb.memory[0xc197]=yaw
                    # RAM is restored by load_state; ROM hooks are persistent.
                    # Reinsert this RAM hook's DB opcode and its JR instruction.
                    gb.memory[trap_pc:trap_pc+3]=[0xdb,0x18,0xfd]
                    # Push the trap as an ordinary CALL return address, preserving
                    # the live stack and invoking the compiled function unchanged.
                    sp=gb.register_file.SP-2
                    gb.memory[sp:sp+2]=struct.pack('<H',trap_pc)
                    gb.register_file.SP=sp
                    gb.memory[0x2000]=bank;gb.memory[0x3000]=0;gb.memory[0xff90]=bank;gb.memory[0xcd0f]=0
                    gb.register_file.D=r>>8;gb.register_file.E=r&255;gb.register_file.A=yaw
                    gb.register_file.PC=candidate
                    native_reach[0]=r;finished[0]=False
                    for _ in range(20):
                        gb.tick(1,False,True)
                        if finished[0]:break
                    assert finished[0],('native timeout',mission,r,yaw,hex(gb.register_file.PC))
                    if failures:raise failures[0]
            print('native pose completed',mission,x,y,flush=True)
    finally:
        camera.gb.stop(save=False)
    totals=[(key,stats) for key,stats in counts.items() if key[0]==mission]
    print('PASS mission',mission,totals,flush=True)
    with (ART/'native_candidates.csv').open('w',newline='') as f:
        writer=csv.writer(f);writer.writerow(['mission','hook','range','lists_checked','targets_checked'])
        for key,stats in counts.items():writer.writerow((*key,*stats))
    with (ART/'native_candidate_cycles.csv').open('w',newline='') as f:
        writer=csv.writer(f);writer.writerow(['mission','hook','range','samples','minimum','median','p95','maximum'])
        for key,values in costs.items():
            values.sort();writer.writerow((*key,len(values),min(values),statistics.median(values),values[int(.95*(len(values)-1))],max(values)))
    with (ART/'native_candidate_cycle_samples.csv').open('w',newline='') as f:
        writer=csv.writer(f);writer.writerow(['mission','hook','range','cycles'])
        for key,values in costs.items():
            for value in values:writer.writerow((*key,value))
print('PASS all native candidate lists',sum(v[0] for v in counts.values()),'targets',sum(v[1] for v in counts.values()),flush=True)
