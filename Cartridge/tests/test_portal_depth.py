"""Check optical windows, physical collision, and actors on both sides of a grille."""
import argparse
import io
from pathlib import Path

import numpy as np
from test_episode_consistency import Camera, Mission, ROOT, Wad
from test_sprite_visibility import place_actors


def window(rom, wad):
    camera = Camera(rom, Mission(rom, wad, 5), 5)
    try:
        for mode in (1, 3):
            gb = camera.view(3480, 1912, 64, mode)
            depth = int.from_bytes(gb.memory[0xc1e0:0xc1e2], 'little')
            assert depth >= 300, ('window blocked sight', depth)
            count = gb.memory[6, 0xdffc]
            assert count
            gb.memory[0x4000] = 0
            for i in range(count):
                address = gb.memory[6, 0xda00+i] + 256*gb.memory[6, 0xdb00+i]
                assert gb.memory[address] == 255, ('window opened the movement grid', address)
    finally:
        camera.gb.stop(save=False)


def visible_grille(gb):
    depth = np.zeros((28,40), np.uint16)
    for column in range(40):
        for layer in range(2):
            address = 0xdd00 + 18*column + 9*layer
            z = int.from_bytes(gb.memory[6,address:address+2], 'little')
            inks = gb.memory[6,address+2:address+9]
            for row in range(28):
                if inks[row//4] >> (2*(row%4)) & 3:
                    if z and (depth[row,column] == 0 or z < depth[row,column]):
                        depth[row,column] = z
    return depth.repeat(4,0).repeat(4,1)


def grille(rom, wad):
    level = Mission(rom,wad,9)
    camera = Camera(rom,level,9)
    try:
        for mode in (1,3):
            gb = camera.view(1448,1720,96,mode,hidden=range(len(level.actors)))
            start = io.BytesIO()
            gb.save_state(start)

            def capture(actor, enabled):
                start.seek(0)
                gb.load_state(start)
                if not enabled:
                    gb.memory[0x4000] = 2
                    gb.memory[0xa740] = 0
                    gb.memory[0x4000] = 0
                    gb.memory[0xce02] = 0
                place_actors(gb, [] if actor is None else [actor])
                gb.memory[0xc1a6] = 1
                for _ in range(205):
                    gb.memory[0xc283:0xc285] = [1,0]
                    gb.tick(1,True)
                z = int.from_bytes(gb.memory[0xc20a:0xc20c], 'little')
                return gb.screen.ndarray[:112,:,:3].copy(), z

            wall,_ = capture(None,True)
            bare,_ = capture(None,False)
            # A nearby tech pillar and a fallen soldier on the far side. The
            # no-grille frame provides the actual silhouette for each comparison.
            for near,actor in [(True,(-24,74,27,0)),(False,(-42,162,0,0))]:
                reference,_ = capture(actor,False)
                output,z = capture(actor,True)
                depth = visible_grille(gb)
                silhouette = np.any(reference != bare,axis=2)
                visible = np.any(output != wall,axis=2)
                if near:
                    front = silhouette & (depth > z+2)
                    assert front.sum() > 1000 and visible[front].mean() > .95
                else:
                    covered = silhouette & (depth > 0) & (depth < z-2)
                    opening = silhouette & (depth == 0)
                    assert covered.sum() > 100 and not visible[covered].any()
                    assert opening.sum() > 30 and visible[opening].mean() > .90
    finally:
        camera.gb.stop(save=False)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--rom', type=Path, default=ROOT/'build/doom.gbc')
    parser.add_argument('--wad', type=Path, required=True)
    args = parser.parse_args()
    rom,wad = args.rom.read_bytes(),Wad(args.wad)
    window(rom,wad)
    grille(rom,wad)
    print('Window collision and LCD visibility in front of, through, and behind grilles passed in both flat modes.')
