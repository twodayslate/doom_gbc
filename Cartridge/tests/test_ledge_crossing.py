"""Check elevated sprite presentation during movement, with the live AI and HUD.

Only the starting view is staged. During playback the CPU is never hooked,
and all sprite, grid, thinker, animation and projectile state is read-only.
"""
from pathlib import Path
import argparse
import csv
import struct

import numpy as np

from test_episode_consistency import Camera, Mission, Wad
from test_cartridge import position
from view_modes import SHARED

ROUTES = ((3024, -3278, 28), (2936, -3232, 18), (3024, -3278, 16),
          (3040, -3280, 20), (3024, -3278, 32), (2890, -3210, 18))


def measure(gb, level):
    r = gb.memory
    px, py = position(gb)
    mx, my, kind, health = struct.unpack('<HHBB',bytes(r[4,0xd00c:0xd012]))
    assert kind == 2 and health > 0
    # OBJ palette 7 is the ledge actor in these views. Missiles use a
    # different palette. Count foreground pixels within the actual strips.
    ink = 0
    rgb = gb.screen.ndarray[:64,:,:3].astype(int)
    for y, x, tile, attr in struct.iter_unpack('<4B',bytes(r[0xfe00:0xfea0])):
        if not 0 < y < 72 or not 0 < x < 168 or attr & 7 != 7:
            continue
        block = rgb[max(0,y-16):y,max(0,x-8):x]
        red, green, blue = block.transpose(2,0,1)
        ink += np.count_nonzero((red>100) & (red>green+10) & (red>blue+10))
    fireballs = sum(k == 29 and state > 0 for x,y,k,state,_,_ in
                    struct.iter_unpack('<HHBBBB',bytes(r[4,0xdde0:0xde10])))
    return (px+level.ox,level.oy-py,mx+level.ox,level.oy-my,
            int(ink),fireballs,r[0xc19b],r[0xcd18])


def run(rom, target=None, baseline=False, mode=5):
    data = rom.read_bytes()
    wad = Wad(Path('build/optimization-lab/round4/geometry-fixture.wad'))
    level = Mission(data,wad,1)
    camera = Camera(data,level,1,sound=True,readiness_refreshes=900)
    records = []
    try:
        for j,(x,y,yaw) in enumerate((*ROUTES, ROUTES[0])):
            moving = j < len(ROUTES)
            gb = camera.view(x-level.ox,level.oy-y,yaw,mode)
            if moving:
                gb.button_press('up')
            samples = []
            for i in range(58 if moving else 180):
                gb.tick(1,True)
                row = measure(gb,level)
                samples.append(row)
                records.append((j,i,*row))
                if target and j in (0,1,6):
                    gb.screen.image.save(target / f'run{j}-{i:03d}.png')
            if moving:
                gb.button_release('up')
            hidden = [i for i,s in enumerate(samples) if s[4] < 8]
            print(j, 'first visible', next((i for i,s in enumerate(samples) if s[4]>=8),None),
                  'frames below 8 pixels',len(hidden),'fireball frames',sum(s[5]>0 for s in samples),
                  'health',samples[-1][6],flush=True)
            if not baseline:
                assert not any(s[-1] for s in samples)
                if moving:
                    assert samples[-1][0]-x > 80
                    assert not hidden, (j,hidden,samples[hidden[0]])
                else:
                    assert any(s[5] for s in samples) and samples[-1][6]<100
    finally:
        camera.gb.stop(save=False)
    if target:
        with (target/'crossing.csv').open('w',newline='') as f:
            w=csv.writer(f)
            w.writerow(('route','refresh','x','y','imp_x','imp_y','warm_pixels_in_enemy_strips',
                        'fireballs','health','queue_overflow'))
            w.writerows(records)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("rom", type=Path)
    parser.add_argument("target", type=Path, nargs="?")
    parser.add_argument("--baseline", action="store_true")
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument("--projected", action="store_const", dest="mode", const=7)
    modes.add_argument("--shared", action="store_const", dest="mode", const=SHARED)
    parser.set_defaults(mode=5)
    args = parser.parse_args()
    if args.target:
        args.target.mkdir(parents=True, exist_ok=True)
    run(**vars(args))
