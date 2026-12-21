"""Native whole-region PVS diagnostic, all two-sided portals treated open."""
from pathlib import Path
import hashlib,json,sys,difflib
ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(Path(__file__).parent));from native_variant import build
OUT=ROOT/'build/optimization-lab/native-pvs'

def main():
    OUT.mkdir(parents=True,exist_ok=True)
    original=(ROOT/'experiments/optimization-lab/source-v49.c').read_text()
    text=original.replace('uint8_t opaque,sky,same_planes;','uint8_t opaque,sky,same_planes;\n    uint8_t pvs[92];')
    text=text.replace('static const Rom source=SOURCE_BSP_ROM;','''static const Rom source=SOURCE_BSP_ROM;
static const Rom pvs_a={241u,(const uint8_t *)0xc000u};
static const Rom pvs_b={242u,(const uint8_t *)0xc000u};
static const uint8_t pvs_bits[8]={1u,2u,4u,8u,16u,32u,64u,128u};''')
    needle='''    memset(S->owner,LEAF->sector,20u);''';assert needle in text
    text=text.replace(needle,'''    uint16_t region=S->child&32767u;
    if (region<178u) copy_rom(&pvs_a,region*92u,S->pvs,92u);
    else copy_rom(&pvs_b,(region-178u)*92u,S->pvs,92u);
    memset(S->owner,LEAF->sector,20u);''')
    needle='''            copy_rom(&source,SOURCE_BSP_SEGS_OFFSET+S->seg_id*8u,SEG,8u);''';assert needle in text
    text=text.replace(needle,'''            if (!(S->pvs[S->seg_id>>3]&pvs_bits[S->seg_id&7u])) continue;
            copy_rom(&source,SOURCE_BSP_SEGS_OFFSET+S->seg_id*8u,SEG,8u);''')
    math=(ROOT/'plugins/phobos/engine/include/shore_math.inc').read_text();math=math[math.index('/* Signed 16x16 product.'):]
    (OUT/'source_math.inc').write_text(math);text=text.replace('#include "shore_math.inc"','#include "source_math.inc"')
    src=OUT/'source_bsp.c';src.write_text(text)
    (OUT/'source-pvs.patch').write_text(''.join(difflib.unified_diff(original.splitlines(True),text.splitlines(True),fromfile='source_bsp.c',tofile='source_bsp-pvs.c')))
    rom=build(src,OUT);raw=bytearray(rom.read_bytes());pvs=(ROOT/'build/optimization-lab/visibility/region-pvs.bin').read_bytes();assert len(pvs)==237*92
    updates=[]
    for bank,data in [(497,pvs[:178*92]),(498,pvs[178*92:])]:
        assert set(raw[bank*16384:(bank+1)*16384])=={255},bank
        raw[bank*16384:bank*16384+len(data)]=data;updates.append(dict(bank=bank,bytes=len(data),sha256=hashlib.sha256(data).hexdigest()))
    raw[0x14e:0x150]=b'\0\0';raw[0x14e:0x150]=(sum(raw)&65535).to_bytes(2,'big');rom.write_bytes(raw)
    meta=json.loads((OUT/'identity.json').read_text());meta.update(sha256=hashlib.sha256(raw).hexdigest(),extra_patch=updates,production_changed=False)
    (OUT/'identity.json').write_text(json.dumps(meta,indent=2)+'\n');print(json.dumps(meta,indent=2))
if __name__=='__main__':main()
