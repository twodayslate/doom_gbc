"""Compose measured band-tail, reciprocal and ray-staging candidates.
Official build + native combined-output/timing checks remain required.
"""
from pathlib import Path
ROOT=Path(__file__).resolve().parents[3]
LAB=Path(__file__).parent
OUT=ROOT/'build/optimization-lab/round2/combined-math'
OUT.mkdir(parents=True,exist_ok=True)
s=(ROOT/'build/optimization-lab/round2/depth-reciprocal-lookup/source-reciprocal-hoisted-tail.c').read_text()
anchor='static uint8_t paint_segment(void) {'
assert s.count(anchor)==1
s=s.replace(anchor,(LAB/'ray_native.inc').read_text()+'\n'+anchor)
old='''        S->denominator=S->across;
        S->across+=S->along;'''
assert old in s;s=s.replace(old,'        source_advance_ray();')
first=s.index('        if (S->denominator<=0) return 0;',s.index(anchor))
last=s.index('        S->nc=band_row(',first)
s=s[:first]+'''        if (SEG->normal<4u && S->plane<=13107L && !S->side &&
            S->denominator>0 && S->denominator<=65535L)
            S->depth=source_axis_depth();
        else S->depth=source_ray_depth();
        if (!source_depth() || source_depth()>32767u) return 0;
'''+s[last:]
(OUT/'source.c').write_text(s)
print(OUT/'source.c')
