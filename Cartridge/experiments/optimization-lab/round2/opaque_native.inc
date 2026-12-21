/* Paint an opaque source column in one pass. Near ceiling must precede
   near floor (valid near sectors); source clip bounds remain0..28. */
typedef char OpaqueOffsets[(offsetof(SourceState,dy)==0xb8u &&
 offsetof(SourceState,col)==0x74u && offsetof(SourceState,nc)==0xd8u &&
 offsetof(SourceState,nf)==0xd9u && offsetof(SourceState,lo)==0xdcu &&
 offsetof(SourceState,hi)==0xddu && offsetof(SourceState,shade)==0xdeu)?1:-1];
static void source_paint_opaque(void) NAKED {
 __asm
  ; Clamp ceiling then floor to [lo,hi]. Stage three lengths in dead
  ; division scratch. Source fill does not touch this scratch.
  ld a,(#0xa4dc)
  ld c,a
  ld a,(#0xa4dd)
  ld b,a
  ld a,(#0xa4d8)
  cp c
  jr nc,58501$
  ld a,c
58501$:
  cp b
  jr c,58502$
  ld a,b
58502$:
  ld e,a
  sub c
  ld (#0xaf32),a
  ld a,(#0xa4d9)
  cp e
  jr nc,58503$
  ld a,e
58503$:
  cp b
  jr c,58504$
  ld a,b
58504$:
  ld d,a
  ld (#0xaf35),a
  sub e
  ld (#0xaf31),a
  ld a,b
  sub d
  ld (#0xaf30),a
  ; Exact orientation/distance shade.
  ld a,(#0xa427)
  ld e,a
  ld a,#5
  sub e
  ld e,a
  ld a,(#0xa4c3)
  cp #1
  jr c,58507$
  jr nz,58506$
  ld a,(#0xa4c2)
  cp #32
  jr c,58507$
58506$:
  dec e
58507$:
  ld a,e
  ld (#0xaf33),a
  ld (#0xa4de),a
  ; Canvas base = A800 + col*28 + lo.
  ld a,(#0xa474)
  ld l,a
  ld h,#0
  add hl,hl
  add hl,hl
  ld d,h
  ld e,l
  add hl,hl
  add hl,hl
  add hl,hl
  ld a,l
  sub e
  ld l,a
  ld a,h
  sbc d
  add #0xa8
  ld h,a
  ld a,l
  add c
  ld l,a
  jr nc,58508$
  inc h
58508$:
  ld d,h
  ld e,l
  ld a,(#0xaf32)
  ld c,a
  ld b,#0
  call _source_fill
  ; HL now points just after the ceiling span.
  ld d,h
  ld e,l
  ld a,(#0xaf31)
  ld c,a
  ld a,(#0xaf33)
  ld b,a
  call _source_fill
  ; Live floor-row pointer was hoisted once per segment into S.dy.
  ld d,h
  ld e,l
  ld a,(#0xaf30)
  or a
  ret z
  ld b,a
  ld a,(#0xaf35)
  ld c,a
  ld hl,#0xa4b8
  ld a,(hl+)
  ld h,(hl)
  ld l,a
  ld a,l
  add c
  ld l,a
  jr nc,58509$
  inc h
58509$:
  ; At most28 bytes; native copy keeps source/destination distinct.
58510$:
  ld a,(hl+)
  ld (de),a
  inc de
  dec b
  jr nz,58510$
  ret
 __endasm;
}
