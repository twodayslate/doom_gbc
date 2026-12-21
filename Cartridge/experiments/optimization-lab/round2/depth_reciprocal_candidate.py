"""Generate bounded-axis reciprocal renderer candidate from frozen v50.
No production edits; caller must install the generated table at physical497,
then use an official project build and complete renderer/PCM checks.
"""
from pathlib import Path
import hashlib,json
ROOT=Path(__file__).resolve().parents[3]
OUT=ROOT/'build/optimization-lab/round2/depth-reciprocal-lookup'
frozen=ROOT/'build/optimization-lab/round2/depth-bands/source-v50.c'
base=frozen.read_text();assert hashlib.sha256(base.encode()).hexdigest()=='50b426b6b0e903f8859cad900fc76161074c5ff68056164adc48fa2b5fe473ad'
probe=(ROOT/'build/optimization-lab/round2/depth-reciprocal/probe.c').read_text()
mul=probe[probe.index('static uint32_t multiply_u16'):probe.index('uint16_t baseline')]
mul=mul.replace('multiply_u16','source_reciprocal_multiply')
asm=Path(__file__).with_name('depth_reciprocal_asm.inc').read_text().replace('uint16_t reciprocal_asm','static uint16_t source_axis_reciprocal').replace('_multiply_u16','_source_reciprocal_multiply')
for a,b in [('0xc120','0xaf20'),('0xc122','0xaf22'),('0xc124','0xaf24'),('0xc126','0xaf26')]:asm=asm.replace(a,b)
helper='''/* Unit-normal orientations fold into relative yaw. The table is
   256yaws x20columns x(R16,shift8), in physical upper bank497. */
static const Rom source_axis_coefficients={241u,(const uint8_t *)0xc000u};
static uint16_t source_axis_depth(void) {
    uint8_t phase=G.yaw;
    if (SEG->normal==0u) phase+=128u;
    else if (SEG->normal==1u) phase+=192u;
    else if (SEG->normal==2u) phase+=64u;
    uint16_t index=((uint16_t)phase*20u+S->col)*3u;
    copy_rom(&source_axis_coefficients,index,(void *)0xaf24u,3u);
    *(uint16_t *)0xaf20u=(uint16_t)S->plane;
    *(uint16_t *)0xaf22u=(uint16_t)S->denominator;
    return source_axis_reciprocal();
}
'''
marker='static uint8_t paint_segment(void) {'
old='int32_t depth=divide(S->numerator,S->denominator);'
new='''int32_t depth;
        if (SEG->normal<4u && S->plane<=13107L && !S->side && S->denominator<=65535L)
            depth=source_axis_depth();
        else depth=divide(S->numerator,S->denominator);'''
def generate(src):
 assert src.count(marker)==src.count(old)==1
 return src.replace(marker,mul+asm+helper+marker).replace(old,new)
a=generate(base);(OUT/'source-reciprocal-v50.c').write_text(a)
# A combined candidate can be officially built without mixing independent
# changes into the reference source used for the standalone attempt.
hoisted=(ROOT/'build/optimization-lab/round2/depth-bands/hoisted-tail-source.c').read_text()
b=generate(hoisted);(OUT/'source-reciprocal-hoisted-tail.c').write_text(b)
report=dict(base_source_sha256=hashlib.sha256(base.encode()).hexdigest(),table_file=str((OUT/'axis_table.c').relative_to(ROOT)),table_bank=497,table_bytes=15360,
 table_sha256=hashlib.sha256((OUT/'axis-reciprocal.bin').read_bytes()).hexdigest(),
 candidates={n:hashlib.sha256(v.encode()).hexdigest()for n,v in [('source-reciprocal-v50.c',a),('source-reciprocal-hoisted-tail.c',b)]},
 scope='Only exact unit-axis normals0..3, positive unshifted planeP<=13107, positive denominator<=65535. All shifted diagonal divisors and larger planes retain original signed division. Coefficients and normalization depend only on relative yaw/column. Root must allocate table497 and verify actual linked bytes.',
 native_lookup_report='build/optimization-lab/round2/depth-reciprocal-lookup/report.json',
 required_checks=['official compile/link','all fixed canvas/depth/LCD equality','independent original-WAD geometry oracle','actual sound-enabled input FPS','PCM stack/protected-memory stress'])
(OUT/'candidate.json').write_text(json.dumps(report,indent=2)+'\n');print(json.dumps(report,indent=2))
