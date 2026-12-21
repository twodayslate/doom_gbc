"""Verify Episode One sound samples, their timing and their real gameplay triggers."""
import argparse
import io
import struct
from pathlib import Path

import numpy as np
from pyboy import PyBoy

from benchmark_fps import REFRESH_HZ, ROOT, tap
from test_episode_consistency import Mission, Wad, approaches
from doom_sounds import NAMES, RATE, encode

VOICE_SLOTS = (0xcd00, 0xcd08, *range(0xce10, 0xce40, 8))


def record(rom, mission, buttons, weapon=1, position=None, frames=110):
    gb = PyBoy(io.BytesIO(rom), window="null", sound_emulated=True, sound_sample_rate=48000)
    packets, output = [], []
    try:
        if position:
            bank, address = mission.spawn
            gb.memory[bank, 0x4000 + address:0x4005 + address] = struct.pack("<HHB", *position)
        gb.set_emulation_speed(0)
        gb.tick(180, False)
        tap(gb, "start")
        assert gb.memory[0xc1a4] == 1
        gb.memory[0xc198] = weapon
        gb.memory[0xc19e] = 10  # Shells for the shotgun fixture.
        gb.memory[0xc194:0xc196] = [0, 0]  # Isolate the wave DAC from level music.
        gb.memory[0xff12] = gb.memory[0xff17] = 0
        # Capture the packed samples actually handed to CH3. At this point
        # the interrupt has already selected ROM banks and mixed the active voices.
        signature = bytes.fromhex("af e01a") + b"".join(
            bytes((0x2a, 0xe0, register)) for register in range(0x30, 0x40)
        ) + bytes.fromhex("3e80 e01a 3e87 e01e e1 d1 c1 f1 d9")
        assert rom[:0x4000].count(signature) == 1

        def upload(_):
            hl = gb.register_file.HL
            packets.append((gb.frame_count, bytes(gb.memory[hl:hl+16])))

        gb.hook_register(0, rom.index(signature), upload, None)
        for i in range(frames):
            for button in buttons.get(i, ()):
                gb.button(button, 4)
            gb.tick(1, False, True)
            output.append(gb.sound.ndarray.copy())
        assert gb.memory[0xc1a4] == 1 and gb.memory[0xff4d] & 128
        audio = np.concatenate(output)[:, 0]
        assert np.ptp(audio) >= 8, "No audible dynamic range at the emulator output"
        return packets, audio
    finally:
        gb.stop(save=False)


def run(rom_path, wad_path):
    rom = rom_path.read_bytes()
    wad = Wad(wad_path)
    effects = {name: encode(wad.data["DS" + name]) for name in NAMES}
    for name, clip in effects.items():
        start = rom.find(clip, 0x400000)
        assert start >= 0 and start // 0x4000 == (start + len(clip) - 1) // 0x4000, name
    print(f"{len(effects)} WAD recordings verified in the upper MBC5 banks.")
    mission = Mission(rom, wad, 1)
    door = next(r for r in mission.records if r[4] == 1)
    position = next(approaches(mission, door))
    takes = {}
    for name, control, weapon, spawn in (
        ("PISTOL", "a", 1, None),
        ("SHOTGN", "a", 2, (1856, 1616, 64)),  # Face away from the explosive barrel.
        ("DOROPN", "b", 1, position),
    ):
        packets, _ = record(rom, mission, {0: [control]}, weapon, spawn)
        clip = effects[name]
        stream = b"".join(block for _, block in packets)
        offset = stream.find(clip)
        assert offset >= 0 and offset % 16 == 0, (name, "incorrect or interrupted sample")
        begin = offset // 16
        frames = packets[begin + len(clip) // 16 - 1][0] - packets[begin][0]
        duration = frames / REFRESH_HZ
        assert abs(duration - 2 * len(clip) / RATE) < 0.025, (name, duration)
        takes[name] = np.frombuffer(clip, np.uint8).reshape(-1, 16)
        print(f"{name} matched every wave-RAM packet over {duration:.3f} s.")
    mixed, _ = record(rom, mission, {0: ["b"], 9: ["a"]}, position=position)
    observed = [block for _, block in mixed]
    shot, door = takes["PISTOL"], takes["DOROPN"]
    # On controller fire, the earlier door sample must continue advancing.
    candidates = []
    for delay in range(1, len(door) - 32 + 1):
        lhs, rhs = shot[:32], door[delay:delay+32]
        blend = ((lhs & rhs) + (((lhs ^ rhs) & 0xee) >> 1)).tobytes()
        if blend in b"".join(observed):
            candidates.append(delay)
    assert candidates, "Pistol and moving door did not sound together"
    print("A live pistol shot and moving door mixed on the same 32 consecutive packets.")


def interactions(rom, capture=None):
    """Drive real shots and pickups in an isolated copy of the Hangar spawn."""
    from test_sprite_visibility import place_actors, position, set_thinker
    from test_cartridge import tap as press

    gb = PyBoy(io.BytesIO(rom), window="null", sound_emulated=True, sound_sample_rate=48000)
    try:
        gb.set_emulation_speed(0)
        gb.tick(180, False)
        press(gb, "start", 200)
        count = int.from_bytes(gb.memory[0xc102:0xc104], "little")
        for i in range(count):
            gb.memory[4, 0xd004 + 6*i] = 255
        baseline = io.BytesIO()
        gb.save_state(baseline)

        def prepare(actors, hp=100, armor=0, blue=False, weapon=2):
            baseline.seek(0)
            gb.load_state(baseline)
            gb.memory[0xc19b:0xc19d] = [hp,armor]
            gb.memory[0xcd6e] = int(blue)
            gb.memory[0xc198] = weapon
            gb.memory[0xc19e:0xc1a0] = [20,20]
            place_actors(gb, actors)

        def voices():
            return {NAMES[gb.memory[addr+5]-1] for addr in VOICE_SLOTS if gb.memory[addr]}

        # The PC reference locks the blast origin and disables other attackers.
        # The four unarmored results come from the original E1M1 thinker loop.
        for distance, hp, armor, blue, end_hp, end_armor, cue in (
            (32,100,0,False,0,0,"PLDETH"), (80,100,0,False,36,0,"PLPAIN"),
            (143,100,0,False,99,0,"PLPAIN"), (144,100,0,False,100,0,None),
            (80,100,100,False,57,79,"PLPAIN"), (80,100,100,True,68,68,"PLPAIN"),
            (20,1,0,False,0,0,"SLOP"),
        ):
            prepare([(0,-distance,20,0)], hp, armor, blue)
            gb.tick(65,False)
            gb.memory[0xc194:0xc196] = [0,0]
            gb.memory[0xff12] = gb.memory[0xff17] = 0
            first, output = {}, []
            hit = None
            overlapping = False
            for frame in range(180):
                if frame == 12:
                    gb.button("a",5)
                gb.tick(1,False,True)
                heard = voices()
                for sound in heard:
                    first.setdefault(sound, frame)
                if hit is None and gb.memory[0xc19b] != hp:
                    hit = frame
                overlapping |= {"BAREXP","PLPAIN"} <= heard
                if capture and distance == 80 and not armor:
                    output.append(gb.sound.ndarray.copy())
            assert (gb.memory[0xc19b],gb.memory[0xc19c]) == (end_hp,end_armor), (distance, first, gb.memory[0xc19b],gb.memory[0xc19c])
            assert gb.memory[4,0xd004] == 255 and "BAREXP" in first
            if cue:
                assert first["BAREXP"] <= hit < first[cue], (distance, hit, first)
                if cue == "PLPAIN":
                    assert overlapping and 3 <= first[cue]-hit <= 15, (distance,hit,first)
            else:
                assert "PLPAIN" not in first and hit is None
            if output:
                import wave
                samples = np.concatenate(output).astype(np.int16)
                assert np.ptp(samples) > 8
                with wave.open(str(capture), "wb") as wav:
                    wav.setparams((2,1,48000,0,"NONE","not compressed"))
                    wav.writeframes((samples+128).clip(0,255).astype(np.uint8).tobytes())
            print(f"Barrel at {distance} units, armor {armor} (blue={blue}): {end_hp} health, {cue or 'silent player'}.")

        prepare([(0,-80,20,0)], weapon=1)
        gb.tick(65,False)
        gb.button("a",5)
        gb.tick(44,False)
        assert gb.memory[4,0xd004] == 20 and 0 < gb.memory[4,0xd005] < 20
        prepare([(0,-80,20,0),(0,-144,20,0)])
        gb.tick(65,False)
        gb.button("a",5)
        gb.tick(155,False)
        assert gb.memory[4,0xd004] == gb.memory[4,0xd00a] == 255 and gb.memory[0xc19b] == 36

        # Insert a solid cell between a burning barrel and the player after
        # the gun trace. The blast must still sound on the far side.
        prepare([(0,-80,20,0)])
        gb.tick(65,False)
        gb.button("a",5)
        for _ in range(55):
            gb.tick(1,False)
            if gb.memory[4,0xd005] >= 128:
                break
        assert gb.memory[4,0xd005] >= 128
        x,y = position(gb)
        ox,oy = struct.unpack("<hh", bytes(gb.memory[0,0xb1f0:0xb1f4]))
        gb.memory[0,0xa000 + ((y-40-oy)//16)*64 + (x-ox)//16] = 255
        gb.tick(120,False)
        assert gb.memory[4,0xd004] == 255 and gb.memory[0xc19b] == 100

        prepare([(0,-80,20,0)], hp=200, weapon=4)
        gb.tick(65,False)
        gb.button("a",5)
        gb.tick(170,False)
        assert gb.memory[0xc19b] < 136 and gb.memory[0xc19f] == 19

        for kind, expected in ((6,"ITEMUP"),(13,"WPNUP"),(24,"GETPOW"),
                               (25,"GETPOW"),(34,"ITEMUP"),(35,"GETPOW"),
                               (36,"GETPOW"),(37,"GETPOW")):
            prepare([(0,-18,kind,0)])
            gb.tick(8,False)
            assert gb.memory[4,0xd004] == kind, "idle contact took the pickup"
            gb.button("up",8)
            heard = set()
            for _ in range(60):
                gb.tick(1,False)
                heard.update(voices())
            assert expected in heard and gb.memory[4,0xd004] == 255, (kind, heard)
        prepare([(0,-18,8,0)])
        gb.button("up",8)  # A full-health marine leaves the medikit in place.
        gb.tick(70,False)
        assert gb.memory[4,0xd004] == 8 and "ITEMUP" not in voices()
        print("Barrel durability, chained blasts, sight blocking, rocket splash, and pickup cues passed.")

        # Straddle the center ray with two stationary targets. Observe their
        # independent pellet damage before an exploding barrel can chain.
        split = False
        for seed in range(0,256,17):
            prepare([(-13,-176,20,80),(13,-176,20,80)])
            gb.memory[0xcdc3] = seed
            gb.button("a",6)
            for _ in range(32):
                gb.tick(1,False)
                left,right = gb.memory[4,0xd005],gb.memory[4,0xd00b]
                if 0<left<80 and 0<right<80:
                    split=True
                    break
            if split:
                break
        assert split,"A single shotgun blast never hit both sides of the center ray"
        print("One blast dealt independent pellet damage to two targets.")

        for kind,radius in ((0,20),(2,20),(3,30),(4,24),(20,10),(21,16),(27,16),(39,16),(40,16)):
            prepare([(0,-56,kind,100 if kind < 6 else 0)])
            if kind < 6:
                set_thinker(gb, 0)
            start_y=position(gb)[1]
            gb.button("up",120)
            gb.tick(120,False)
            actor_y=int.from_bytes(gb.memory[4,0xd002:0xd004],"little")
            assert position(gb)[1]-actor_y>=16+radius, (kind,"walked through a solid object")
            assert position(gb)[1]<start_y,(kind,"never approached the object")
        prepare([(0,-56,33,0)])
        start_y=position(gb)[1]
        gb.button("up",120)
        gb.tick(120,False)
        assert position(gb)[1]<start_y-56, "a corpse stopped the marine"

        monsters = (
            (20,"POSIT PISTOL POPAIN PODTH"), (30,"POSIT SHOTGN POPAIN PODTH"),
            (60,"BGSIT FIRSHT FIRXPL POPAIN BGDTH"), (110,"SGTSIT SGTATK DMPAIN SGTDTH"),
            (220,"BRSSIT FIRSHT FIRXPL DMPAIN BRSDTH"),
        )
        for kind,(health,required) in enumerate(monsters):
            prepare([(0,-(45 if kind == 3 else 105),kind,max(health,120))],hp=200,weapon=1)
            set_thinker(gb, 0, delay=1, heading=2)
            location = bytes(gb.memory[4,0xd000:0xd004])
            gb.memory[0xc19d] = 160
            world = set()
            for frame in range(1700):
                if frame == 590:
                    gb.button("a",1040)
                if frame%15 == 0:
                    gb.memory[0xc19b] = 200  # Keep listening through the entire encounter.
                # Keep the isolated monster on the firing line throughout this
                # sound-lifecycle test. It still chooses and executes attacks.
                gb.memory[4,0xd000:0xd004] = location
                gb.tick(1,False)
                world.update(voices())
            assert gb.memory[4,0xd005] == 0
            assert all(any(sound.startswith(prefix) for sound in world) for prefix in required.split()), (kind,world)
        print("All five enemy types produced their alert, attack, pain and death sounds.")
    finally:
        gb.stop(save=False)


def world_events(rom, wad):
    from test_episode_consistency import Camera

    fixtures = {
        1: [(0,"NOWAY"), (1,"DOROPN DORCLS"), (11,"SWTCHN BAREXP BAREXP BAREXP BAREXP")],
        2: [(28,"OOF"), (62,"PSTART PSTOP PSTART PSTOP")],
        3: [(20,"SWTCHN"), (20,"SWTCHN+STNMOV PSTOP"), (63,"SWTCHN+DOROPN SWTCHN")],
        5: [(97,"TELEPT")],
    }
    for n, cases in fixtures.items():
        mission = Mission(rom,wad,n)
        cam = Camera(rom,mission,n)
        try:
            for kind,sequence in cases:
                if kind:
                    lines = [r for r in mission.records if r[4] == kind]
                else:
                    lines = [(*mission.vertices[a],*mission.vertices[b],0,0,0,255)
                             for a,b,_,k,_,_,left in mission.lines if k == 0 and left == 65535]
                if n == 3 and kind == 20:
                    # Tag 27 raises a floor 2,307 units from its switch.
                    # Tag 16 raises two floors in the listener's own room.
                    tag = 27 if sequence == "SWTCHN" else 16
                    lines = [line for line in lines if line[5] == tag]
                poses = (pose for line in lines for pose in approaches(mission,line))
                gb = cam.view(*next(poses),False)
                for j in range(int.from_bytes(gb.memory[0xc102:0xc104],"little")):
                    if gb.memory[4,0xd004+6*j] < 6:
                        gb.memory[4,0xd005+6*j] = 0
                gb.button("up" if kind == 97 else "b",65 if kind == 97 else 5)
                cues,previous = [],[None]*len(VOICE_SLOTS)
                for frame in range(430):
                    gb.tick(1,False)
                    for voice,addr in enumerate(VOICE_SLOTS):
                        name = NAMES[gb.memory[addr+5]-1] if gb.memory[addr] else None
                        if name != previous[voice] and name:
                            cues.append((frame,name))
                        previous[voice] = name
                # The moving sector and switch start on the same action, on
                # separate voices. An LCD snapshot can split the two writes.
                cursor = 0
                for group in sequence.split():
                    group_times = []
                    for name in group.split("+"):
                        when = next((f for f,cue in cues if f >= cursor and cue == name),None)
                        assert when is not None, (n,kind,sequence,cues)
                        group_times.append(when)
                    assert max(group_times) - min(group_times) <= 4, (n,kind,cues)
                    cursor = max(group_times)+1
                if n == 3 and kind == 20 and sequence == "SWTCHN":
                    assert not any(cue in ("STNMOV","PSTOP") for _,cue in cues), cues
                if kind == 62:
                    assert all(cue != "SWTCHN" for _,cue in cues)  # This use line has no switch patch.
                print(f"E1M{n}, line type {kind}: {sequence}.")
        finally:
            cam.gb.stop(save=False)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--rom", type=Path, default=ROOT / "build/doom.gbc")
    parser.add_argument("--wad", type=Path, required=True)
    parser.add_argument("--capture", type=Path, help="Write the 80-unit shotgun, barrel and player recording")
    args = parser.parse_args()
    run(args.rom, args.wad)
    interactions(args.rom.read_bytes(),args.capture)
    world_events(args.rom.read_bytes(),Wad(args.wad))
