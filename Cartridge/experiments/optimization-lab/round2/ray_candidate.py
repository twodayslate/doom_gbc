"""Build exact native ray-staging candidate from immutable v50 source."""
from pathlib import Path
ROOT=Path(__file__).resolve().parents[3]
LAB=Path(__file__).parent
base=ROOT/'build/optimization-lab/round2/depth-bands/source-v50.c'
s=base.read_text()
anchor='static uint8_t paint_segment(void) {'
s=s.replace(anchor,(LAB/'ray_native.inc').read_text()+'\n'+anchor)
old='''        S->denominator=S->across;
        S->across+=S->along;'''
assert old in s
s=s.replace(old,'        source_advance_ray();')
first=s.index('        if (S->denominator<=0) return 0;',s.index(anchor))
last=s.index('        S->nc=band_row(',first)
s=s[:first]+'''        S->depth=source_ray_depth();
        if (!source_depth()) return 0;
'''+s[last:]
out=ROOT/'build/optimization-lab/round2/ray-native';out.mkdir(parents=True,exist_ok=True)
(out/'source.c').write_text(s)
print(out/'source.c')
