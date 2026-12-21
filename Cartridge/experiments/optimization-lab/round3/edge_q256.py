"""Source-local exact Q256-factor multiply specialization; no production edits.

Preserves the original signed16×16 domain, sign/abs and source±1 dispatch.
After magnitude normalization, factor0 returns zero, factor256 uses a byte
shift, factor1..255 uses eight24-bit rotate/add rounds. Larger magnitudes
retain the exact original sixteen32-bit rounds.
"""
from pathlib import Path
import hashlib,json
ROOT=Path(__file__).resolve().parents[3]
OUT=ROOT/'build/optimization-lab/round3/edge-q256';OUT.mkdir(parents=True,exist_ok=True)
base=Path(__file__).with_name('edge_q256_base.inc')
s=base.read_text()
assert hashlib.sha256(s.encode()).hexdigest()=='49efa3c389a93bef5faf832156ed0c4075d4c02c99a4ccc5e25c3fc871523ec8'
old='''52501$:
        ld hl,#0
        ld a,#16'''
new='''52501$:
        ; sin/cos factors have unsigned magnitude<=256. Preserve the
        ; original full16-bit fallback for all other callers.
        ld a,b
        or a
        jr nz,53510$
        ld a,c
        or a
        jr z,53590$
        ld hl,#0
        ld b,#8
53501$:
        bit 0,c
        jr z,53502$
        add hl,de
        jr 53503$
53502$:
        or a
53503$:
        rr h
        rr l
        rr c
        dec b
        jr nz,53501$
        ; HL:C is the exact24-bit product after eight factor bits.
        ld b,l
        ld e,h
        ld d,#0
        jr 53520$
53510$:
        cp #1
        jr nz,53511$
        ld a,c
        or a
        jr nz,53511$
        ; Magnitude256: exact product is magnitude(value)<<8.
        ld c,#0
        ld b,e
        ld e,d
        ld d,#0
        jr 53520$
53511$:
        ld hl,#0
        ld a,#16'''
assert s.count(old)==1;s=s.replace(old,new)
old='''        ld d,h
        ld e,l
        ld a,(#0xafef)'''
new='''        ld d,h
        ld e,l
53520$:
        ld a,(#0xafef)'''
assert s.count(old)==1;s=s.replace(old,new)
old='''        ld d,a
        ret
    __endasm;
}

/* Multiply staged'''
new='''        ld d,a
        ret
53590$:
        ld bc,#0
        ld de,#0
        ret
    __endasm;
}

/* Multiply staged'''
assert s.count(old)==1;s=s.replace(old,new)
(OUT/'source_math.inc').write_text(s)
(Path(__file__).with_name('edge_q256.inc')).write_text(s)
frozen=ROOT/'build/optimization-lab/round2/retained-v52/source_bsp.c'
candidate=frozen.read_text();assert candidate.count('#include "source_math.inc"')==1
candidate=candidate.replace('#include "source_math.inc"',s)
(OUT/'source.c').write_text(candidate)
(OUT/'candidate.json').write_text(json.dumps(dict(method=__doc__,original_math_sha256=hashlib.sha256(base.read_bytes()).hexdigest(),math_sha256=hashlib.sha256(s.encode()).hexdigest(),base_source_sha256=hashlib.sha256(frozen.read_bytes()).hexdigest(),source_sha256=hashlib.sha256(candidate.encode()).hexdigest(),scope='Native exact kernel first; source-local frozen-v52 candidate only. No production/shared-header edits.'),indent=2)+'\n');print(OUT/'source.c')
