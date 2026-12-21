"""Generate exact constant-edge shortcut from the proven rational DDA.

A band0 edge with nonpositive slope, band28 with nonnegative slope, and
every zero-slope edge are constant for every subsequent column. No heuristic
distance or span threshold is used. Constant records have zero stored step
and flag0x40; residual is no longer consumed after this proof.
"""
from pathlib import Path
HERE=Path(__file__).parent
s=(HERE/'edge_native.inc').read_text()
old='''  ld a,(#0xa7a7)
  ld (hl),a
  ld hl,#0xa798'''
new='''  ld a,(#0xa7a7)
  ld (hl),a
  ; Zero slope, or a clipped edge moving farther out of the viewport,
  ; is exactly constant. Avoid the second product and later additions.
  ld a,(#0xa798)
  ld c,a
  ld a,(#0xa799)
  or c
  jp z,62250$
  ld hl,#0xa4c8
  ld a,(hl+)
  or (hl)
  inc hl
  or (hl)
  inc hl
  or (hl)
  jp z,62250$
  ld a,(#0xa799)
  xor (hl)
  and #0x80
  ld c,a
  ld a,(#0xa7a7)
  or a
  jr nz,62240$
  ld a,c
  or a
  jp nz,62250$
  jr 62241$
62240$:
  cp #28
  jr nz,62241$
  ld a,c
  or a
  jp z,62250$
62241$:
  ld hl,#0xa798'''
assert s.count(old)==1;s=s.replace(old,new)
old='''  ld hl,#0xa700
  jp _edge_add6
 __endasm;
}

/* DE=edge. Apply'''
new='''  ld hl,#0xa700
  jp _edge_add6
62250$:
  ld hl,#0xa796
  ld e,(hl)
  inc hl
  ld d,(hl)
  ld hl,#6
  add hl,de
  xor a
  .rept 6
  ld (hl+),a
  .endm
  inc hl
  ld (hl),#0x40
  ret
 __endasm;
}

/* DE=edge. Apply'''
assert s.count(old)==1;s=s.replace(old,new)
old=''' edge;
 __asm
  push de
  ld hl,#6'''
new=''' edge;
 __asm
  ld hl,#13
  add hl,de
  bit 6,(hl)
  ret nz
  push de
  ld hl,#6'''
assert s.count(old)==1;s=s.replace(old,new)
(HERE/'edge_const.inc').write_text('/* '+__doc__.replace('*/','')+' */\n'+s)
print(HERE/'edge_const.inc')
