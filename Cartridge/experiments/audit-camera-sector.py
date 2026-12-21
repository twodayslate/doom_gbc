"""Check exact camera sector ownership at load, live movement and teleports.

Only committed game-tick entry points are observed while controls run. The
original IWAD BSP selects expected sectors independently of the native grid.
"""
import argparse
import hashlib
import json
import re
import sys
from functools import lru_cache
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT/'tests')]
from test_episode_consistency import Camera, Mission, Wad, approaches, position
from test_ledge_visibility import clear_actors, finish_pages
from test_surface_joins import original_sector
from test_walls import Reference

p = argparse.ArgumentParser(description=__doc__)
p.add_argument('--rom', type=Path, required=True)
p.add_argument('--wad', type=Path, required=True)
p.add_argument('--output', type=Path, required=True)
a = p.parse_args()
rom = a.rom.read_bytes()
symbols = {k:int(v,16) for k,v in re.findall(r'^DEF (\S+) 0x([0-9A-Fa-f]+)$',
            Path(str(a.rom)+'.debug/symbols.noi').read_text(), re.M)}
wad = Wad(a.wad)
records = []
failures = []

def setup(number):
    level = Mission(rom, wad, number)
    camera = Camera(rom, level, number)
    reference = Reference(wad, number)
    @lru_cache(None)
    def expected(x,y):
        return original_sector(reference, wad, number, x+level.ox, level.oy-y)
    return level,camera,reference,expected

def observe(gb, level, expected, scenario):
    xy = position(gb)
    row = dict(mission=level.number if hasattr(level,'number') else gb.memory[0xc196]+1,
               scenario=scenario, position=xy, original_position=[xy[0]+level.ox,level.oy-xy[1]],
               zone=gb.memory[0xc1af], original=expected(*xy),
               special=gb.memory[0xccf8],support=gb.memory[0xc2f9],view_floor=int.from_bytes(bytes([gb.memory[0xc2d9]]),'little',signed=True)*8)
    records.append(row)
    if row['zone'] != row['original']:
        failures.append(row)
    return row

# Every real spawn must initialize camera semantics from its own source room.
for mission in range(1,10):
    level,camera,reference,expected = setup(mission)
    xy = (reference.start[0]-level.ox,level.oy-reference.start[1])
    gb = camera.view(*xy,128,1,hidden=range(level.objects))
    clear_actors(gb)
    finish_pages(gb)
    observe(gb,level,expected,'authored spawn')
    gb.stop(save=False)

# Cross an ordinary indoor/outdoor source boundary with real held controls.
level,camera,reference,expected = setup(6)
gb = camera.view(-1200-level.ox,level.oy+1416,64,1,hidden=range(level.objects))
clear_actors(gb)
finish_pages(gb)
scenario = ['live indoor/outdoor crossing']
def committed(_):
    if gb.memory[0xc1a4] == 1:
        observe(gb,level,expected,scenario[0])
address = symbols['_game_tick']
gb.hook_register(address>>16,address&65535,committed,None)
for button in ('up','down'):
    gb.button_press(button)
    for _ in range(100):
        gb.memory[0xc19b] = 100
        gb.tick(1,False)
    gb.button_release(button)
for _ in range(30):
    gb.tick(1,False)
walk_rows = [r for r in records if r['scenario']==scenario[0]]
walk_sectors = sorted({r['original'] for r in walk_rows})
assert any(reference.sectors[s][3].rstrip(b'\0')==b'F_SKY1' for s in walk_sectors),('No outdoor room crossed',walk_sectors)
assert any(reference.sectors[s][3].rstrip(b'\0')!=b'F_SKY1' for s in walk_sectors),('No indoor room crossed',walk_sectors)
gb.stop(save=False)

# Trigger all three authored teleport destinations through their real walk line.
teleports = []
for mission in (5,8,9):
    level,camera,reference,expected = setup(mission)
    line = next(r for r in level.records if r[4] in (39,97))
    opened=tuple(s for s in line[-2:] if s!=255 and level.native[s][1]-level.native[s][0]<7)
    xyz = next(approaches(level,line,opened))
    gb = camera.view(*xyz,1,opened=opened,hidden=range(level.objects))
    clear_actors(gb)
    finish_pages(gb)
    start = position(gb)
    gb.button_press('up')
    for tick in range(240):
        gb.memory[0xc19b] = 100
        gb.tick(1,False)
        now = position(gb)
        if abs(now[0]-start[0])+abs(now[1]-start[1]) > 400:
            break
    else:
        raise AssertionError(('No real teleport',mission,start,position(gb)))
    gb.button_release('up')
    # Wait for the committed camera after the teleport's own reaction delay.
    for _ in range(30):
        gb.tick(1,False)
    row = observe(gb,level,expected,'real walk-line teleport')
    row['approach_doors_staged_open']=list(opened)
    assert row['support']==row['original'],('Teleport support mismatch',row)
    teleports.append(row)
    gb.stop(save=False)

report = dict(rom=str(a.rom.resolve()),sha256=hashlib.sha256(rom).hexdigest(),
              spawn_checks=9,committed_movement_checks=len(walk_rows),
              crossed_source_sectors=walk_sectors,teleport_checks=len(teleports),
              mismatches=len(failures),failures=failures,records=records)
a.output.parent.mkdir(parents=True,exist_ok=True)
a.output.write_text(json.dumps(report,indent=2))
print(json.dumps({k:v for k,v in report.items() if k not in ('records','failures')}))
assert not failures, ('Camera differs from original BSP room',len(failures))
