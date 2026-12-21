"""Check real trigger presses, ammunition and refire time against Doom's 35 Hz states."""
import argparse
import io
import re
import struct
from pathlib import Path

from pyboy import PyBoy

from benchmark_fps import REFRESH_HZ, ROOT, tap

AMMO = 0xc19d
CURRENT = 0xc198
MODE = 0xc1a4


def run(rom):
    gb = PyBoy(io.BytesIO(rom.read_bytes()), window="null", sound_emulated=True)
    try:
        gb.set_emulation_speed(0)
        gb.tick(180, False)
        tap(gb, "start")
        start = io.BytesIO()
        gb.save_state(start)

        # If this exact build has symbols, also check each logical firing
        # deadline, independent of when its LCD refresh was presented.
        deadlines = []
        trigger_tics = []
        symbols = next((path for path in (rom.with_suffix(".noi"), Path(str(rom)+".debug")/"symbols.noi")
                        if path.is_file()), None)
        if symbols:
            match = re.search(r"^DEF _fire_weapon (0x[0-9a-fA-F]+)$", symbols.read_text(), re.M)
            address = int(match[1],16)
            fire_target=address
            match = re.search(r"^DEF _weapon_tick (0x[0-9a-fA-F]+)$", symbols.read_text(), re.M)
            address = int(match[1],16)
            def trigger(_):
                # The authoritative input and clock belong to the consumed tic,
                # even when several attacks complete in one LCD refresh.
                if gb.memory[0xcd16]&16 and gb.memory[0xcd60]==0 and gb.memory[0xcd66]==255:
                    trigger_tics.append(int(gb.memory[0xcd14]))
            weapon_target=address
            def entered(_):
                bank=int(gb.memory[0xff90])+(256 if gb.memory[0xcd0f] else 0)
                address=int(gb.register_file.HL)
                if bank==fire_target>>16 and address==fire_target&65535:
                    deadlines.append(int(gb.memory[0xcd63]))
                elif bank==weapon_target>>16 and address==weapon_target&65535:
                    trigger(None)
            gb.hook_register(0, 0x20, entered, None)

        def equip(weapon, ammo=(200, 80, 80)):
            start.seek(0)
            gb.load_state(start)
            gb.memory[CURRENT] = weapon
            gb.memory[CURRENT+1] = 63
            gb.memory[AMMO:AMMO+3] = list(ammo)

        def shots(weapon, run_for, *, hold=1, turn=False):
            equip(weapon)
            deadlines.clear()
            trigger_tics.clear()
            slot = {1: 0, 2: 1, 3: 0, 4: 2}[weapon]
            ammo = gb.memory[AMMO+slot]
            angles, fired = set(), []
            accepted = None
            gb.button("a", hold)
            if turn:
                gb.button("right", run_for)
            for frame in range(run_for):
                if weapon == 4:
                    gb.memory[0xc19b] = 200  # Isolate firing cadence from rocket splash.
                gb.tick(1, False)
                assert gb.memory[MODE] == 1
                if accepted is None and gb.memory[0xcd60] == 1:
                    accepted = frame
                current = gb.memory[AMMO+slot]
                fired.extend([frame] * (ammo-current))
                ammo = current
                angles.add(gb.memory[CURRENT-1])
            assert not turn or len(angles) > 10
            if not turn and fired:
                windup = {1:4, 2:3, 3:0, 4:8}[weapon]
                if symbols:
                    assert trigger_tics and (deadlines[0]-trigger_tics[0])&255 == windup, (weapon, deadlines, trigger_tics)
                else:
                    assert accepted is not None and abs(fired[0]-accepted-windup*REFRESH_HZ/35) <= 5
            return fired

        # A tap commits the complete attack. The chaingun has two firing states.
        for weapon, count in ((1,1), (2,1), (3,2), (4,1)):
            assert len(shots(weapon, 125)) == count, weapon
        for weapon, tics in ((1,14), (2,37), (3,4), (4,20)):
            for turn in (False, True):
                # A few costly LCD updates bias the endpoints of a short
                # rocket volley. Measure sustained cadence across 30+ rounds.
                span = 1200 if weapon == 4 else 350
                fired = shots(weapon, span, hold=span-5, turn=turn)
                average = (fired[-1]-fired[0]) / (len(fired)-1) / REFRESH_HZ
                if symbols:
                    differences = [(b-a) & 255 for a,b in zip(deadlines,deadlines[1:])]
                    assert len(deadlines) == len(fired) and set(differences) == {tics}, (weapon,deadlines)
                if not symbols:
                    assert abs(average-tics/35) < 0.025, (weapon, turn, average, fired)
                # Native deadlines are authoritative for gameplay chronology.
                # Slow render catch-up can bunch several correct shots into a
                # single LCD interval; retain that presentation limit explicitly.
                print(f"Weapon {weapon}, turning={turn}: LCD {average:.3f} s per observed shot; native {tics}/35 s (PC {tics/35:.3f} s).")

        # Sweep short taps through different parts of both render paths.
        for turning in (False, True):
            for offset in range(32):
                equip(1)
                if turning:
                    gb.button("right", 80)
                gb.tick(offset+1, False)
                gb.button("a", 1)
                # Wait beyond the producer tail at the tap. A preexisting
                # render backlog can contain35 older commands before this tap.
                before=int.from_bytes(gb.memory[0xcd10:0xcd12], "little")
                for _ in range(900):
                    gb.tick(1, False)
                    after=int.from_bytes(gb.memory[0xcd12:0xcd14], "little")
                    if 35 <= (after-before)&65535 < 32768:
                        break
                else:
                    raise AssertionError(("35 simulation tics missed within900 LCD refreshes", turning, offset))
                assert not gb.memory[0xcd18]
                assert gb.memory[AMMO] == 199, ("lost or doubled tap", turning, offset, gb.memory[AMMO], before, after)
        print("All 64 one-refresh trigger taps fired exactly once.")

        equip(1)
        origin = bytes(gb.memory[0xc182:0xc186])
        yaw = gb.memory[CURRENT-1]
        for button in ("b", "right", "a"):
            gb.button(button, 55)
        gb.tick(60, False)
        assert bytes(gb.memory[0xc182:0xc186]) != origin
        assert gb.memory[CURRENT-1] == yaw and gb.memory[AMMO] < 199

        # Select while the shotgun is pumping. The shot finishes before lowering.
        equip(2)
        gb.button("a", 2)
        gb.tick(20, False)
        gb.button("select", 5)
        gb.tick(15, False)
        assert gb.memory[CURRENT] == 2
        gb.tick(135, False)
        assert gb.memory[CURRENT] == 3 and gb.memory[AMMO+1] == 79

        # A dry shotgun selects the loaded chaingun before fists.
        equip(2, (5,0,0))
        gb.button("a", 3)
        gb.tick(120, False)
        assert gb.memory[CURRENT] == 3 and gb.memory[AMMO] == 5

        for saw_pose in (0,3):
            equip(5)
            for _ in range(60):
                gb.tick(1,False)
                if gb.memory[0xcd60] == 0 and gb.memory[AMMO+3] == saw_pose:
                    break
            else:
                raise AssertionError(("Missing saw idle pose",saw_pose))
            tap(gb,"select")
            assert gb.memory[CURRENT] == 0 and gb.memory[AMMO+3] == 0, (
                "The fist inherited the chainsaw pose",saw_pose)

        # Pause inside the attack wind-up and let LCD time pass while on the map.
        equip(1)
        gb.button("a", 1)
        gb.tick(3, False)
        gb.button("start", 4)
        for _ in range(900):
            gb.tick(1, False)
            if gb.memory[MODE] == 2:break
        else:raise AssertionError(("pause command not consumed within900refreshes", gb.memory[MODE]))
        before = bytes(gb.memory[AMMO:AMMO+5])
        gb.tick(120, False)
        assert bytes(gb.memory[AMMO:AMMO+5]) == before
        tap(gb, "start")
        for _ in range(900):
            if gb.memory[AMMO] == 199:break
            gb.tick(1,False)
        else:raise AssertionError(("paused attack did not resume",gb.memory[MODE],gb.memory[AMMO],gb.memory[0xcd60],gb.memory[0xcd63],gb.memory[0xcd14]))
    finally:
        gb.stop(save=False)


def crowded_turn(rom, wad_path, quality=0):
    from test_episode_consistency import Camera, Mission, Wad, encounter

    cartridge = rom.read_bytes()
    mission = Mission(cartridge, Wad(wad_path), 3)
    camera = Camera(cartridge, mission, 3, sound=True, readiness_refreshes=900)
    try:
        _, _, x, y, yaw = encounter(mission)
        gb = camera.view(x, y, yaw, quality)
        gb.memory[0xc19b] = 200
        gb.button("right", 720)
        gb.button("a", 720)
        fired, visible = [], 0
        ammo = gb.memory[AMMO]
        for frame in range(720):
            gb.memory[0xc19b] = 200  # Hold the listener in the same live encounter.
            gb.tick(1, False)
            assert gb.memory[MODE] == 1
            current = gb.memory[AMMO]
            fired.extend([frame] * max(0, ammo-current))
            ammo = current
            oam = struct.iter_unpack("4B", bytes(gb.memory[0xfe00:0xfea0]))
            if any(y and tile < 88 and attr == 4 for y, _, tile, attr in oam):
                visible += 1
        duration = (fired[-1]-fired[0]) / (len(fired)-1) / REFRESH_HZ
        assert abs(duration-14/35) < 0.035 and visible, (fired, visible)
        print(f"Toxin Refinery crowded turn: {duration:.3f} s per pistol shot, {visible} refreshes with muzzle flash.")
    finally:
        camera.gb.stop(save=False)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--rom", type=Path, default=ROOT / "build/doom.gbc")
    parser.add_argument("--wad", type=Path, help="Also test firing in a crowded Toxin Refinery turn")
    parser.add_argument("--quality", type=int, choices=(0, 1, 3, 5), default=0,
                        help="Presentation used for the optional crowded fight")
    args = parser.parse_args()
    run(args.rom)
    if args.wad:
        crowded_turn(args.rom, args.wad, args.quality)
