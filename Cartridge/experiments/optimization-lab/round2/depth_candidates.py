"""Generate source-local and live-row-hoisted full renderer candidates.
No production edits. Requires successful depth_bands.py kernel proof first.
"""
from pathlib import Path
import hashlib,json
ROOT=Path(__file__).resolve().parents[3]
OUT=ROOT/'build/optimization-lab/round2/depth-bands'
src=(ROOT/'plugins/phobos/engine/src/states/source_bsp.c').read_text()
trees=(OUT/'tree.inc').read_text()
old='''static uint8_t band_row(uint8_t sector,uint16_t depth) {
    return geometry_source_band(sector,depth);
}'''
assert old in src
common='#include "source_projection.inc"\n'+trees
local='''static uint8_t band_row(uint8_t sector,uint16_t depth_plane) {
    uint8_t ceiling=depth_plane>>15;
    uint16_t depth=depth_plane&32767u;
    int16_t relative=(ceiling ? SECT[sector].ceil : SECT[sector].floor)-G.view_floor;
    if (!depth) depth=1;
    if (relative>=-32 && relative<=31) {
        const int16_t *row=source_band_thresholds+(uint16_t)(relative+32)*14u;
        return relative<=5 ? depth_tree_positive(row,depth) : depth_tree_negative(row,depth);
    }
    return geometry_source_band(sector,depth_plane);
}'''
a=src.replace(old,common+local)
(OUT/'local-source.c').write_text(a)
hoist='''/* A bank-window row pointer has bit14 set. Its bit15 selects the
   below-eye positive-half search. Nonpointers retain the original sector
   and ceiling in bits0..8, for exact out-of-range live-height fallback. */
static uint16_t band_key(uint8_t sector,uint8_t ceiling) {
    int16_t relative=(ceiling ? SECT[sector].ceil : SECT[sector].floor)-G.view_floor;
    if (relative>=-32 && relative<=31) {
        uint16_t key=(uint16_t)(source_band_thresholds+(uint16_t)(relative+32)*14u);
        return relative<=5 ? key|32768u : key;
    }
    return (uint16_t)sector|((uint16_t)ceiling<<8);
}
static uint8_t band_row(uint16_t key,uint16_t depth) {
    if (!(key&16384u)) return geometry_source_band((uint8_t)key,depth|((key&256u)<<7));
    if (!depth) depth=1;
    const int16_t *row=(const int16_t *)(key&32767u);
    return key&32768u ? depth_tree_positive(row,depth) : depth_tree_negative(row,depth);
}'''
b=src.replace(old,common+hoist)
b=b.replace('uint8_t opaque,sky,same_planes;','uint8_t opaque,sky,same_planes;\n    uint16_t band_nc,band_nf,band_fc,band_ff;')
anchor='''    for (S->col=(uint8_t)S->start;S->col<(uint8_t)S->end;++S->col) {'''
setup='''    S->band_nc=band_key(S->sky ? SEG->far : SEG->near,1);
    S->band_nf=band_key(SEG->near,0);
    if (!S->opaque) {
        if (!S->sky && !(S->same_planes&1u)) S->band_fc=band_key(SEG->far,1);
        if (!(S->same_planes&2u)) S->band_ff=band_key(SEG->far,0);
    }
'''
assert anchor in b;b=b.replace(anchor,setup+anchor)
b=b.replace('band_row(S->sky ? SEG->far : SEG->near,source_depth()|32768u)','band_row(S->band_nc,source_depth())').replace('band_row(SEG->near,S->depth)','band_row(S->band_nf,S->depth)').replace('band_row(SEG->far,S->depth|32768u)','band_row(S->band_fc,S->depth)').replace('band_row(SEG->far,S->depth)','band_row(S->band_ff,S->depth)')
(OUT/'hoisted-source.c').write_text(b)
report=dict(base_source_sha256=hashlib.sha256(src.encode()).hexdigest(),candidates={n:hashlib.sha256(v.encode()).hexdigest()for n,v in [('local-source.c',a),('hoisted-source.c',b)]},note='Local full renderer candidates only. Unrolled tree kernel is proved; full native draw/LCD/canary/stack testing is still required. Row keys are computed from LIVE per-segment heights/view_floor, not initial map heights. Out-of-range relatives call existing exact fallback. SourceState append preserves established depth offsetA4C2.')
(OUT/'candidates.json').write_text(json.dumps(report,indent=2)+'\n')
print(json.dumps(report,indent=2))
# Third alternative makes source-local row dispatch a tiny tail-call helper.
# GBDK ABI uint16 key=DE, uint16 depth=BC; no SRAM scratch or extra stack.
old_dispatch='''static uint8_t band_row(uint16_t key,uint16_t depth) {
    if (!(key&16384u)) return geometry_source_band((uint8_t)key,depth|((key&256u)<<7));
    if (!depth) depth=1;
    const int16_t *row=(const int16_t *)(key&32767u);
    return key&32768u ? depth_tree_positive(row,depth) : depth_tree_negative(row,depth);
}'''
new_dispatch='''static uint8_t band_fallback(uint16_t key,uint16_t depth) {
    return geometry_source_band((uint8_t)key,depth|((key&256u)<<7));
}
static uint8_t band_row(uint16_t key,uint16_t depth) NAKED {
    key;depth;
    __asm
        bit 6,d
        jp z,_band_fallback
        ld a,c
        or b
        jr nz,61200$
        inc bc
61200$:
        bit 7,d
        res 7,d
        jp nz,_depth_tree_positive
        jp _depth_tree_negative
    __endasm;
}'''
assert old_dispatch in b
c=b.replace(old_dispatch,new_dispatch)
(OUT/'hoisted-tail-source.c').write_text(c)
report['candidates']['hoisted-tail-source.c']=hashlib.sha256(c.encode()).hexdigest()
(OUT/'candidates.json').write_text(json.dumps(report,indent=2)+'\n')
