"""Generate per-draw axis reciprocal row cache diagnostics; no production edits.

Frozen official mixed-math source and table remain the reference. Four 60-byte
coefficient rows occupy source-phase SRAM3 A700..A7EF and are filled before any
ray. The per-ray native adapter reads three bytes without a ROM bank switch.
"""
from pathlib import Path
import hashlib,json

ROOT=Path(__file__).resolve().parents[3]
OUT=ROOT/'build/optimization-lab/round2/reciprocal-cached-compact'
BASE=ROOT/'build/optimization-lab/round2/combined-math/source.c'
source=BASE.read_text()
start=source.index('static uint16_t source_axis_depth(void) {')
end=source.index('/* Generic source ray arithmetic.',start)
helper='''/* Per-draw cache: normal0 yaw+128, normal1 yaw+192,
   normal2 yaw+64, normal3 yaw; four 20-column rows, three bytes each. */
typedef char SourceAxisCacheFit[(sizeof(SourceState)<=0x300u)?1:-1];
typedef char SourceAxisCacheOffsets[(offsetof(SourceState,col)==0x74u &&
 offsetof(SourceState,plane)==0xc4u &&
 offsetof(SourceState,denominator)==0xd4u)?1:-1];
static void source_stage_axis_rows(void) NAKED {
 __asm
  ld a,(#0xc197)
  add a,#128
  ld (#0xaf27),a
  xor a
  ld (#0xaf28),a
58501$:
  ld a,(#0xaf27)
  ld c,a
  ld b,#0
  ld h,b
  ld l,c
  add hl,hl
  add hl,bc
  add hl,hl
  add hl,bc
  add hl,hl
  add hl,bc
  add hl,hl
  add hl,hl
  ld b,h
  ld c,l
  ld de,#60
  push de
  ld a,(#0xaf28)
  ; Row index*60 fits one byte. 64n-4n, modulo256.
  add a,a
  add a,a
  ld e,a
  add a,a
  add a,a
  add a,a
  add a,a
  sub e
  ld e,a
  ld d,#0xa7
  push de
  ld de,#_source_axis_coefficients
  call _copy_rom
  ld hl,#0xaf28
  inc (hl)
  ld a,(hl)
  cp #4
  ret z
  ; Phase delta after rows0,1,2 is64,128,192.
  rrca
  rrca
  ld hl,#0xaf27
  add (hl)
  ld (hl),a
  jr 58501$
 __endasm;
}
static uint16_t source_axis_depth(void) NAKED {
 __asm
  ; Exactly the C guards on reachable positive project_segment planes.
  ld a,(#0xa428)
  cp #4
  jp nc,_source_ray_depth
  ld a,(#0xa475)
  or a
  jp nz,_source_ray_depth
  ld hl,#0xa4c6
  ld a,(hl+)
  or (hl)
  jp nz,_source_ray_depth
  ld hl,#0xa4c4
  ld a,(hl+)
  ld c,a
  ld a,(hl)
  cp #0x33
  jr c,58502$
  jp nz,_source_ray_depth
  ld a,c
  cp #0x34
  jp nc,_source_ray_depth
58502$:
  ld hl,#0xa4d6
  ld a,(hl+)
  or (hl)
  jp nz,_source_ray_depth
  ld hl,#0xa4d4
  ld a,(hl+)
  or (hl)
  jp z,_source_ray_depth
  ; normal*60 + column*3 indexes the three-byte SRAM coefficient.
  ld a,(#0xa428)
  add a,a
  add a,a
  ld c,a
  add a,a
  add a,a
  add a,a
  add a,a
  sub c
  ld b,a
  ld a,(#0xa474)
  ld c,a
  add a,a
  add a,c
  add a,b
  ld l,a
  ld h,#0xa7
  ld de,#0xaf24
  .rept 3
  ld a,(hl+)
  ld (de),a
  inc de
  .endm
  ld a,(#0xa4c4)
  ld (#0xaf20),a
  ld a,(#0xa4c5)
  ld (#0xaf21),a
  ld a,(#0xa4d4)
  ld (#0xaf22),a
  ld a,(#0xa4d5)
  ld (#0xaf23),a
  jp _source_axis_reciprocal
 __endasm;
}
'''
assert source.count('S->cs=source_sin[(uint8_t)(G.yaw+64u)];S->sn=source_sin[G.yaw];')==1
source=source[:start]+helper+source[end:]
old='''if (SEG->normal<4u && S->plane<=13107L && !S->side &&
            S->denominator>0 && S->denominator<=65535L)
            S->depth=source_axis_depth();
        else S->depth=source_ray_depth();'''
assert source.count(old)==1
source=source.replace(old,'S->depth=source_axis_depth();')
source=source.replace('S->cs=source_sin[(uint8_t)(G.yaw+64u)];S->sn=source_sin[G.yaw];','S->cs=source_sin[(uint8_t)(G.yaw+64u)];S->sn=source_sin[G.yaw];\n    source_stage_axis_rows();')
OUT.mkdir(parents=True,exist_ok=True)
(OUT/'source.c').write_text(source)
report=dict(kind=__doc__,baseline_source=str(BASE.relative_to(ROOT)),baseline_source_sha256=hashlib.sha256(BASE.read_bytes()).hexdigest(),candidate_source_sha256=hashlib.sha256(source.encode()).hexdigest(),cache_bank=3,cache_start=0xa700,cache_bytes=240,cache_end_exclusive=0xa7f0,table_sha256=hashlib.sha256((ROOT/'build/optimization-lab/round2/depth-reciprocal-lookup/axis-reciprocal.bin').read_bytes()).hexdigest(),scope='Exact original reciprocal guards and quotient; four 60-byte source rows staged once per source draw. SourceState ends before A700; canvas starts A800. No production edits.')
(OUT/'candidate.json').write_text(json.dumps(report,indent=2)+'\n')
print(json.dumps(report,indent=2))
