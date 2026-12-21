#pragma bank 255
#include <gb/gb.h>
/* Same resident tile IDs, atomically published by the existing mailbox.
   Read both four-pixel bands straight from SRAM; no 560-byte staging copy. */
void geometry_source_pack(void) BANKED __naked {
 __asm
  ld a,#3
  ld (#0x4000),a
  ld hl,#0xa800
  ld c,#0
61000$:
  ld d,#0xd0
  ld e,c
  ld b,#14
61001$:
  ld a,(hl+)
  add a
  add a
  add a
  or (hl)
  inc hl
  ld (de),a
  ld a,e
  add #32
  ld e,a
  jr nc,61002$
  inc d
61002$:
  dec b
  jr nz,61001$
  inc c
  ld a,c
  cp #20
  jr nz,61000$
  xor a
  ld (#0x4000),a
  ret
 __endasm;
}
