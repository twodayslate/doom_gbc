"""Compare native pickup transactions with the PC P_TouchSpecialThing fixture."""
import argparse
import io
import struct
from pathlib import Path

from pyboy import PyBoy
from test_cartridge import position, tap
from test_episode_consistency import ROOT, TYPES
from episode_pickups import ITEMS


def check(rom):
    kinds = TYPES | {key: 34+i for i,key in enumerate(ITEMS)}
    gb = PyBoy(str(rom),window="null",sound_emulated=False)
    mismatches = []
    try:
        gb.set_emulation_speed(0)
        gb.tick(180,False)
        tap(gb,"start",200)
        x,y=position(gb)
        for i in range(int.from_bytes(gb.memory[0xc102:0xc104],"little")):
            gb.memory[4,0xd004+6*i]=255
        memory=io.BytesIO()
        gb.save_state(memory)
        fixture = Path(__file__).parent/"fixtures/episode-pickups.txt"
        for row in fixture.read_text().splitlines():
            setup,thing,*expected=map(int,row.split())
            memory.seek(0)
            gb.load_state(memory)
            hp,armor,blue,keys,bullets,shells,rockets,owned,pack=[
                (50,0,0,0,0,0,0,3,0), (200,200,1,7,200,50,50,63,0),
                (99,99,0,0,399,99,99,63,1)
            ][setup]
            variant=2 if thing<0 else int(thing in (2019,2046,2048,2049))
            gb.memory[0xc199:0xc1a0]=[owned,keys,hp,armor,min(255,bullets),shells,rockets]
            gb.memory[0xcd6e]=blue
            gb.memory[0xcdca:0xcdcc]=[pack,max(0,bullets-255)]
            gb.memory[4,0xd000:0xd006]=struct.pack("<HHBB",x,y-20,kinds[abs(thing)],variant)
            gb.memory[4,0xd900:0xd902]=[0,0]
            gb.memory[0xc271:0xc273]=[1,0]
            gb.button("up",12)
            gb.tick(45,False)
            actual=[int(gb.memory[4,0xd004]==255),gb.memory[0xc19b],gb.memory[0xc19c],
                    gb.memory[0xcd6e],gb.memory[0xc19a],gb.memory[0xc19d]+gb.memory[0xcdcb],
                    gb.memory[0xc19e],gb.memory[0xc19f],gb.memory[0xc199],gb.memory[0xcdca]]
            if actual!=expected:
                mismatches.append((setup,thing,expected,actual))
        assert not mismatches, mismatches
        print("All 81 pickup transactions matched the PC inventory and consumption results.")
        check_powerups(gb, memory)
    finally:
        gb.stop(save=False)


def check_powerups(gb, initial):
    """Time powers across LCD refreshes, including a second pickup during use."""
    from benchmark_fps import REFRESH_HZ
    from test_sprite_visibility import place_actors

    def read_timer(address):
        return int.from_bytes(gb.memory[address:address + 2], "little")

    def collect(kind):
        place_actors(gb, [(0, -20, kind, 0)])
        start = position(gb)
        duplicate = kind == 36 and gb.memory[0xcdd0]
        gb.button_press("up")
        for _ in range(150):
            gb.tick(1, False)
            if gb.memory[4,0xd004] == 255 or (duplicate and position(gb) != start):
                break
        gb.button_release("up")
        gb.tick(2,False)

    # Doom's IRONTICS, INVISTICS and INFRATICS are expressed at 35 Hz.
    for kind, address, seconds in ((25, 0xc1b3, 60), (35, 0xcdcc, 60), (37, 0xcdce, 120)):
        initial.seek(0)
        gb.load_state(initial)
        collect(kind)
        assert gb.memory[4, 0xd004] == 255
        assert 35 * seconds - 16 <= read_timer(address) <= 35 * seconds
        gb.tick(round(REFRESH_HZ * 10), False)
        assert abs(read_timer(address) - 35 * (seconds - 10)) <= 18
        collect(kind)
        assert gb.memory[4, 0xd004] == 255
        assert 35 * seconds - 16 <= read_timer(address) <= 35 * seconds
        gb.tick(round(REFRESH_HZ * (seconds - 1)), False)
        assert 12 <= read_timer(address) <= 43
        gb.tick(round(2 * REFRESH_HZ), False)
        assert read_timer(address) == 0

    initial.seek(0)
    gb.load_state(initial)
    collect(36)
    assert gb.memory[0xcdd0] == 1 and gb.memory[4, 0xd004] == 255
    collect(36)
    assert gb.memory[0xcdd0] == 1 and gb.memory[4, 0xd004] == 36
    print("Suit, invisibility and goggles refreshed and expired on schedule. The duplicate computer map stayed in place.")


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--rom",type=Path,default=ROOT/"build/doom.gbc")
    check(parser.parse_args().rom)
