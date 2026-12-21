"""Build a host-side 16-unit movement classification table from the supplied ROM.

The pack is an experiment. It never patches a cartridge. Each 128-unit block
has an 8x8 mask. Four 2-bit cells fit in a byte. Zero requests the existing
runtime test, one skips the line loop and two rejects a static blocker.
"""
from argparse import ArgumentParser
from pathlib import Path
from profile_clearance import Mission, Wad, fetch, proof
import hashlib
import json
import struct


def pack(args):
    data=args.rom.read_bytes()
    result=bytearray()
    masks={}
    directories=[]
    totals=[0,0,0]
    for n in range(1,10):
        mission=Mission(data,Wad(args.wad),n)
        w,h=data[mission.spawn[0]*16384+mission.spawn[1]-7:mission.spawn[0]*16384+mission.spawn[1]-5]
        assert w*h*64==mission.grid.size
        directories.append(dict(mission=n,width=w,height=h,offset=len(result)))
        for block in range(w*h):
            ptr=fetch(data,(256+18+n-1)*16384+block*3)
            lines=list(struct.iter_unpack('<4BHHhhBBB',data[ptr+1:ptr+1+15*data[ptr]]))
            mask=bytearray(16)
            for i in range(64):
                cell=proof(lines,(i%8)*16,(i//8)*16,16,20,30)
                value=('exact_test','no_lines','blocked').index(cell)
                totals[value]+=1
                mask[i//4]|=value<<((i%4)*2)
            index=masks.setdefault(bytes(mask),len(masks))
            result.extend(struct.pack('<H',index))
        print(n,w,h,len(masks),flush=True)
    directory_bytes=len(result)
    for mask in masks: result.extend(mask)
    # Check all 16-bit IDs and decoded masks before reporting space.
    table=list(masks)
    for offset in range(0,directory_bytes,2):
        ident=struct.unpack_from('<H',result,offset)[0]
        pos=directory_bytes+16*ident
        assert result[pos:pos+16]==table[ident]
    uniform=[i for i in range(256,512) if len(set(data[16384*i:16384*(i+1)]))==1]
    info=dict(rom_hash=hashlib.sha256(data).hexdigest(),uniform_banks=uniform,
              blocks=directory_bytes//2,unique_masks=len(masks),directory_bytes=directory_bytes,
              mask_bytes=16*len(masks),mask_offset=directory_bytes,total_bytes=len(result),
              banks_if_contiguous=(len(result)+16383)//16384,cell_counts=totals,missions=directories,
              table_hash=hashlib.sha256(result).hexdigest())
    args.output.write_bytes(result)
    args.output.with_suffix('.json').write_text(json.dumps(info,indent=2)+'\n')
    print(directory_bytes,16*len(masks),len(result),totals)


if __name__=='__main__':
    a=ArgumentParser(description=__doc__)
    a.add_argument('--rom',type=Path,required=True)
    a.add_argument('--wad',type=Path,required=True)
    a.add_argument('--output',type=Path,required=True)
    pack(a.parse_args())
