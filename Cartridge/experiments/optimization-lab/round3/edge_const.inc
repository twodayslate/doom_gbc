/* Generate exact constant-edge shortcut from the proven rational DDA.

A band0 edge with nonpositive slope, band28 with nonnegative slope, and
every zero-slope edge are constant for every subsequent column. No heuristic
distance or span threshold is used. Constant records have zero stored step
and flag0x40; residual is no longer consumed after this proof.
 */
/* Exact physical band-center DDA. SRAM3 A700..A7BF is source-phase-private;
   source seeding has already returned, SourceState ends before A600 and
   the canvas begins at A800. No actor or draw/publication state lives here.
   K=A700, base=A706,28K=A70C, four14-byte edges=A740..A777.
   Each edge is signed48 residual, signed48 step, band, falling flag.
   A780..A7AF is setup scratch. Positive P and signed32 affine D are required. */
typedef struct { uint8_t residual[6],step[6],band,falling; } SourceEdge;
#define EDGES ((SourceEdge *)0xa740u)
typedef char SourceEdgeSize[(sizeof(SourceEdge)==14u)?1:-1];
typedef char SourceEdgeStateFit[(sizeof(SourceState)<=512u)?1:-1];
typedef char SourceEdgeOffsets[(offsetof(SourceState,plane)==0xc4u &&
 offsetof(SourceState,along)==0xc8u && offsetof(SourceState,denominator)==0xd4u)?1:-1];

/* Internal six-byte little-endian operations. HL source, DE destination;
   arithmetic advances both pointers by six. Compare returns destination<
   source in carry. No source aliasing is required by callers. */
static void edge_copy6(void) NAKED {
 __asm
  ld b,#6
62001$:
  ld a,(hl+)
  ld (de),a
  inc de
  dec b
  jr nz,62001$
  ret
 __endasm;
}
static void edge_add6(void) NAKED {
 __asm
  ld b,#6
  or a
62002$:
  ld a,(de)
  adc (hl)
  ld (de),a
  inc de
  inc hl
  dec b
  jr nz,62002$
  ret
 __endasm;
}
static void edge_sub6(void) NAKED {
 __asm
  ld b,#6
  or a
62003$:
  ld a,(de)
  sbc (hl)
  ld (de),a
  inc de
  inc hl
  dec b
  jr nz,62003$
  ret
 __endasm;
}
static void edge_compare6(void) NAKED {
 __asm
  ld b,#6
  or a
62004$:
  ld a,(de)
  sbc (hl)
  inc de
  inc hl
  dec b
  jr nz,62004$
  ret
 __endasm;
}
/* HL is a six-byte value. Shifts advance HL to its last/first byte. */
static void edge_left6(void) NAKED {
 __asm
  sla (hl)
  .rept 5
  inc hl
  rl (hl)
  .endm
  ret
 __endasm;
}
static void edge_right6(void) NAKED {
 __asm
  ld bc,#5
  add hl,bc
  srl (hl)
  .rept 5
  dec hl
  rr (hl)
  .endm
  ret
 __endasm;
}

/* HL=signed32 input, BC=signed16 factor. Product is signed48 at A790.
   Magnitudes use unsigned arithmetic, including INT_MIN input. Native
   registers DEHLBC hold a48-bit rotate/add product,16 factor bits. */
static void edge_multiply(void) NAKED {
 __asm
  ld de,#0xa780
  .rept 4
  ld a,(hl+)
  ld (de),a
  inc de
  .endm
  xor b
  and #0x80
  ld (#0xa784),a
  bit 7,b
  jr z,62101$
  xor a
  sub c
  ld c,a
  ld a,#0
  sbc b
  ld b,a
62101$:
  ld a,(#0xa783)
  bit 7,a
  jr z,62102$
  ld hl,#0xa780
  xor a
  sub (hl)
  ld (hl+),a
  .rept 3
  ld a,#0
  sbc (hl)
  ld (hl+),a
  .endm
62102$:
  ld de,#0
  ld hl,#0
  ld a,#16
  ld (#0xa785),a
62103$:
  bit 0,c
  jr z,62104$
  ld a,(#0xa780)
  add a,l
  ld l,a
  ld a,(#0xa781)
  adc h
  ld h,a
  ld a,(#0xa782)
  adc e
  ld e,a
  ld a,(#0xa783)
  adc d
  ld d,a
  jr 62105$
62104$:
  or a
62105$:
  rr d
  rr e
  rr h
  rr l
  rr b
  rr c
  ld a,(#0xa785)
  dec a
  ld (#0xa785),a
  jr nz,62103$
  ld a,c
  ld (#0xa790),a
  ld a,b
  ld (#0xa791),a
  ld a,l
  ld (#0xa792),a
  ld a,h
  ld (#0xa793),a
  ld a,e
  ld (#0xa794),a
  ld a,d
  ld (#0xa795),a
  ld a,(#0xa784)
  or a
  ret z
  ld hl,#0xa790
  xor a
  sub (hl)
  ld (hl+),a
  .rept 5
  ld a,#0
  sbc (hl)
  ld (hl+),a
  .endm
  ret
 __endasm;
}

/* Shared K=768*P, base=13.5K, limit=28K. K is exactly even. */
static void edge_basis(void) NAKED {
 __asm
  ld hl,#0xa4c4
  ld c,(hl)
  inc hl
  ld b,(hl)
  inc hl
  ld e,(hl)
  inc hl
  ld d,(hl)
  sla c
  rl b
  rl e
  rl d
  ld a,(#0xa4c4)
  add a,c
  ld (#0xa701),a
  ld a,(#0xa4c5)
  adc b
  ld (#0xa702),a
  ld a,(#0xa4c6)
  adc e
  ld (#0xa703),a
  ld a,(#0xa4c7)
  adc d
  ld (#0xa704),a
  ld a,#0
  adc a,#0
  ld (#0xa705),a
  xor a
  ld (#0xa700),a
  ld hl,#0xa700
  ld de,#0xa7a0
  call _edge_copy6
  ld hl,#0xa7a0
  call _edge_left6
  ld hl,#0xa7a0
  call _edge_left6
  ld hl,#0xa7a0
  ld de,#0xa70c
  call _edge_copy6
  ld hl,#0xa7a0
  call _edge_left6
  ld hl,#0xa7a0
  ld de,#0xa70c
  call _edge_add6
  ld hl,#0xa7a0
  call _edge_left6
  ld hl,#0xa7a0
  ld de,#0xa70c
  call _edge_add6
  ld hl,#0xa70c
  ld de,#0xa706
  call _edge_copy6
  ld hl,#0xa700
  ld de,#0xa706
  call _edge_sub6
  ld hl,#0xa706
  jp _edge_right6
 __endasm;
}

/* DE=edge, BC=live delta. Called once at first represented column. */
static void edge_prepare(SourceEdge *edge,int16_t delta) NAKED {
 edge;delta;
 __asm
  ld a,e
  ld (#0xa796),a
  ld a,d
  ld (#0xa797),a
  ld a,c
  ld (#0xa798),a
  ld a,b
  ld (#0xa799),a
  ld hl,#0xa4d4
  call _edge_multiply
  ld hl,#0xa796
  ld e,(hl)
  inc hl
  ld d,(hl)
  ld hl,#0xa790
  call _edge_copy6
  ld hl,#0xa796
  ld e,(hl)
  inc hl
  ld d,(hl)
  ld hl,#0xa706
  call _edge_add6
  ; Band is initially clamped ceil(N/K), residual N-band*K.
  xor a
  ld (#0xa7a7),a
  ld a,(#0xa796)
  add a,#5
  ld l,a
  ld a,(#0xa797)
  adc a,#0
  ld h,a
  bit 7,(hl)
  jp nz,62220$
  ld hl,#0xa796
  ld e,(hl)
  inc hl
  ld d,(hl)
  ld hl,#0xa70c
  call _edge_compare6
  jr c,62201$
  ld a,#28
  ld (#0xa7a7),a
  ld hl,#0xa796
  ld e,(hl)
  inc hl
  ld d,(hl)
  ld hl,#0xa70c
  call _edge_sub6
  jp 62220$
62201$:
  ; Five exact quotient bits after the explicit0..28 clamp.
  ld hl,#0xa700
  ld de,#0xa7a0
  call _edge_copy6
  ld c,#4
62202$:
  push bc
  ld hl,#0xa7a0
  call _edge_left6
  pop bc
  dec c
  jr nz,62202$
  ld a,#16
  ld (#0xa7a6),a
62203$:
  ld hl,#0xa796
  ld e,(hl)
  inc hl
  ld d,(hl)
  ld hl,#0xa7a0
  call _edge_compare6
  jr c,62204$
  ld hl,#0xa796
  ld e,(hl)
  inc hl
  ld d,(hl)
  ld hl,#0xa7a0
  call _edge_sub6
  ld a,(#0xa7a6)
  ld hl,#0xa7a7
  add (hl)
  ld (hl),a
62204$:
  ld hl,#0xa7a0
  call _edge_right6
  ld hl,#0xa7a6
  srl (hl)
  jr nz,62203$
  ld hl,#0xa796
  ld e,(hl)
  inc hl
  ld d,(hl)
  ld h,d
  ld l,e
  ld b,#6
  xor a
62205$:
  or (hl)
  inc hl
  dec b
  jr nz,62205$
  or a
  jr z,62220$
  ld hl,#0xa7a7
  inc (hl)
  ld hl,#0xa700
  call _edge_sub6
62220$:
  ld hl,#0xa796
  ld e,(hl)
  inc hl
  ld d,(hl)
  ld hl,#12
  add hl,de
  ld a,(#0xa7a7)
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
  ld hl,#0xa798
  ld c,(hl)
  inc hl
  ld b,(hl)
  ld hl,#0xa4c8
  call _edge_multiply
  ld hl,#0xa796
  ld e,(hl)
  inc hl
  ld d,(hl)
  ld hl,#6
  add hl,de
  ld d,h
  ld e,l
  ld hl,#0xa790
  call _edge_copy6
  ld a,(#0xa795)
  and #0x80
  ; DE is edge+12, advance to falling flag at+13.
  inc de
  ld (de),a
  or a
  ret z
  ld hl,#0xa796
  ld e,(hl)
  inc hl
  ld d,(hl)
  ld hl,#0xa700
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

/* DE=edge. Apply exactly one column increment and directional carries. */
static void edge_advance(SourceEdge *edge) NAKED {
 edge;
 __asm
  ld hl,#13
  add hl,de
  bit 6,(hl)
  ret nz
  push de
  ld hl,#6
  add hl,de
  call _edge_add6
  pop de
  ld hl,#13
  add hl,de
  ld a,(hl)
  or a
  jp nz,62320$
62301$:
  ld hl,#5
  add hl,de
  bit 7,(hl)
  ret nz
  ld h,d
  ld l,e
  ld b,#6
  xor a
62302$:
  or (hl)
  inc hl
  dec b
  jr nz,62302$
  or a
  ret z
  ld hl,#12
  add hl,de
  ld a,(hl)
  cp #28
  ret z
  inc (hl)
  push de
  ld hl,#0xa700
  call _edge_sub6
  pop de
  jr 62301$
62320$:
  ld hl,#5
  add hl,de
  bit 7,(hl)
  jr nz,62322$
  ld h,d
  ld l,e
  ld b,#6
  xor a
62321$:
  or (hl)
  inc hl
  dec b
  jr nz,62321$
  or a
  ret nz
62322$:
  ld hl,#12
  add hl,de
  ld a,(hl)
  or a
  ret z
  dec (hl)
  push de
  ld hl,#0xa700
  call _edge_add6
  pop de
  jr 62320$
 __endasm;
}
