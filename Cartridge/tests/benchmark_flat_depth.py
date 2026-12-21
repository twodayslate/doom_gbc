"""Compare visible surfaces in the native flat views with matched Episode One PC cameras."""
import argparse
import csv
from multiprocessing import Pool
from pathlib import Path

import numpy as np
from test_episode_consistency import Camera, Mission, ROOT, Wad

FIXTURE = Path(__file__).parent / 'fixtures/pc-episode-surfaces.npz'


def native_surfaces(gb, old_sky):
    """One LCD sample per wall strip and tile row. Zero marks mixed/unclassified artwork."""
    page = 0x9c00 if gb.memory[0xff40] & 8 else 0x9800
    tile, attr = [np.asarray(gb.memory[b,page:page+448]).reshape(14,32)[:,:20] for b in (0,1)]
    bank = (attr & 8) != 0
    pal = attr & 7
    y, x = np.indices(tile.shape)
    out = np.zeros(tile.shape, np.uint8)
    out[~bank] = 4
    ordinary = bank & np.isin(tile,[0,1,2,5,119])
    below = y*8+4 >= gb.memory[0xc0ba]
    out[ordinary & (below | (pal != 5))] = 1
    out[ordinary & ~below & (pal == 5)] = 2
    if old_sky:
        out[bank & (pal == 0) & (tile == 1) & ~below] = 3
    else:
        out[~bank & (pal == 0) & (tile >= 21) & (tile <= 37)] = 3
    # The tile's center can lie on the plane side of a sub-tile wall contour.
    edge = ~bank & (tile >= 160)
    k = tile - 160
    sx = np.where(attr & 32, 3, 4)
    sy = np.where(attr & 64, 3, 4)
    outside = sy + .5 < k % 8 + np.choose(k % 32 // 8, [0,2,4,8])*(sx-3.5)/8
    out[edge & outside] = np.where(k//32 == 1, 1, 2)[edge & outside]
    return out


def audit(job):
    path, wad, mission, old_sky = job
    rom = path.read_bytes()
    level = Mission(rom,Wad(wad),mission)
    cam = Camera(rom,level,mission)
    samples = np.load(FIXTURE)
    poses, masks = samples[f'p{mission}'],samples[f'm{mission}']
    rows = []
    try:
        for pose, pc in zip(poses,masks):
            sector,x,y,yaw = map(int,pose)
            for mode in (1,3):
                gb = cam.view(x,y,yaw,mode)
                native = native_surfaces(gb, old_sky)
                horizon = gb.memory[0xc0ba]
                known = (pc > 0) & (native > 0)
                same = int(((pc == native) & known).sum())
                rows.append((mission,sector,x,y,yaw,mode,horizon,int(known.sum()),same,
                             int((pc>0).sum()),int(((pc==4)&(native==4)).sum()),
                             int((((pc==4)|(native==4))&known).sum())))
                if not old_sky:
                    assert horizon == 56, (mission,pose,horizon)
    finally:
        cam.gb.stop(save=False)
    return rows


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--wad',type=Path,required=True)
    p.add_argument('--rom',type=Path,default=ROOT/'build/doom.gbc')
    p.add_argument('--old-sky',action='store_true',help='Compare the previous solid-sky build')
    p.add_argument('--jobs',type=int,default=4)
    p.add_argument('--csv',type=Path,required=True)
    args=p.parse_args()
    with Pool(args.jobs) as workers:
        rows=[r for group in workers.map(audit,[(args.rom,args.wad,i,args.old_sky) for i in range(1,10)]) for r in group]
    with args.csv.open('w',newline='') as stream:
        w=csv.writer(stream);w.writerow(('mission','sector','x','y','yaw','mode','horizon','scored','correct','reference','wall_intersection','wall_union'));w.writerows(rows)
    arr = np.asarray(rows)
    for n in [*range(1,10),0]:
        area = arr[arr[:,0]==n] if n else arr
        total,correct,reference,intersection,union = area[:,7:12].sum(0)
        print(n,len(area),'surface',round(100*correct/total,2),'coverage',round(100*total/reference,2),
              'wall IoU',round(100*intersection/union,2),'tilted frames',sum(area[:,6]!=56),flush=True)
