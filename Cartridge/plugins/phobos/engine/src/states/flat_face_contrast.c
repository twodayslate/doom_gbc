#pragma bank 255
#include "flat_face_contrast.h"
#include "flat_face_contrast_data.inc"
typedef char ContrastTableContract[(FLAT_FACE_CONTRAST_DATA_BANK==439u && FLAT_FACE_CONTRAST_TABLES<=256u && FLAT_FACE_CONTRAST_MATRIX_BYTES==32u && sizeof(flat_face_contrast_ids)==378u && sizeof(flat_face_red_contrast_ids)==42u) ? 1 : -1];
void copy_rom(void) NONBANKED;
/* Exact ordered2ink mean-pair decisions are precomputed for all authored
   world/gray/leased profiles. Profile IDs remain local; the matrix payloads
   occupy upper bank439. Only a changed matrix is copied (32B). Live dynamic
   actor palette6 is deliberately unchanged unless that slot is the exact
   registered plane lease. No per-pixel RGB arithmetic runs on the cartridge.
   No automatic locals, numerical helper calls or stack buffers. The single
   copy_rom call retains the existing atomic upper-bank/PCM protocol. */
void adapt_flat_face(void) BANKED __naked {
__asm
 ld a,(#0xaeb0)
 or a,a
 jp z,91000$
 cp #8
 jp nc,91000$
 ld b,a
 ld a,(#0xaeb1)
 cp #9
 jp nc,91000$
 cp b
 jp c,91000$
 jp z,91000$
 ld a,(#0xaef9)
 ld b,a
 ld a,(#0xd217)
 cp b
 jr z,91001$
 ld a,b
 cp #6
 jr nz,91002$
 ld a,(#0xc2e2)
 cp #255
 jp nz,91000$
91002$:
 ld e,b
 jr 91003$
91001$:
 ld e,#8
 ld a,(#0xa9c5)
 cp #253
 jr z,91007$
91003$:
 ld a,(#0xc270)
 ld b,a
 ld a,(#0xc2ff)
 cp #3
 ld a,b
 jr nz,91004$
 add #21
91004$:
 ld l,a
 ld h,#0
 ld b,h
 ld c,l
 add hl,hl
 add hl,hl
 add hl,hl
 add hl,bc
 ld d,#0
 add hl,de
 ld de,#_flat_face_contrast_ids
 add hl,de
 jr 91009$
91007$:
 ; Red leases have different actual RGB inks from the gray/slime lease.
 ; Keep ordinary world-palette setup unchanged and share the matrix cache.
 ld a,(#0xc270)
 ld b,a
 ld a,(#0xc2ff)
 cp #3
 ld a,b
 jr nz,91008$
 add #21
91008$:
 ld l,a
 ld h,#0
 ld de,#_flat_face_red_contrast_ids
 add hl,de
91009$:
 ld a,(hl)
 ld b,a
 ld a,(#0xaefd)
 or a,a
 jr z,91005$
 ld a,(#0xaefc)
 cp b
 jr z,91006$
91005$:
 ld a,b
 ld (#0xaefc),a
 and #7
 swap a
 add a,a
 ld c,a
 ld a,b
 rrca
 rrca
 rrca
 and #31
 ld b,a
 ; Exact production copy_rom ABI: Rom*DE, offsetBC, dst/count on stack.
 ld hl,#32
 push hl
 ld hl,#0xae80
 push hl
 ld de,#contrast_directory
 call _copy_rom
 ld a,#1
 ld (#0xaefd),a
91006$:
 ld hl,#0xbf80
 ld de,#0xaea0
 .rept 16
 ld a,(hl+)
 ld (de),a
 inc de
 .endm
 jp 90030$
91000$:
 xor a,a
 ret
90030$:
 ld a,(#0xaeb0)
 or a,a
 jp z,90000$
 cp #8
 jp nc,90000$
 ld b,a
 ld a,(#0xaeb1)
 cp #9
 jp nc,90000$
 cp b
 jp z,90000$
 jp c,90000$
 ld hl,#native_bits
 ld de,#0xaef0
 .rept 8
 ld a,(hl+)
 ld (de),a
 inc de
 .endm
 ld a,(#0xaeb0)
 or #0xf0
 ld l,a
 ld h,#0xae
 ld a,(hl)
 ld (#0xaebd),a
 ld c,a
 ld b,#0xff
 ld a,(#0xaeb2)
 and a,c
 jr z,90001$
 ld b,#0x0f
90001$:
 ld a,(#0xaeb3)
 and a,c
 jr z,90002$
 ld a,b
 and #0xf0
 ld b,a
90002$:
 ld a,b
 ld (#0xaebc),a
 or a,a
 jp z,90000$
 ld a,(#0xaeb0)
 cp #1
 jr z,90003$
 cp #7
 jr z,90003$
 ld a,#1
 jr 90004$
90003$:
 xor a,a
90004$:
 ld (#0xaebe),a
 or a,a
 jr z,90005$
 ld a,(#0xaeb0)
 inc a
 ld b,a
 ld a,(#0xaeb1)
 cp b
 jr z,90005$
 jr c,90005$
 ld a,(#0xaebd)
 add a,a
 ld c,a
 ld b,#0xff
 ld a,(#0xaeb2)
 and a,c
 jr z,90006$
 ld b,#0x0f
90006$:
 ld a,(#0xaeb3)
 and a,c
 jr z,90007$
 ld a,b
 and #0xf0
 ld b,a
90007$:
 ld a,b
 jr 90008$
90005$:
 xor a,a
90008$:
 ld (#0xaebf),a
 ld a,(#0xaebe)
 or a,a
 jr nz,90024$
 ld a,#255
 ld (#0xaebf),a
90024$:
 ; Decode all eight ordered above pairs in one four-bitplane pass.
 ld a,(#0xaeb0)
 dec a
 add a,a
 add #0xa0
 ld l,a
 ld h,#0xae
 ld a,(hl+)
 ld b,a
 ld a,(hl-)
 ld c,a
 ld a,(#0xaebe)
 or a,a
 jr z,90009$
 dec l
 ld a,(hl-)
 ld e,a
 ld d,(hl)
 jr 90010$
90009$:
 ld d,b
 ld e,c
90010$:
 ld hl,#0xaec0
 .rept 8
 xor a,a
 sla e
 rla
 sla d
 rla
 sla c
 rla
 sla b
 rla
 add a,a
 add #0x80
 ld (hl+),a
 .endm
 ; Fixed second-row colors are needed only for a two-row band.
 ld a,(#0xaebe)
 or a,a
 jr z,90011$
 ld a,(#0xaeb0)
 inc a
 add a,a
 add #0xa0
 ld l,a
 ld h,#0xae
 ld a,(hl+)
 ld b,a
 ld c,(hl)
 ld hl,#0xaec8
 .rept 8
 xor a,a
 sla c
 rla
 sla b
 rla
 add a,a
 add a,a
 ld (hl+),a
 .endm
90011$:
 ; Four actual remapped inks and sixteen remapped ordered pairs.
 ld a,(#0xaeb5)
 and #3
 ld (#0xaeb6),a
 ld a,(#0xaeb5)
 rrca
 rrca
 and #3
 ld (#0xaeb7),a
 ld a,(#0xaeb5)
 swap a
 and #3
 ld (#0xaeb8),a
 ld a,(#0xaeb5)
 rlca
 rlca
 and #3
 ld (#0xaeb9),a
 ld c,#0
 ld h,#0xae
90012$:
 ld a,c
 and #3
 add #0xb6
 ld l,a
 ld d,(hl)
 ld a,c
 rrca
 rrca
 and #3
 add #0xb6
 ld l,a
 ld a,(hl)
 rlca
 rlca
 or a,d
 ld e,a
 ld a,c
 or #0xe0
 ld l,a
 ld (hl),e
 inc c
 bit 4,c
 jr z,90012$
 xor a,a
 ld (#0xaebb),a
90013$:
 ld a,(#0xaeb4)
 ld b,a
 ld a,(#0xaebb)
 cp #1
 jr z,90014$
 cp #2
 jr z,90015$
 cp #3
 jr z,90016$
 cp #4
 jr z,90017$
 jr 90018$
90014$:
 ld a,b
 sub #2
 jr nc,90019$
 xor a,a
 jr 90019$
90015$:
 ld a,b
 sub #4
 jr nc,90019$
 xor a,a
 jr 90019$
90016$:
 ld a,b
 add #2
 cp #13
 jr c,90019$
 ld a,#12
 jr 90019$
90017$:
 ld a,b
 add #4
 cp #13
 jr c,90019$
 ld a,#12
 jr 90019$
90018$:
 ld a,b
90019$:
 ld (#0xaeba),a
 add a,a
 ld e,a
 ld d,#0
 ld hl,#native_pairs
 add hl,de
 ld a,(#0xaeb0)
 and #1
 jr z,90020$
 ld de,#26
 add hl,de
90020$:
 ld a,(hl+)
 ld e,a
 ld d,(hl)
 ld a,e
 or #0xe0
 ld l,a
 ld h,#0xae
 ld a,(hl)
 ld b,a
 and #3
 ld (#0xaed0),a
 ld a,(#0xaebe)
 or a,a
 ld a,b
 jr nz,90021$
 and #3
 ld b,a
 rlca
 rlca
 or a,b
90021$:
 ld (#0xaed2),a
 ld a,d
 or #0xe0
 ld l,a
 ld a,(hl)
 ld b,a
 and #3
 ld (#0xaed1),a
 ld a,(#0xaebe)
 or a,a
 ld a,b
 jr nz,90022$
 and #3
 ld b,a
 rlca
 rlca
 or a,b
90022$:
 ld (#0xaed3),a
 ; Pixel0: exact active mask and optional unowned second row.
 ld a,(#0xaebc)
 and #128
 jr z,90100$
 ld a,(#0xaebf)
 and #128
 jr z,90200$
 ld a,(#0xaed2)
 jr 90300$
90200$:
 ld a,(#0xaec8)
 ld b,a
 ld a,(#0xaed0)
 or a,b
90300$:
 ld e,a
 and #7
 or #0xf0
 ld l,a
 ld h,#0xae
 ld c,(hl)
 ld a,(#0xaec0)
 ld l,a
 bit 3,e
 jr z,90400$
 inc l
90400$:
 ld a,(hl)
 and a,c
 jp z,90023$
90100$:
 ; Pixel1: exact active mask and optional unowned second row.
 ld a,(#0xaebc)
 and #64
 jr z,90101$
 ld a,(#0xaebf)
 and #64
 jr z,90201$
 ld a,(#0xaed3)
 jr 90301$
90201$:
 ld a,(#0xaec9)
 ld b,a
 ld a,(#0xaed1)
 or a,b
90301$:
 ld e,a
 and #7
 or #0xf0
 ld l,a
 ld h,#0xae
 ld c,(hl)
 ld a,(#0xaec1)
 ld l,a
 bit 3,e
 jr z,90401$
 inc l
90401$:
 ld a,(hl)
 and a,c
 jp z,90023$
90101$:
 ; Pixel2: exact active mask and optional unowned second row.
 ld a,(#0xaebc)
 and #32
 jr z,90102$
 ld a,(#0xaebf)
 and #32
 jr z,90202$
 ld a,(#0xaed2)
 jr 90302$
90202$:
 ld a,(#0xaeca)
 ld b,a
 ld a,(#0xaed0)
 or a,b
90302$:
 ld e,a
 and #7
 or #0xf0
 ld l,a
 ld h,#0xae
 ld c,(hl)
 ld a,(#0xaec2)
 ld l,a
 bit 3,e
 jr z,90402$
 inc l
90402$:
 ld a,(hl)
 and a,c
 jp z,90023$
90102$:
 ; Pixel3: exact active mask and optional unowned second row.
 ld a,(#0xaebc)
 and #16
 jr z,90103$
 ld a,(#0xaebf)
 and #16
 jr z,90203$
 ld a,(#0xaed3)
 jr 90303$
90203$:
 ld a,(#0xaecb)
 ld b,a
 ld a,(#0xaed1)
 or a,b
90303$:
 ld e,a
 and #7
 or #0xf0
 ld l,a
 ld h,#0xae
 ld c,(hl)
 ld a,(#0xaec3)
 ld l,a
 bit 3,e
 jr z,90403$
 inc l
90403$:
 ld a,(hl)
 and a,c
 jp z,90023$
90103$:
 ; Pixel4: exact active mask and optional unowned second row.
 ld a,(#0xaebc)
 and #8
 jr z,90104$
 ld a,(#0xaebf)
 and #8
 jr z,90204$
 ld a,(#0xaed2)
 jr 90304$
90204$:
 ld a,(#0xaecc)
 ld b,a
 ld a,(#0xaed0)
 or a,b
90304$:
 ld e,a
 and #7
 or #0xf0
 ld l,a
 ld h,#0xae
 ld c,(hl)
 ld a,(#0xaec4)
 ld l,a
 bit 3,e
 jr z,90404$
 inc l
90404$:
 ld a,(hl)
 and a,c
 jp z,90023$
90104$:
 ; Pixel5: exact active mask and optional unowned second row.
 ld a,(#0xaebc)
 and #4
 jr z,90105$
 ld a,(#0xaebf)
 and #4
 jr z,90205$
 ld a,(#0xaed3)
 jr 90305$
90205$:
 ld a,(#0xaecd)
 ld b,a
 ld a,(#0xaed1)
 or a,b
90305$:
 ld e,a
 and #7
 or #0xf0
 ld l,a
 ld h,#0xae
 ld c,(hl)
 ld a,(#0xaec5)
 ld l,a
 bit 3,e
 jr z,90405$
 inc l
90405$:
 ld a,(hl)
 and a,c
 jp z,90023$
90105$:
 ; Pixel6: exact active mask and optional unowned second row.
 ld a,(#0xaebc)
 and #2
 jr z,90106$
 ld a,(#0xaebf)
 and #2
 jr z,90206$
 ld a,(#0xaed2)
 jr 90306$
90206$:
 ld a,(#0xaece)
 ld b,a
 ld a,(#0xaed0)
 or a,b
90306$:
 ld e,a
 and #7
 or #0xf0
 ld l,a
 ld h,#0xae
 ld c,(hl)
 ld a,(#0xaec6)
 ld l,a
 bit 3,e
 jr z,90406$
 inc l
90406$:
 ld a,(hl)
 and a,c
 jp z,90023$
90106$:
 ; Pixel7: exact active mask and optional unowned second row.
 ld a,(#0xaebc)
 and #1
 jr z,90107$
 ld a,(#0xaebf)
 and #1
 jr z,90207$
 ld a,(#0xaed3)
 jr 90307$
90207$:
 ld a,(#0xaecf)
 ld b,a
 ld a,(#0xaed1)
 or a,b
90307$:
 ld e,a
 and #7
 or #0xf0
 ld l,a
 ld h,#0xae
 ld c,(hl)
 ld a,(#0xaec7)
 ld l,a
 bit 3,e
 jr z,90407$
 inc l
90407$:
 ld a,(hl)
 and a,c
 jp z,90023$
90107$:
 ld a,(#0xaeba)
 jp 92000$
90023$:
 ld hl,#0xaebb
 inc (hl)
 ld a,(hl)
 cp #5
 jp c,90013$
90000$:
 ret
92000$:
 ld b,a
 ld a,(#0xaeb4)
 cp b
 ret z
 ; Build the selected native2x2 pattern in target inks, then repeat four
 ; times into AF00. The compositor still applies its exact interval/masks.
 ld a,b
 add a,a
 ld e,a
 ld d,#0
 ld hl,#native_pairs
 add hl,de
 ld a,(hl+)
 ld e,a
 ld d,(hl)
 or #0xe0
 ld l,a
 ld h,#0xae
 ld a,(hl)
 ld e,a
 ld a,d
 or #0xe0
 ld l,a
 ld d,(hl)
 xor a,a
 bit 0,e
 jr z,92001$
 ld a,#0xaa
92001$:
 bit 0,d
 jr z,92002$
 or #0x55
92002$:
 ld b,a
 xor a,a
 bit 1,e
 jr z,92003$
 ld a,#0xaa
92003$:
 bit 1,d
 jr z,92004$
 or #0x55
92004$:
 ld c,a
 xor a,a
 bit 2,e
 jr z,92005$
 ld a,#0xaa
92005$:
 bit 2,d
 jr z,92006$
 or #0x55
92006$:
 ld h,a
 xor a,a
 bit 3,e
 jr z,92007$
 ld a,#0xaa
92007$:
 bit 3,d
 jr z,92008$
 or #0x55
92008$:
 ld l,a
 ld de,#0xaf00
 .rept 4
 ld a,b
 ld (de),a
 inc de
 ld a,c
 ld (de),a
 inc de
 ld a,h
 ld (de),a
 inc de
 ld a,l
 ld (de),a
 inc de
 .endm
 ret
contrast_directory:
 .db 183
 .dw 0xc000
native_bits:
 .db 1,2,4,8,16,32,64,128
native_pairs:
 .db 0,0,1,0,1,4,1,5,5,5,6,5,6,9,6,10,10,10,11,10,11,14,11,15,15,15,0,0,4,0,4,1,4,5,5,5,9,5,9,6,9,10,10,10,14,10,14,11,14,15,15,15
__endasm;
}
