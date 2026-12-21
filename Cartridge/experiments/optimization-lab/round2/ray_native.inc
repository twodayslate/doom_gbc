/* Generic source ray arithmetic. Static assertions bind the SRAM ABI. */
typedef char NativeRayOffsets[(offsetof(SourceState,along)==0xc8u &&
 offsetof(SourceState,across)==0xccu && offsetof(SourceState,numerator)==0xd0u &&
 offsetof(SourceState,denominator)==0xd4u && offsetof(SourceState,side)==0x75u)?1:-1];
static void source_advance_ray(void) NAKED {
 __asm
  ld hl,#0xa4cc
  ld de,#0xa4d4
  .rept 4
  ld a,(hl+)
  ld (de),a
  inc de
  .endm
  ld hl,#0xa4c8
  ld de,#0xa4cc
  ld a,(de)
  add (hl)
  ld (de),a
  inc hl
  inc de
  .rept 3
  ld a,(de)
  adc (hl)
  ld (de),a
  inc hl
  inc de
  .endm
  ret
 __endasm;
}
/* Positive normalized numerator/denominator. Return BC=1..32767, or0
   when the legacy path would reject this ray. No signed overflow tricks. */
static uint16_t source_ray_depth(void) NAKED {
 __asm
  ld hl,#0xa4d4
  ld a,(hl+)
  ld c,a
  ld a,(hl+)
  ld b,a
  ld a,(hl+)
  ld e,a
  ld a,(hl)
  ld d,a
  bit 7,d
  jr nz,58490$
  ld a,(#0xa475)
  or a
  jr z,58420$
  ld h,a
58410$:
  srl d
  rr e
  rr b
  rr c
  dec h
  jr nz,58410$
58420$:
  ld a,c
  or b
  or e
  or d
  jr z,58490$
  ld hl,#0xaf24
  ld (hl),c
  inc hl
  ld (hl),b
  inc hl
  ld (hl),e
  inc hl
  ld (hl),d
  ld hl,#0xa4d0
  ld de,#0xaf20
  .rept 4
  ld a,(hl+)
  ld (de),a
  inc de
  .endm
  call _shore_divide
  ld a,d
  or e
  jr nz,58490$
  bit 7,b
  jr nz,58490$
  ld a,b
  or c
  ret nz
  inc c
  ret
58490$:
  ld bc,#0
  ret
 __endasm;
}
