"""Delay optional certified culling until real traversal work crosses a bound."""
from pathlib import Path
import argparse,hashlib,json,sys
ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(Path(__file__).parent));from native_variant import build

def main():
 p=argparse.ArgumentParser();p.add_argument('--threshold',type=int,default=32);p.add_argument('--combined',action='store_true');a=p.parse_args();assert 1<=a.threshold<=255
 out=ROOT/'build/optimization-lab'/('native-adaptive'+str(a.threshold)+('-both'if a.combined else''));out.mkdir(parents=True,exist_ok=True)
 text=(ROOT/'build/optimization-lab/native-cached-masks/source_bsp.c').read_text()
 text=text.replace('uint8_t opaque,sky,same_planes;','uint8_t opaque,sky,same_planes;\n    uint8_t nodes_seen,mask_ready;')
 text=text.replace('static void source_active(uint8_t sector,uint8_t active);\n','')
 start=text.index('static void source_active(uint8_t sector,uint8_t active) {');end=text.index('/* Exact offline descendant masks:',start)
 text=text[:start]+text[end:]
 text=text.replace('''        if (!S->owner_count[SEG->near]) source_active(SEG->near,0);''','')
 text=text.replace('''            if (S->owner_count[SEG->far]==1u) source_active(SEG->far,1);''','')
 text=text.replace('''    source_active(LEAF->sector,1);''','')
 text=text.replace('    copy_rom(&source,15296u,(void *)0xaa30u,1004u);\n','')
 start=text.index('static uint8_t source_has_owner(void) {');end=text.index('\n}\nstatic void release_workspace',start)+2
 text=text[:start]+'''static const uint8_t mask_bits[8]={1u,2u,4u,8u,16u,32u,64u,128u};
static uint8_t source_has_owner(void) {
    uint16_t offset=((uint16_t *)0xaa30u)[S->child];
    uint8_t *packet=(uint8_t *)(offset+0x6e70u);
    uint8_t head=*packet++;
    uint8_t first=head&15u;
    uint8_t end=first+(head>>4)+1u;
    for (uint8_t c=0;c<20u;++c) {
        if (S->top[c]<S->bottom[c]) {
            uint8_t owner=S->owner[c];
            uint8_t byte=owner>>3;
            if (byte>=first && byte<end && (packet[byte-first]&mask_bits[owner&7u])) return 1;
        }
    }
    return 0;
}'''+text[end:]
 text=text.replace('''            if (!source_has_owner()) goto next_leaf;''',f'''            if (S->nodes_seen<{a.threshold}u) ++S->nodes_seen;
            else {{
                if (!S->mask_ready) {{
                    copy_rom(&source,15296u,(void *)0xaa30u,1004u);
                    S->mask_ready=1u;
                }}
                if (!source_has_owner()) goto next_leaf;
            }}''')
 if a.combined:
  text=text.replace('uint8_t opaque,sky,same_planes;','uint8_t opaque,sky,same_planes;\n    uint8_t pvs[92];')
  text=text.replace('static const Rom source=SOURCE_BSP_ROM;','''static const Rom source=SOURCE_BSP_ROM;
static const Rom pvs_a={241u,(const uint8_t *)0xc000u};
static const Rom pvs_b={242u,(const uint8_t *)0xc000u};
static const uint8_t pvs_bits[8]={1u,2u,4u,8u,16u,32u,64u,128u};''')
  text=text.replace('    memset(S->owner,LEAF->sector,20u);','''    uint16_t region=S->child&32767u;
    if (region<178u) copy_rom(&pvs_a,region*92u,S->pvs,92u);
    else copy_rom(&pvs_b,(region-178u)*92u,S->pvs,92u);
    memset(S->owner,LEAF->sector,20u);''')
  text=text.replace('            copy_rom(&source,SOURCE_BSP_SEGS_OFFSET+S->seg_id*8u,SEG,8u);','''            if (S->mask_ready && !(S->pvs[S->seg_id>>3]&pvs_bits[S->seg_id&7u])) continue;
            copy_rom(&source,SOURCE_BSP_SEGS_OFFSET+S->seg_id*8u,SEG,8u);''')
 (out/'source_math.inc').write_text((ROOT/'build/optimization-lab/native-masks/source_math.inc').read_text());src=out/'source_bsp.c';src.write_text(text);rom=build(src,out);raw=bytearray(rom.read_bytes());blob=(ROOT/'build/optimization-lab/visibility/source-with-masks.bin').read_bytes();assert raw[462*16384:462*16384+15296]==blob[:15296];raw[462*16384:462*16384+len(blob)]=blob
 if a.combined:
  pvs=(ROOT/'build/optimization-lab/visibility/region-pvs.bin').read_bytes()
  for bank,data in [(497,pvs[:178*92]),(498,pvs[178*92:])]:
   assert set(raw[bank*16384:(bank+1)*16384])=={255};raw[bank*16384:bank*16384+len(data)]=data
 raw[0x14e:0x150]=b'\0\0';raw[0x14e:0x150]=(sum(raw)&65535).to_bytes(2,'big');rom.write_bytes(raw);meta=json.loads((out/'identity.json').read_text());meta.update(sha256=hashlib.sha256(raw).hexdigest(),threshold_nodes=a.threshold,mask_workspace=dict(bank=3,start=0xaa30,end_exclusive=0xae1c,bytes=1004),combined_pvs=a.combined,production_changed=False);(out/'identity.json').write_text(json.dumps(meta,indent=2)+'\n');print(json.dumps(meta,indent=2))
if __name__=='__main__':main()
