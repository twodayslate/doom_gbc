"""Generate separate conservative FOV-culling and dead-code experiments.
No production source/data edits; diagnostic module linker enforces bounds.
"""
from pathlib import Path
import difflib,re,subprocess,sys
ROOT=Path(__file__).resolve().parents[3];LAB=ROOT/'experiments/optimization-lab/compiled-geometry';sys.path.insert(0,str(ROOT/'experiments/optimization-lab'));from native_variant import build
s=(ROOT/'experiments/optimization-lab/source-v49.c').read_text();math=(ROOT/'plugins/phobos/engine/include/shore_math.inc').read_text();i=math.index('static int32_t shore_multiply(');j=math.index('static int32_t shore_multiply16(');math=math[:i]+math[j:]
s=s.replace('#include "shore_math.inc"',math)
body='''static uint8_t source_bbox_visible(uint8_t side) {
    const uint16_t *box=NODE->bounds[side];
    int16_t cx=S->cs-S->sn,cy=S->sn+S->cs;
    int16_t x=(int16_t)((cx<0 ? box[0] : box[1])-G.x);
    int16_t y=(int16_t)((cy<0 ? box[2] : box[3])-G.y);
    if (shore_multiply16(cx,x)+shore_multiply16(cy,y)<0) return 0;
    cx=S->cs+S->sn;cy=S->sn-S->cs;
    x=(int16_t)((cx<0 ? box[0] : box[1])-G.x);
    y=(int16_t)((cy<0 ? box[2] : box[3])-G.y);
    return shore_multiply16(cx,x)+shore_multiply16(cy,y)>=0;
}
'''
behind='''static uint8_t source_bbox_visible(uint8_t side) {
    const uint16_t *box=NODE->bounds[side];
    int16_t x=(int16_t)((S->cs<0 ? box[0] : box[1])-G.x);
    int16_t y=(int16_t)((S->sn<0 ? box[2] : box[3])-G.y);
    return shore_multiply16(S->cs,x)+shore_multiply16(S->sn,y)>=0;
}
'''
for name,helper in [('dead-multiply8',''),('bbox-frustum',body),('bbox-behind',behind)]:
 t=s
 if helper:
  at=t.index('uint8_t render_source_bsp(');t=t[:at]+helper+'\n'+t[at:]
  old='            S->stack[S->stack_count++]=NODE->children[S->side^1u];';assert old in t;t=t.replace(old,'            if (source_bbox_visible(S->side^1u))\n    '+old)
 p=LAB/('source-'+name+'.c');p.write_text(t);(LAB/('source-'+name+'.patch')).write_text(''.join(difflib.unified_diff((ROOT/'experiments/optimization-lab/source-v49.c').read_text().splitlines(True),t.splitlines(True),fromfile='v49/source_bsp.c',tofile=name+'/source_bsp.c')))
 if sys.argv[1:]==[name]:build(p,ROOT/('build/optimization-lab/'+name))
