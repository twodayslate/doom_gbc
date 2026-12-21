"""Validate native table payloads, full footprints and independent grid rays."""
import argparse
import json
import subprocess
import tempfile
from pathlib import Path

import numpy as np
from test_episode_consistency import Mission, Wad


def sight_table(rom, n, count):
    bank=np.frombuffer(rom,dtype=np.uint8,offset=(274+n-1)*16384,count=16384)
    base=bank.view("<u2")[::-1][:count].astype(int)-16384
    assert base.min()>=0 and base.max()+(count+3)//4<=16384-2*count
    col=np.arange(count)[None,:]
    table=(bank[base[:,None]+col//4] >> (2*(col%4)))&3
    assert table.max()<=2 and (table.T==table).all()
    return table


def rays(grid, table, rng, batches):
    # Sample from physical grid cells including all dynamic openings,
    # with the runtime's exact integer trajectory. Use both long and local
    # rays. Count every uncertain case without marking it as a speedup.
    cells=np.argwhere(grid<254)
    stats=np.zeros(3,dtype=np.int64)
    skipped=0
    for k in range(batches):
        starts=cells[rng.integers(len(cells),size=8192)]
        if k%2:
            ends=starts + rng.integers(-20,21,size=starts.shape)
            ends=ends.clip(0,np.array(grid.shape)-1)
        else:
            ends=cells[rng.integers(len(cells),size=8192)]
        a=starts*16+rng.integers(16,size=starts.shape)
        b=ends*16+rng.integers(16,size=starts.shape)
        span=np.abs(b-a).max(axis=1)
        mask=(grid[tuple(ends.T)]<254) & (span<=2100)
        a,b,span=a[mask],b[mask],span[mask]
        src=grid[tuple((a//16).T)]
        dst=grid[tuple((b//16).T)]
        decision=table[src,dst]
        stats+=np.bincount(decision,minlength=3)
        chosen=decision!=0
        if not chosen.any():
            continue
        a,b,span=a[chosen],b[chosen],span[chosen]
        n=span//16+1
        i=np.minimum(np.arange(n.max()+1),n[:,None])
        def axis(ax):
            delta=(b-a)[:,ax,None]
            return (a[:,ax,None]+np.sign(delta)*(np.abs(delta)*i//n[:,None]))//16
        samples=grid[axis(0),axis(1)]
        blocked=(samples==255).any(axis=1)
        same=(samples==src[chosen,None]).all(axis=1)
        assert (blocked==(decision[chosen]==2)).all()
        assert (same==(decision[chosen]==1)).all()
        skipped+=len(a)
    return dict(sampled=int(stats.sum()), clear=int(stats[1]), blocked=int(stats[2]),
                uncertain=int(stats[0]), resolved=skipped)


def main(a):
    image=a.rom.read_bytes()
    rng=np.random.default_rng(62001)
    dims=[]
    rows=[]
    for n in range(1,10):
        m=Mission(image,Wad(a.wad),n)
        h,w=m.grid.shape
        dims.extend((str(w//8),str(h//8)))
        table=sight_table(image,n,len(m.native))
        active=np.unique(m.grid[m.grid<254])
        assert (table[active,active]!=2).all()
        for i in np.nonzero(table.diagonal()==1)[0]:
            y,x=np.nonzero(m.grid==i)
            assert np.all(m.grid[y.min():y.max()+1,x.min():x.max()+1]==i)
        rows.append(dict(mission=n,**rays(m.grid,table,rng,a.batches)))
        print(rows[-1],flush=True)
    with tempfile.TemporaryDirectory() as tmp:
        exe=Path(tmp)/"footprints"
        subprocess.run(["cc","-Wall","-Wextra","-O3",Path(__file__).with_name("check_combat_footprints.c"),
                        "-o",exe],check=True)
        result=subprocess.check_output([exe,a.rom,*dims],text=True)
        assert len(result.splitlines())==9
        for row,line in zip(rows,result.splitlines()):
            n,clear,blocked=map(int,line.split())
            assert n==row["mission"]
            row.update(clear_positions=clear,blocked_positions=blocked)
    print({k:sum(r[k] for r in rows) for k in rows[0] if k!='mission'})
    a.output.write_text(json.dumps(rows,indent=2)+"\n")


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--rom",type=Path,required=True)
    p.add_argument("--wad",type=Path,required=True)
    p.add_argument("--output",type=Path,required=True)
    p.add_argument("--batches",type=int,default=40)
    main(p.parse_args())
