"""Exercise Doom thinker interactions in the running GBC cartridge."""
import argparse
import io
import math
import struct
from pathlib import Path

from pyboy import PyBoy
from benchmark_fps import ROOT, tap
from test_sprite_visibility import place_actors, position
from command_history import CommandHistory
from wave_observer import WaveObserver

PLAYER, NONE = 65534, 65535
SLOTS = (0xcd00, 0xcd08, *range(0xce10, 0xce40, 8))


def check(rom):
    image = rom.read_bytes()
    gb = PyBoy(io.BytesIO(image), window="null", sound_emulated=True)
    gb.set_emulation_speed(0)
    gb.tick(180, False)
    # This scenario explicitly checks the eight-voice mixer. Select the
    # full audio profile from the title instead of relying on boot defaults.
    if gb.memory[0xc2ff] == 5:
        for _ in range(3):
            tap(gb, "b")
    assert gb.memory[0xc2ff] == 1
    tap(gb, "start")
    for i in range(int.from_bytes(gb.memory[0xc102:0xc104], "little")):
        gb.memory[4, 0xd004+6*i] = 255
    start = io.BytesIO()
    gb.save_state(start)
    history = CommandHistory(gb, rom)

    def setup(actors=()):
        start.seek(0)
        gb.load_state(start)
        history.seed_pending()
        place_actors(gb, actors)
        gb.memory[0xc19b] = 200
        for i in range(len(actors)):
            gb.memory[1, 0xd280+i] = i
            gb.memory[1, 0xd680+3*i:0xd683+3*i] = [255,255,0]
            gb.memory[1, 0xda80+3*i:0xda83+3*i] = [0,200,8]
            gb.memory[1, 0xde80+3*i:0xde83+3*i] = [0,0,0]
        gb.memory[0xcd38] = len(actors)
        gb.tick(8, False)

    def fire_next(id, target=PLAYER):
        gb.memory[1, 0xd680+3*id:0xd683+3*id] = struct.pack("<HB", target, 0)
        gb.memory[1, 0xda80+3*id:0xda83+3*id] = [2,1,0]

    def target(id):
        return int.from_bytes(gb.memory[1, 0xd680+3*id:0xd682+3*id], "little")

    def shots():
        for i in range(16):
            a = 0xdde0+8*i if i<6 else 0xdd00+8*(i-6)
            x,y,kind,alive = struct.unpack("<HHBB", bytes(gb.memory[4,a:a+6]))
            if alive and 29<=kind<=31:
                z,dz,owner = struct.unpack("<hhH", bytes(gb.memory[4,0xdd50+6*i:0xdd56+6*i]))
                yield x,y,kind,z,dz,owner

    try:
        # The marine faces away from both enemies. Place the imp directly in
        # front of the soldier so his shot can intercept a bystander.
        setup([(0,-180,0,80),(0,-85,2,90)])
        gb.memory[0xc197] = 64
        fire_next(0)
        for _ in range(180):
            gb.tick(1,False)
            if target(1)==0: break
        assert target(1)==0 and gb.memory[4,0xd00b]<90 and gb.memory[0xc19b]==200
        health=gb.memory[4,0xd005]
        for _ in range(800):
            gb.tick(1,False)
            if gb.memory[4,0xd005]<health: break
        assert gb.memory[4,0xd005]<health, "The imp never retaliated against the soldier"
        print("An off-camera soldier hit an intervening imp. The imp acquired and damaged the soldier.")

        setup([(0,-176,2,60),(0,-92,2,60)])
        fire_next(0)
        flight=False
        for _ in range(120):
            gb.tick(1,False)
            flight |= any(k==29 and owner==0 for _,_,k,_,_,owner in shots())
            if flight and not list(shots()): break
        assert flight and gb.memory[4,0xd00b]==60 and target(1)==NONE and gb.memory[0xc19b]==200
        print("A fireball struck a second imp and burst without damaging either the imp or the marine.")

        # Raise the target end of an actual Hangar sightline by 48 world units.
        setup([(23,-240,20,20)])
        x,y=position(gb)
        ox,oy=struct.unpack("<hh", bytes(gb.memory[0,0xb1f0:0xb1f4]))
        def cell(x,y): return 0xa000+64*((y-oy)//16)+(x-ox)//16
        zone=gb.memory[0,cell(x,y)]
        raised=1 if zone!=1 else 2
        floor=struct.unpack("b",bytes([gb.memory[0xc500+8*zone]]))[0]
        gb.memory[0xc500+8*raised:0xc502+8*raised]=[(floor+6)&255,(floor+22)&255]
        for tx in range(x+8,x+40,8):
            for ty in range(y-248,y-231,8): gb.memory[0,cell(tx,ty)]=raised
        gb.memory[0xc198]=4
        gb.memory[0xc19f]=5
        gb.button("a",4)
        path=[]
        for _ in range(220):
            gb.tick(1,False)
            path.extend((px,py,z,dz) for px,py,k,z,dz,owner in shots() if k==31 and owner==PLAYER)
            if path and gb.memory[4,0xd005]>=128: break
        assert path and max(p[0] for p in path)>x+8 and max(p[2] for p in path)>min(p[2] for p in path)
        assert all(p[3]>0 for p in path) and (gb.memory[4,0xd005]>=128 or gb.memory[4,0xd004]==255)
        print("A rocket acquired an offset barrel on a raised floor, climbed and hit it.")

        setup()
        x,y=position(gb)
        history.movement.clear()
        gb.button("up",33)
        gb.tick(250,False)
        cmds=[bool(command&4) for command in history.movement]
        assert not history.mismatches, history.mismatches[:5]
        # Original 16.16 P_Thrust, P_XYMovement and STOPSPEED, for a
        # cardinal direction. Compare the endpoint after natural coasting.
        velocity=displacement=0
        for down in cmds:
            if down: velocity-=25*2048
            displacement+=velocity
            velocity=0 if not down and abs(velocity)<4096 else velocity*0xe800>>16
        actual=position(gb)[1]-y
        assert 16<=sum(cmds)<=22 and abs(actual-(displacement>>16))<=2, (actual,displacement>>16)
        print(f"{sum(cmds)} walking tics plus release and coast: GBC {actual} units, PC arithmetic {displacement>>16}.")

        setup()
        origin=position(gb)
        start_angle=gb.memory[0xc197]*256
        history.movement.clear()
        gb.button("up",30)
        gb.button("right",30)
        gb.tick(220,False)
        commands=list(history.movement)
        assert not history.mismatches, history.mismatches[:5]
        angle=start_angle
        age=0
        vx=vy=px=py=0
        for command in commands:
            if command&1:
                age+=1
                angle+=320 if age<6 else 640
            else:
                age=0
            if command&4:
                radians=math.tau*(angle&65535)/65536
                vx+=round(25*2048*math.cos(radians))
                vy+=round(25*2048*math.sin(radians))
            px+=vx
            py+=vy
            if not command&4 and max(abs(vx),abs(vy))<4096:
                vx=vy=0
            else:
                vx=vx*0xe800>>16
                vy=vy*0xe800>>16
        expected=(px>>16,py>>16)
        actual=tuple(v-o for v,o in zip(position(gb),origin))
        assert max(abs(a-b) for a,b in zip(expected,actual))<=5,(expected,actual)
        print(f"Simultaneous turning and walking: GBC {actual}, PC arithmetic {expected}.")

        setup([(-120+34*i,-140,0,100) for i in range(8)])
        gb.memory[0xc197]=64
        for i in range(8): fire_next(i)
        # Inspect the packet delivered to the hardware wave RAM. Reconstruct
        # it independently from the eight cartridge sample streams and gains.
        packets=[]
        peak=0
        def capture(_):
            if len(packets)>=16 or not all(gb.memory[a] for a in SLOTS): return
            samples=[]
            for slot,a in enumerate(SLOTS):
                ptr=int.from_bytes(gb.memory[a+1:a+3],"little")-16
                offset=(256+gb.memory[a])*0x4000+(ptr&16383)
                gain=gb.memory[0xce50+slot]
                samples.append([round((v-8)*gain/8) for b in image[offset:offset+16] for v in (b>>4,b&15)])
            nibbles=[max(0,min(15,8+sum(vals)//2)) for vals in zip(*samples)]
            expected=bytes((a<<4)|b for a,b in zip(nibbles[::2],nibbles[1::2]))
            addr=gb.register_file.HL
            assert bytes(gb.memory[addr:addr+16])==expected
            packets.append(expected)
        wave=WaveObserver(gb,rom,capture)
        for _ in range(140):
            gb.tick(1,False,True)
            peak=max(peak,sum(bool(gb.memory[a]) for a in SLOTS))
            if len(packets)>=16: break
        wave.close()
        assert len(packets)>=16 and len(set(packets))>=4, (len(packets),peak)
        print(f"Eight soldiers produced {len(packets)} verified eight-source packets at the Game Boy wave DAC.")

        squad = [(-120+34*i,-140,0,100) for i in range(8)]
        for alert_only in (True, False):
            setup(squad + [(0,-180,0,100)])
            gb.memory[0xc197]=64
            for i in range(8):
                fire_next(i)
            if alert_only:
                gb.memory[1,0xd641] = 0  # This new Thing has never announced itself.
                gb.memory[1,0xde98] = 2  # Face the marine.
                gb.memory[1,0xda99] = 1  # LOOK on the volley tic.
            else:
                fire_next(8)
            checked = False
            for _ in range(180):
                gb.tick(1,False)
                origins = [int.from_bytes(gb.memory[0xce40+2*i:0xce42+2*i],"little")
                           for i,a in enumerate(SLOTS) if gb.memory[a]]
                if len(origins)!=8: continue
                if alert_only and gb.memory[1,0xd641]&1:
                    assert set(origins)==set(range(8)), origins
                    checked = True
                if not alert_only and 8 in origins:
                    assert len(set(origins))==8 and set(origins)<=set(range(9)), origins
                    checked = True
                if checked: break
            assert checked, (alert_only,origins)
        print("At full capacity a ninth alert left all eight gunshots audible. A ninth gunshot replaced a voice.")
    finally:
        history.close()
        gb.stop(save=False)


def check_hearing(rom, wad_path, quality=0, readiness=180):
    from collections import deque
    from test_episode_consistency import Camera, Mission, Wad, level_chunks

    image = rom.read_bytes()
    wad = Wad(wad_path)
    for number in range(1,10):
        mission = Mission(image,wad,number)
        chunks = level_chunks(wad,1,number)
        sides = [s[-1] for s in struct.iter_unpack("<hh8s8s8sH",chunks["SIDEDEFS"])]
        neighbors = [[] for _ in mission.sectors]
        for _,_,flags,_,_,right,left in mission.lines:
            if left == 65535 or not flags&4: continue
            a,b = sides[right],sides[left]
            blocked = int(bool(flags&64))
            neighbors[a].append((b,blocked))
            neighbors[b].append((a,blocked))
        cam = Camera(image,mission,number,readiness_refreshes=readiness)
        try:
            bank,off = mission.spawn
            pose = struct.unpack_from("<HHB",image,bank*16384+off)
            gb = cam.view(*pose,quality)
            if cam.last_readiness["standard_deadline_missed"]:
                print("Readiness exceeded 180 refreshes", number, cam.last_readiness)
            start = gb.memory[0xccf8]
            x,y = mission.ox+pose[0],mission.oy-pose[1]
            nodes = list(struct.iter_unpack("<12h2H",chunks["NODES"]))
            node = len(nodes)-1
            while node < 32768:
                nx,ny,dx,dy,*_,right,left = nodes[node]
                if dx == 0: side = dy>0 if x<=nx else dy<0
                elif dy == 0: side = dx<0 if y<=ny else dx>0
                else: side = (y-ny)*dx >= (x-nx)*dy
                node = left if side else right
            _,first = struct.unpack_from("<2H",chunks["SSECTORS"],4*(node&32767))
            _,_,_,line,side,_ = struct.unpack_from("<6H",chunks["SEGS"],12*first)
            assert start == sides[mission.lines[line][5+side]], (number,start)
            floors = [struct.unpack("bb",bytes(gb.memory[0xc500+8*i:0xc502+8*i])) for i in range(len(neighbors))]
            # Doom allows the sound to cross one sound-blocking line along
            # an otherwise open route. Track the two path costs separately.
            reached = {(start,0)}
            pending = deque(reached)
            while pending:
                a,cost = pending.popleft()
                for b,blocked in neighbors[a]:
                    visit = b,cost+blocked
                    if visit in reached or visit[1]>1: continue
                    if max(floors[a][0],floors[b][0]) >= min(floors[a][1],floors[b][1]): continue
                    reached.add(visit)
                    pending.append(visit)
            expected = {sector for sector,_ in reached}
            if number == 1:
                gb.memory[0xc198:0xc19a] = [2, 63]  # Equip the shotgun.
                gb.memory[0xc19e] = 8
                gb.tick(90, False)
            gb.button("a",5)
            for _ in range(200):
                gb.tick(1,False)
                mask = bytes(gb.memory[3,0xbf90:0xbfb0])
                heard = {i for i in range(len(neighbors)) if mask[i//8] & (1<<(i%8))}
                if heard == expected: break
            assert heard == expected,(number,expected-heard,heard-expected)
            if number == 1:
                poses = set()
                for _ in range(150):
                    gb.tick(1, False)
                    poses.add(gb.memory[0xc1a0])
                    assert bytes(gb.memory[3,0xbf90:0xbfb0]) == mask, "Shotgun pump changed sector hearing"
                assert {4, 5} <= poses, poses
        finally:
            cam.gb.stop(save=False)
    print("Gunfire reached exactly the sectors connected by open sound paths at all nine original spawns.")


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--rom",type=Path,default=ROOT/"build/doom.gbc")
    parser.add_argument("--wad",type=Path,help="Also verify gunfire propagation from all nine map starts")
    parser.add_argument("--quality",type=int,choices=(0,1,3,5),default=0,help="View for the hearing check")
    parser.add_argument("--readiness",type=int,default=180,help="Refresh limit during level load")
    args=parser.parse_args()
    check(args.rom)
    if args.wad: check_hearing(args.rom,args.wad,args.quality,args.readiness)
