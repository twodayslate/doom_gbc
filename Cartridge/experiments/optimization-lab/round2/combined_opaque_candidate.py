"""Compose a fused native opaque-column experiment on frozen v50."""
from pathlib import Path
ROOT=Path(__file__).resolve().parents[3];LAB=Path(__file__).parent
s=(ROOT/'build/optimization-lab/round2/combined-no-reciprocal/source.c').read_text()
anchor='static uint8_t paint_segment(void) {'
s=s.replace(anchor,(LAB/'opaque_native.inc').read_text()+'\n'+anchor)
loop='    for (S->col=(uint8_t)S->start;S->col<(uint8_t)S->end;++S->col) {'
setup='''    if (S->opaque) {
        int16_t relative=(int16_t)SECT[SEG->near].floor-G.view_floor;
        if (relative< -32) relative=-32;
        if (relative>31) relative=31;
        S->dy=(int16_t)(source_floor_rows+(uint16_t)(relative+32)*32u);
    }
'''
s=s.replace(loop,setup+loop)
old='''        solid(S->lo,minimum(S->hi,S->nc),0);
        floor_span(maximum(S->lo,S->nf),S->hi,SEG->near);
        if (S->opaque) {
            S->shade=5u-SEG->axis;
            if (S->depth>=288u) --S->shade;
            solid(maximum(S->lo,S->nc),minimum(S->hi,S->nf),S->shade);
            S->top[S->col]=S->hi;
        } else {'''
new='''        if (S->opaque) {
            source_paint_opaque();
            S->top[S->col]=S->hi;
        } else {
            solid(S->lo,minimum(S->hi,S->nc),0);
            floor_span(maximum(S->lo,S->nf),S->hi,SEG->near);'''
assert old in s;s=s.replace(old,new)
out=ROOT/'build/optimization-lab/round2/combined-opaque';out.mkdir(parents=True,exist_ok=True)
(out/'source.c').write_text(s);print(out/'source.c')
