"""Build diagnostic mask/PVS modules; never edit production source."""
from pathlib import Path
import argparse,difflib,hashlib,json,struct,sys
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(Path(__file__).parent))
from native_variant import build


def generate(out):
    original=(ROOT/'experiments/optimization-lab/source-v49.c').read_text()
    assert 'uint8_t opaque,sky,same_planes;' in original
    text=original.replace('uint8_t opaque,sky,same_planes;', '''uint8_t opaque,sky,same_planes;
    uint8_t active[11],mask[12],mask_byte,mask_end;
    uint16_t mask_offset;''')
    helper='''static void source_active(uint8_t sector,uint8_t active) {
    uint8_t mask=1u<<(sector&7u);
    uint8_t *dst=S->active+(sector>>3);
    if (active) *dst|=mask; else *dst&=~mask;
}
/* Exact offline descendant masks: a subtree cannot activate any owner
   unless one of its source near sectors owns an open ray on entry. */
static uint8_t source_has_owner(void) {
    uint16_t offset;
    uint8_t packet[12],first,count;
    copy_rom(&source,15296u+S->child*2u,&offset,2u);
    copy_rom(&source,offset,packet,12u);
    first=packet[0]&15u;
    count=(packet[0]>>4)+1u;
    for (uint8_t i=0;i<count;++i)
        if (S->active[first+i]&packet[1u+i]) return 1;
    return 0;
}
'''
    text=text.replace('static void release_workspace(void)',helper+'static void release_workspace(void)')
    text=text.replace('static uint8_t paint_segment(void)', 'static void source_active(uint8_t sector,uint8_t active);\nstatic uint8_t paint_segment(void)')
    text=text.replace('--S->owner_count[SEG->near];','''--S->owner_count[SEG->near];
        if (!S->owner_count[SEG->near]) source_active(SEG->near,0);''')
    text=text.replace('} else ++S->owner_count[SEG->far];','''} else {
            ++S->owner_count[SEG->far];
            if (S->owner_count[SEG->far]==1u) source_active(SEG->far,1);
        }''')
    text=text.replace('S->owner_count[LEAF->sector]=20u;','''S->owner_count[LEAF->sector]=20u;
    source_active(LEAF->sector,1);''')
    needle='''if (S->child>=SOURCE_BSP_NODE_COUNT || S->stack_count>=32u) { release_workspace();return 0; }
            copy_rom'''
    assert needle in text
    text=text.replace(needle,'''if (S->child>=SOURCE_BSP_NODE_COUNT || S->stack_count>=32u) { release_workspace();return 0; }
            if (!source_has_owner()) goto next_leaf;
            copy_rom''')
    out.mkdir(parents=True,exist_ok=True)
    math=(ROOT/'plugins/phobos/engine/include/shore_math.inc').read_text()
    math=math[math.index('/* Signed 16x16 product.'): ]
    (out/'source_math.inc').write_text(math)
    text=text.replace('#include \"shore_math.inc\"','#include \"source_math.inc\"')
    src=out/'source_bsp.c';src.write_text(text)
    (out/'source-mask.patch').write_text(''.join(difflib.unified_diff(original.splitlines(True),text.splitlines(True),fromfile='source_bsp.c',tofile='source_bsp-mask.c')))
    return src

def main():
    p=argparse.ArgumentParser();p.add_argument('--out',type=Path,default=ROOT/'build/optimization-lab/native-masks');a=p.parse_args()
    out=a.out.resolve();src=generate(out);rom=build(src,out)
    base=rom.read_bytes();raw=bytearray(base);bank=462;blob=(ROOT/'build/optimization-lab/visibility/source-with-masks.bin').read_bytes()
    old=(ROOT/'build/optimization-lab/visibility/report.json');report=json.loads(old.read_text())
    assert hashlib.sha256(raw[bank*16384:bank*16384+15296]).hexdigest()==report['masks']['source_blob_sha256']
    raw[bank*16384:bank*16384+len(blob)]=blob
    raw[0x14e:0x150]=b'\0\0';raw[0x14e:0x150]=(sum(raw)&65535).to_bytes(2,'big')
    rom.write_bytes(raw);meta=json.loads((out/'identity.json').read_text());meta.update(sha256=hashlib.sha256(raw).hexdigest(),extra_patch=dict(bank=bank,offset=15296,bytes=len(blob)-15296,payload_sha256=report['masks']['payload_sha256']),production_changed=False)
    (out/'identity.json').write_text(json.dumps(meta,indent=2)+'\n');print(json.dumps(meta,indent=2))
if __name__=='__main__':main()
