"""Generate exact physical height-edge DDA renderer from frozen v52.

No production edits. Terminal legacy depth/shade remain exact, but band edges
classify physical band centers rather than round depth then round pixels.
"""
from pathlib import Path
import argparse,hashlib,json
ROOT=Path(__file__).resolve().parents[3]
p=argparse.ArgumentParser();p.add_argument('--helper',type=Path,default=Path(__file__).with_name('edge_native.inc'));p.add_argument('--out',type=Path,default=ROOT/'build/optimization-lab/round3/edge-renderer');args=p.parse_args()
OUT=args.out
BASE=ROOT/'build/optimization-lab/round2/retained-v52/source_bsp.c'
source=BASE.read_text()
start=source.index('#include "source_projection.inc"')
end=source.index('static void source_fill',start)
helper=args.helper.read_text()
source=source[:start]+helper+'''
static void edge_height(SourceEdge *edge,uint8_t sector,uint8_t ceiling) {
 int16_t relative=(ceiling ? SECT[sector].ceil : SECT[sector].floor)-G.view_floor;
 edge_prepare(edge,41-relative*8);
}
'''+source[end:]
valid='''/* Same legacy rejection domain without computing a quotient.
   q>32767 iff (N>>15)>=normalizedD for positive N,D. */
static uint8_t source_ray_valid(void) NAKED {
 __asm
  ld hl,#0xa4d4
  ld a,(hl+)
  ld c,a
  ld a,(hl+)
  ld b,a
  ld a,(hl+)
  ld e,a
  ld a,(hl)
  ld d,a
  bit 7,d
  jr nz,62490$
  ld a,(#0xa475)
  or a
  jr z,62420$
  ld h,a
62410$:
  srl d
  rr e
  rr b
  rr c
  dec h
  jr nz,62410$
62420$:
  ld a,c
  or b
  or e
  or d
  jr z,62490$
  ld a,d
  or e
  jr nz,62480$
  ld a,(#0xa4d1)
  rlca
  ld a,(#0xa4d2)
  rla
  ld e,a
  ld a,(#0xa4d3)
  rla
  ld d,a
  ld a,e
  sub c
  ld a,d
  sbc b
  jr nc,62490$
62480$:
  ld a,#1
  ret
62490$:
  xor a
  ret
 __endasm;
}
'''
marker='/* Paint an opaque source column in one pass.'
assert source.count(marker)==1
source=source.replace(marker,valid+marker)
old='''    S->band_nc=band_key(S->sky ? SEG->far : SEG->near,1);
    S->band_nf=band_key(SEG->near,0);
    if (!S->opaque) {
        if (!S->sky && !(S->same_planes&1u)) S->band_fc=band_key(SEG->far,1);
        if (!(S->same_planes&2u)) S->band_ff=band_key(SEG->far,0);
    }
'''
new='''    edge_basis();
    edge_height(EDGES,S->sky ? SEG->far : SEG->near,1);
    edge_height(EDGES+1,SEG->near,0);
    if (!S->opaque) {
        if (!S->sky && !(S->same_planes&1u)) edge_height(EDGES+2,SEG->far,1);
        if (!(S->same_planes&2u)) edge_height(EDGES+3,SEG->far,0);
    }
'''
assert source.count(old)==1;source=source.replace(old,new)
old='''        source_advance_ray();
        if (S->top[S->col]>=S->bottom[S->col] || S->owner[S->col]!=SEG->near) continue;
        S->depth=source_ray_depth();
        if (!source_depth()) return 0;
        S->nc=band_row(S->band_nc,source_depth());
        S->nf=band_row(S->band_nf,S->depth);
'''
new='''        source_advance_ray();
        if (S->col!=(uint8_t)S->start) {
            edge_advance(EDGES);edge_advance(EDGES+1);
            if (!S->opaque) {
                if (!S->sky && !(S->same_planes&1u)) edge_advance(EDGES+2);
                if (!(S->same_planes&2u)) edge_advance(EDGES+3);
            }
        }
        if (S->top[S->col]>=S->bottom[S->col] || S->owner[S->col]!=SEG->near) continue;
        if (S->opaque) {
            S->depth=source_ray_depth();
            if (!source_depth()) return 0;
        } else if (!source_ray_valid()) return 0;
        S->nc=EDGES[0].band;
        S->nf=EDGES[1].band;
'''
assert source.count(old)==1;source=source.replace(old,new)
source=source.replace('band_row(S->band_fc,S->depth)','EDGES[2].band').replace('band_row(S->band_ff,S->depth)','EDGES[3].band')
old='''        if (S->top[S->col]>=S->bottom[S->col]) {
            ++S->closed;'''
new='''        if (S->top[S->col]>=S->bottom[S->col]) {
            if (!S->opaque) {
                S->depth=source_ray_depth();
                if (!source_depth()) return 0;
            }
            ++S->closed;'''
assert source.count(old)==1;source=source.replace(old,new)
# Avoid preparing four edges for a projected span without any live owner.
# This clip changes no ray ownership and preserves shared endpoint projection.
old='''    S->end=S->end>=157 ? 20 : (S->end+3)/8;
    S->denominator='''
new='''    S->end=S->end>=157 ? 20 : (S->end+3)/8;
    while (S->start<S->end && (S->top[S->start]>=S->bottom[S->start] || S->owner[S->start]!=SEG->near)) ++S->start;
    if (S->start>=S->end) return 1;
    while (S->end>S->start && (S->top[S->end-1]>=S->bottom[S->end-1] || S->owner[S->end-1]!=SEG->near)) --S->end;
    S->denominator='''
assert source.count(old)==1;source=source.replace(old,new)
assert not any(x in source for x in['source_projection.inc','band_row(','band_key('])
OUT.mkdir(parents=True,exist_ok=True)
(OUT/'source.c').write_text(source)
report=dict(method=__doc__,baseline_source_sha256=hashlib.sha256(BASE.read_bytes()).hexdigest(),source_sha256=hashlib.sha256(source.encode()).hexdigest(),helper_sha256=hashlib.sha256(helper.encode()).hexdigest(),state='SourceState stays byte-identical; source-phase-only A700..A7AF contains exact48bit basis, edges and setup scratch. No production edits.',fidelity='Shared original vertices/near clipping, live heights, traversal/ownership and all closed-column legacy depths/shades retained. Edge positions intentionally use exact physical band centers rather than rounded-depth/rounded-pixel baseline.',required=['native helper/SP/memory proof','nine native full views and per-phase costs','strict original-WAD physical oracle','doors/stairs boundary/original-PC comparisons','actual input only if promising'])
(OUT/'candidate.json').write_text(json.dumps(report,indent=2)+'\n');print(json.dumps(report,indent=2))
