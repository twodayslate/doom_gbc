"""Exact per-segment constant-denominator depth reuse; no production edits.

The segment denominator increment is exactly zero iff all represented rays
have identical normalized divisor and numerator. Existing S.dx is source-
phase-dead after owner seeding, and is reset before every segment's column
loop. Bit0 means constant divisor; bit1 means the caller stored a depth.
"""
from pathlib import Path
import argparse,hashlib,json
ROOT=Path(__file__).resolve().parents[3]
p=argparse.ArgumentParser();p.add_argument('--source',type=Path,default=ROOT/'build/optimization-lab/round2/retained-v52/source_bsp.c');p.add_argument('--out',type=Path,default=ROOT/'build/optimization-lab/round3/edge-constant-depth');a=p.parse_args()
s=a.source.read_text();assert 'S->dx='not in s and 'S->dx ='not in s
helper='''typedef char ConstantDepthFlagOffset[(offsetof(SourceState,dx)==0xb6u)?1:-1];
/* The C caller stores BC into S.depth immediately after each return. */
static uint16_t source_segment_depth(void) NAKED {
 __asm
  ld a,(#0xa4b6)
  bit 1,a
  jp nz,_source_depth
  call _source_ray_depth
  ld a,(#0xa4b6)
  bit 0,a
  ret z
  or #2
  ld (#0xa4b6),a
  ret
 __endasm;
}
'''
marker='/* Paint an opaque source column in one pass.'
assert s.count(marker)==1;s=s.replace(marker,helper+marker)
s=s.replace('S->depth=source_ray_depth();','S->depth=source_segment_depth();')
marker='    S->along=scale32(S->across,8);'
assert s.count(marker)==1;s=s.replace(marker,marker+'\n    S->dx=S->along==0;')
a.out.mkdir(parents=True,exist_ok=True);(a.out/'source.c').write_text(s)
(a.out/'candidate.json').write_text(json.dumps(dict(method=__doc__,base=str(a.source),base_sha256=hashlib.sha256(a.source.read_bytes()).hexdigest(),source_sha256=hashlib.sha256(s.encode()).hexdigest(),contract='S.dx reset for every segment before any depth request; source caller must store every returned BC immediately into S.depth. Other state, depth format, normalization and quotient are unchanged.'),indent=2)+'\n');print(a.out/'source.c')
