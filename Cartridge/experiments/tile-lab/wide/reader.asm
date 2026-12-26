; Addressed sections are offsets in a small RGBDS patch, never the full ROM.
; The Python linker relocates each section to the stated cartridge bank.
; The symbols and signatures are specific to the linked Shared Tiles build.

SECTION "Install hook", ROMX[$7714], BANK[1] ; 234
    call Install
    ds 5,0

SECTION "World hook", ROMX[$7b54], BANK[1] ; 234
    jp Try

SECTION "Alignment space in fast color bank", ROMX[$4150], BANK[1] ; 234
Try:
    ld a,[$c2ff]
    cp 9
    jr nz,Miss
    ld a,[$c196]
    and a
    jr nz,Miss
    ld a,[$c2fe]
    and a
    jr nz,Miss
    ld e,255
    ld hl,Decode
    call $3ea7
    and a
    jr z,Miss
    ds $4170-@,0
Hit:
    ld hl,$d1bc
    ld [hl],1
    ld e,236
    ld hl,Controls
    call $3ea7
    jp $7b7f
Miss:
    ASSERT Miss == $4180
    ld e,232
    ld hl,$7e9c
    call $3ea7
    jp $7b5c
Install:
    ld a,[$c2ff]
    cp 9
    jr nz,.stock
    ld a,[$c196]
    and a
    jr nz,.stock
    ; Copy the transfer routine to the current render page. The dormant
    ; span kernel is restored on every change to an unrelated mode.
    ld hl,TransferEnd-Transfer
    push hl
    ld hl,$df00
    push hl
    ld de,.source
    ld bc,0
    call $155e
    ret
.source
    db 0
    dw $f200
.stock
    ld e,233
    ld hl,$6e18
    jp $3ea7
TryEnd:
    ASSERT @ <= $4200

SECTION "Resume live switch pass", ROMX[$7ff1], BANK[2] ; 236
Controls:
    add sp,-65
    jp $7413

SECTION "Decode paired background", ROMX[$7c00], BANK[3] ; 255
Decode:
    call Transfer
    ld a,0
    ret nz
    ; Restore the active step stacks for native sprite clipping.
    INCLUDE "clip.inc"
    ; The projection has its own lighting. Publish the neutral ramp on
    ; the incoming page in VBlank, preserving the outgoing page meanwhile.
    xor a
    ld [$d218],a
    ld a,[$d443]
    ld [$d4f8],a
    ld hl,$d444
    ld a,[hli]
    ld c,a
    ld b,[hl]
    ld hl,Reader
    ld de,$de60
    ld a,ReaderEnd-Reader
    push bc
    ld b,a
.install
    ld a,[hli]
    ld [de],a
    inc de
    dec b
    jr nz,.install
    pop bc
    ld a,[$d4f8]
    ld de,$d000
    call $de60
    ld a,1
    ret
    INCLUDE "reader.inc"
DecodeEnd:
    ASSERT @ <= $8000

SECTION "High bank transfer", ROMX[$7200], BANK[4] ; 256
LOAD "Shared Tiles transfer", WRAMX[$df00], BANK[2]
    INCLUDE "transfer.inc"
ENDL
    ASSERT TransferEnd <= $e000

SECTION "Exact camera lookup", ROMX[$7f60], BANK[4] ; 505
    INCLUDE "search.inc"
    ASSERT @ <= $8000
