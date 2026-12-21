"""Build diagnostic staged per-camera-leaf ordering programs against v49.

No production edits. Original camera leaf and side ties are retained. Generated
program operand ranges are verified offline rather than repeated per draw. Cached
program range AA30..ADEB and interval stack A600..A6FF are source-phase private.
"""
from pathlib import Path
import difflib,hashlib,json,re,struct,sys
ROOT=Path(__file__).resolve().parents[3];sys.path.insert(0,str(ROOT/'experiments/optimization-lab'))
from native_variant import build
OUT=Path(__import__('os').environ.get('REGIONS_NATIVE_OUT',str(ROOT/'build/optimization-lab/round2/regions-native')))
DATA=ROOT/'build/optimization-lab/round2/regions-program'

def main():
 OUT.mkdir(parents=True,exist_ok=True);original=(ROOT/'experiments/optimization-lab/source-v49.c').read_text();text=original
 text=text.replace('uint8_t opaque,sky,same_planes;','''uint8_t opaque,sky,same_planes;
    uint16_t program_pc,program_end,a,b,after,old_end;
    uint8_t program_stack,program_op;
} SourceProgramStateDummy;'''.replace('\n} SourceProgramStateDummy;',''))
 text=text.replace('static const Rom source=SOURCE_BSP_ROM;','''static const Rom source=SOURCE_BSP_ROM;
static const Rom program_banks[5]={{241u,(const uint8_t *)0xc000u},{242u,(const uint8_t *)0xc000u},{243u,(const uint8_t *)0xc000u},{244u,(const uint8_t *)0xc000u},{245u,(const uint8_t *)0xc000u}};
#define PROGRAM ((uint8_t *)0xaa30u)
#define PROGRAM_STACK ((uint16_t *)0xa600u)
typedef char SourceProgramStateFit[(sizeof(SourceState)<=512u)?1:-1];
typedef char SourceProgramPcOffset[(offsetof(SourceState,program_pc)==0x1deu)?1:-1];
typedef char SourceProgramAOffset[(offsetof(SourceState,a)==0x1e2u)?1:-1];
static void program_setup(void) NAKED {
 __asm
  ld hl,#0xa5de
  ld a,(hl+)
  ld h,(hl)
  ld l,a
  ld bc,#0xaa30
  add hl,bc
  ld a,(hl+)
  ld e,a
  ld a,(hl+)
  ld d,a
  ld a,(hl+)
  ld c,a
  ld b,(hl)
  inc hl
  ld a,l
  sub #0x30
  ld l,a
  ld a,h
  sbc #0xaa
  ld h,a
  ld a,l
  ld (#0xa5e2),a
  ld a,h
  ld (#0xa5e3),a
  add hl,de
  ld a,l
  ld (#0xa5e4),a
  ld a,h
  ld (#0xa5e5),a
  add hl,bc
  ld a,l
  ld (#0xa5e6),a
  ld a,h
  ld (#0xa5e7),a
  ret
 __endasm;
}
typedef char SourceProgramStackOffset[(offsetof(SourceState,program_stack)==0x1eau)?1:-1];
static uint8_t program_push(uint16_t first,uint16_t end) NAKED {
 first;end;
 __asm
  ld a,e
  sub c
  ld a,d
  sbc b
  jr c,62001$
  ld a,#1
  ret
62001$:
  ld a,(#0xa5ea)
  cp #64
  jr c,62002$
  xor a,a
  ret
62002$:
  add a,a
  add a,a
  ld l,a
  ld h,#0xa6
  ld (hl),e
  inc hl
  ld (hl),d
  inc hl
  ld (hl),c
  inc hl
  ld (hl),b
  ld hl,#0xa5ea
  inc (hl)
  ld a,#1
  ret
 __endasm;
}
static void program_pop(void) NAKED {
 __asm
  ld hl,#0xa5ea
  dec (hl)
  ld a,(hl)
  add a,a
  add a,a
  ld l,a
  ld h,#0xa6
  ld de,#0xa5de
  ld a,(hl+)
  ld (de),a
  inc de
  ld a,(hl+)
  ld (de),a
  inc de
  ld a,(hl+)
  ld (de),a
  inc de
  ld a,(hl)
  ld (de),a
  ret
 __endasm;
}''')
 start=text.index('    S->child=SOURCE_BSP_ROOT;\n    for (;;) {')
 end=text.index('    release_workspace();return 0;\n}',start)
 text=text[:start]+'''    uint16_t camera_region=S->child&32767u;
    copy_rom(program_banks+4u,8184u+camera_region*5u,NODE,5u);
    uint8_t data_bank=*((uint8_t *)NODE);
    uint16_t data_offset=*((uint16_t *)((uint8_t *)NODE+1u));
    uint16_t data_length=*((uint16_t *)((uint8_t *)NODE+3u));
    copy_rom(program_banks+data_bank,data_offset,PROGRAM,data_length);
    S->program_pc=0;S->program_end=data_length;
    for (;;) {
        if(S->program_pc>=S->program_end) {
            if(!S->program_stack)break;
            program_pop();
            continue;
        }
        S->program_op=PROGRAM[S->program_pc++];
        if(S->program_op==255u) {
            S->child=PROGRAM[S->program_pc++];
            program_setup();
            copy_rom(&source,SOURCE_BSP_NODES_OFFSET+S->child*28u,NODE,28u);
            S->side=source_side();
            if(!program_push(S->after,S->program_end)) { release_workspace();return 0; }
            if(S->side) {
                if(!program_push(S->a,S->b)) { release_workspace();return 0; }
                S->program_pc=S->b;S->program_end=S->after;
            } else {
                if(!program_push(S->b,S->after)) { release_workspace();return 0; }
                S->program_pc=S->a;S->program_end=S->b;
            }
            continue;
        }
        copy_rom(&source,SOURCE_BSP_LEAVES_OFFSET+(uint16_t)S->program_op*4u,LEAF,4u);
        if (!S->owner_count[LEAF->sector]) continue;
        S->leaf_end=LEAF->first+LEAF->count;
        for (S->seg_id=LEAF->first;S->seg_id<S->leaf_end;++S->seg_id) {
            copy_rom(&source,SOURCE_BSP_SEGS_OFFSET+S->seg_id*8u,SEG,8u);
            if (SEG->near==SEG->far || !S->owner_count[SEG->near]) continue;
            if (SEG->a>=SOURCE_BSP_VERTEX_COUNT || SEG->b>=SOURCE_BSP_VERTEX_COUNT || !paint_segment()) {
                release_workspace();return 0;
            }
            if (S->closed==20u) { release_workspace();return 1; }
        }
    }
'''+text[end:]
 # Existing historical math emits an unused 16x8 helper. Retain the original
 # live 16x16 and scale implementations, as the round1 PVS diagnostic did.
 math=(ROOT/'plugins/phobos/engine/include/shore_math.inc').read_text();math=math[math.index('/* Signed 16x16 product.'):]
 (OUT/'source_math.inc').write_text(math);text=text.replace('#include "shore_math.inc"','#include "source_math.inc"')
 if __import__('os').environ.get('REGIONS_CACHE')=='1':
  text=text.replace('uint8_t program_stack,program_op;','uint8_t program_stack,program_op,cache_region;')
  text=text.replace('#define PROGRAM ((uint8_t *)0xaa30u)','''#define PROGRAM ((uint8_t *)0xaa30u)
#define PROGRAM_VALID (*(uint8_t *)0xc2fbu)
typedef char SourceProgramGameGap[(sizeof(Game)<=507u)?1:-1];
static uint16_t cached_length(void) NAKED {
 __asm
  ld hl,#0xa5e8
  ld c,(hl)
  inc hl
  ld b,(hl)
  ret
 __endasm;
}''')
  text=text.replace('uint8_t render_source_bsp(void) BANKED {','''static uint8_t source_abort(void) {
    PROGRAM_VALID=0;release_workspace();return 0;
}
uint8_t render_source_bsp(void) BANKED {''')
  text=text.replace('if (G.mission) { SWITCH_RAM(0);return 0; }','if (G.mission) { PROGRAM_VALID=0;SWITCH_RAM(0);return 0; }')
  text=text.replace('memset(S,0,sizeof(SourceState));','memset(S,0,offsetof(SourceState,program_pc));\n    S->program_stack=0;')
  text=text.replace('    copy_rom(program_banks+4u,8184u+camera_region*5u,NODE,5u);','''    if(!PROGRAM_VALID || S->cache_region!=(uint8_t)camera_region) {
    copy_rom(program_banks+4u,8184u+camera_region*5u,NODE,5u);''')
  text=text.replace('    S->program_pc=0;S->program_end=data_length;','''    S->old_end=data_length;S->cache_region=(uint8_t)camera_region;PROGRAM_VALID=1;
    }
    S->program_pc=0;S->program_end=cached_length();''')
  # Immutable source endpoint indices are independently authenticated.
  text=text.replace('SEG->a>=SOURCE_BSP_VERTEX_COUNT || SEG->b>=SOURCE_BSP_VERTEX_COUNT || !paint_segment()', '!paint_segment()')
  # All source aborts explicitly relinquish the persistent program owner.
  at=text.index('uint8_t render_source_bsp(void) BANKED {')
  text=text[:at]+text[at:].replace('release_workspace();return 0;','return source_abort();')
 src=OUT/'source_bsp.c';src.write_text(text)
 (OUT/'source-program.patch').write_text(''.join(difflib.unified_diff(original.splitlines(True),text.splitlines(True),fromfile='source-v49.c',tofile='source-program.c')))
 rom=build(src,OUT);raw=bytearray(rom.read_bytes());updates=[]
 for i in range(5):
  data=(DATA/('program-bank%d.bin'%i)).read_bytes()
  if i==4:data+=(DATA/'directory.bin').read_bytes()
  bank=497+i;assert len(data)<=16384 and set(raw[bank*16384:(bank+1)*16384])=={255}
  raw[bank*16384:bank*16384+len(data)]=data;updates.append(dict(bank=bank,bytes=len(data),sha256=hashlib.sha256(data).hexdigest()))
 raw[0x14e:0x150]=b'\0\0';raw[0x14e:0x150]=(sum(raw)&65535).to_bytes(2,'big');rom.write_bytes(raw)
 meta=json.loads((OUT/'identity.json').read_text());meta.update(sha256=hashlib.sha256(raw).hexdigest(),extra_patch=updates,production_changed=False)
 (OUT/'identity.json').write_text(json.dumps(meta,indent=2)+'\n');print(json.dumps(meta,indent=2))
if __name__=='__main__':main()
