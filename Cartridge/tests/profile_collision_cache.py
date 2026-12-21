"""Replay the game's movement queries against byte-bounded collision caches.

The real single-entry cache is checked before each query. Modelled variants
reserve eight bytes for each descriptor and retain the same invalidations.
Only static line records are reused. Door and floor heights remain live.
"""
import argparse
import json
import math
import struct
from collections import OrderedDict
from pathlib import Path

from benchmark_combat import Camera, Mission, Wad, encounter, measure
from command_history import symbols_for


def costs(data, n, requests, slots):
    entries = OrderedDict()
    loads = size = peak = 0
    for block, reset in requests:
        if reset:
            entries.clear()
        if block in entries:
            entries.move_to_end(block)
            continue
        address = (256+18+n-1)*16384 + 3*block
        bank, ptr = struct.unpack_from('<BH',data,address)
        assert ptr & 0x4000
        offset = (bank + 256*int(bool(ptr & 0x8000) or not bank))*16384 + (ptr&0x3fff)
        length = 15*data[offset]
        assert length <= 0x8a0, (block, length)
        loads += 1
        size += length
        available = 0x8a0 - 8*slots
        while entries and (len(entries)==slots or sum(entries.values())+length>available):
            entries.popitem(last=False)
        if length<=available:
            entries[block]=length
        peak = max(peak, sum(entries.values()))
    return dict(loads=loads, payload_bytes=size, peak_bytes=peak)


def run(args):
    data = args.rom.read_bytes()
    symbols = symbols_for(args.rom)
    bank = symbols['_player_sector'] >> 16
    code = data[bank*16384:(bank+1)*16384]
    # ld hl, #G.footing_block / ld a,(hl+) / ld h,(hl) / sub c
    # is the equality test for BC (the requested 128-unit block).
    sig = bytes.fromhex('21f6c22a669120047c9028055950cd')
    assert code.count(sig)==1, 'Movement kernel changed. Check block register before measuring.'
    pc = 0x4000 + code.index(sig)
    report = []
    for n in args.missions:
        mission = Mission(data,Wad(args.wad),n)
        i,j,x,y,_ = encounter(mission)
        tx,ty = mission.actors[i][:2]
        yaw = round(math.atan2(ty-y, tx-x)*256/math.tau)%256
        cam = Camera(data,mission,n,sound=True,readiness_refreshes=900)
        try:
            gb = cam.view(x,y,yaw,args.mode)
            queries=[]
            loads=[]
            def read_directory(_):
                reg=gb.register_file
                if reg.B or reg.C: return
                desc=(reg.D<<8)|reg.E
                if not 0xc000<=desc<=0xcffc or gb.memory[desc]!=18+n-1: return
                encoded=int.from_bytes(gb.memory[desc+1:desc+3],'little')
                if encoded<0xc000 or (encoded-0xc000)%3: return
                block=(encoded-0xc000)//3
                if queries and queries[-1][0]==block:
                    loads.append(block)
            def trace(_):
                reg=gb.register_file
                block=(reg.B<<8)|reg.C
                old=int.from_bytes(gb.memory[0xc2f6:0xc2f8],'little')
                if queries:
                    assert old==65535 or old==queries[-1][0],(n,old,queries[-1])
                queries.append((block,old==65535))
            gb.hook_register(bank,pc,trace,None)
            gb.hook_register(0, symbols['_copy_rom'], read_directory, None)
            metrics=measure(gb,['right','a'],300)
            variants={size:costs(data,n,queries,size) for size in (1,2,4,8,16)}
            report.append(dict(mission=n,quality=args.mode,requests=len(queries),actual_loads=len(loads),metrics=metrics,variants=variants))
            print(n,len(queries),len(loads),[v['loads'] for v in variants.values()],[v['payload_bytes'] for v in variants.values()],flush=True)
        finally:
            cam.gb.stop(save=False)
    args.output.write_text(json.dumps(report,indent=2)+'\n')


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--rom',type=Path,required=True)
    p.add_argument('--wad',type=Path,required=True)
    p.add_argument('--output',type=Path,required=True)
    p.add_argument('--mode',type=int,default=5)
    p.add_argument('--missions',type=int,nargs='+',default=list(range(1,10)))
    run(p.parse_args())
