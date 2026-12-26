/* Executed after the center pass. Copy this short bank bridge into
   transient WRAM. Leave both page ownership and VRAM uploads unchanged. */
#pragma bank 255
void bridge(void) __naked {
__asm
    ld hl,#BRIDGE_DATA
    ld de,#0xd4c0
    ld b,#SIZE
02900$:
    ld a,(hl+)
    ld (de),a
    inc e
    dec b
    jr nz,02900$
    jp 0xd4c0
__endasm;
}
