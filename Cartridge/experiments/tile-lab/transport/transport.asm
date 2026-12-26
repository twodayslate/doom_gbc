; Display-only benchmark. Input frames are padded to 32 tiles per row so
; both maps can be copied contiguously into the hidden background page.
; RGBDS defines FRAMES, EXTRA (0..56) and FILL_PALETTE on the command line.
ASSERT EXTRA >= 0 && EXTRA <= 56
DEF MAPSIZE EQU 14 * 32
DEF STRIDE EQU MAPSIZE * 2 + EXTRA * 16
DEF PER_BANK EQU $4000 / STRIDE
DEF FRAME_ID EQU $c000       ; 1-based, stamped during the visible frame
DEF SPEED EQU $c002
DEF OVERRUN EQU $c003
DEF PAGE EQU $c004           ; high byte of the destination address
DEF LEFT EQU $c005           ; frames remaining in current bank

; HL = source, loads specified length at $xx00 plus optional offset, advances HL.
; The CGB ignores bits 5-7 of HDMA3. No VRAM reads during transfer.
MACRO TRANSFER
    ld a, h
    ldh [$ff51], a
    ld a, l
    ldh [$ff52], a
    ld a, \1
    ldh [$ff53], a
IF _NARG == 3
    ld a, \3
ELSE
    xor a
ENDC
    ldh [$ff54], a
    ld a, \2 / 16 - 1
    ldh [$ff55], a
    ld bc, \2
    add hl, bc
ENDM

SECTION "Entry", ROM0[$100]
    nop
    jp Start
    ds $150 - @, 0

SECTION "Harness", ROM0[$150]
Start:
    di
    ld sp, $dfff
    xor a
    ld [FRAME_ID], a
    ld [FRAME_ID + 1], a
    ld [OVERRUN], a
    ldh [$ffff], a
    ldh [$ff00], a
    ldh a, [$ff40]
    bit 7, a
    jr z, .off
.wait:
    ldh a, [$ff44]
    cp 144
    jr nz, .wait
.off:
    xor a
    ldh [$ff40], a
    ldh [$ff42], a
    ldh [$ff43], a
    ld a, $30
    ldh [$ff00], a
    ld a, 1
    ldh [$ff4d], a
    stop
    ldh a, [$ff4d]
    ld [SPEED], a

    ld a, $80
    ldh [$ff68], a
    ld hl, Palettes
    ld b, 64
.colors:
    ld a, [hli]
    ldh [$ff69], a
    dec b
    jr nz, .colors

    ; Set both pages to ID 0, with a neutral palette below the viewport.
    ld hl, $9800
    ld d, 0
    call FillMap
    ld hl, Patterns
    TRANSFER $80, $800
    TRANSFER $88, $800
    ; At LY 112 the LCD uses signed addressing. Give the bottom rows
    ; a consistent solid fill using a separate tile at $9000.
    push hl
    ld hl, $9000
    ld b, 16
.fill:
    xor a
    ld [hli], a
    dec b
    jr nz, .fill
    pop hl
    ld a, 1
    ldh [$ff4f], a
    TRANSFER $80, $800
    TRANSFER $88, $800
    ld hl, $9800
    ld d, FILL_PALETTE
    call FillMap

    ld a, $9c
    ld [PAGE], a
    ld a, $81
    ldh [$ff40], a

Rewind:
    ld de, 1
    ld hl, $4000
    ld a, PER_BANK
    ld [LEFT], a
    xor a
    ld [$3000], a
    inc a
    ld [$2000], a
    ld [$c006], a
    xor a
    ld [$c007], a

; Enter here before VBlank. D:E holds next 1-based frame number.
; Only one publication is made per LCD refresh.
Next:
    ldh a, [$ff44]
    cp 144
    jr nz, Next
    push de
    ld a, [PAGE]
    ld d, a
    xor a
    ldh [$ff4f], a
    TRANSFER d, MAPSIZE
    ld a, 1
    ldh [$ff4f], a
    TRANSFER d, MAPSIZE
IF EXTRA
    ; Topmost IDs in bank 1. At 56 this spans $8c80-$8fff.
    DEF PATTERN_BASE EQU $9000 - EXTRA * 16
    IF LOW(PATTERN_BASE)
        TRANSFER HIGH(PATTERN_BASE), EXTRA * 16, LOW(PATTERN_BASE)
    ELSE
        TRANSFER HIGH(PATTERN_BASE), EXTRA * 16
    ENDC
ENDC
IF DEF(EMULATE_STALL)
    ; Self-test only for PyBoy builds without GDMA stalls. Never flash
    ; the padded binary on hardware, which already charges the stall.
    REPT STRIDE + 12
        nop
    ENDR
ENDC
    ld a, d
    xor 4
    ld [PAGE], a
    ld a, d
    and 4
    add a
    or $91
    ldh [$ff40], a
    pop de
IF EXTRA > 32
    ; STAT mode 1 stays valid even when LY reads zero during line 153.
    ldh a, [$ff41]
    and 3
    cp 1
    jr z, .visible
ELSE
    ldh a, [$ff44]
    cp 144
    jr nc, .visible
ENDC
    ld a, 1
    ld [OVERRUN], a
.visible:
    ldh a, [$ff44]
    cp 2
    jr nz, .visible
    ld a, e
    ld [FRAME_ID], a
    ld a, d
    ld [FRAME_ID + 1], a
.line:
    ldh a, [$ff44]
    cp 111
    jr nz, .line
.hblank:
    ldh a, [$ff41]
    and 3
    jr nz, .hblank
    ldh a, [$ff40]
    res 4, a
    ldh [$ff40], a

    ld a, d
    cp HIGH(FRAMES)
    jr nz, .more
    ld a, e
    cp LOW(FRAMES)
    jp z, Rewind
.more:
    inc de
    ld a, [LEFT]
    dec a
    ld [LEFT], a
    jp nz, Next
    ld hl, $c006
    inc [hl]
    jr nz, .same
    inc hl
    inc [hl]
    ld a, [hld]
    ld [$3000], a
.same:
    ld a, [hl]
    ld [$2000], a
    ld hl, $4000
    ld a, PER_BANK
    ld [LEFT], a
    jp Next

FillMap:
    ld bc, $800
.loop:
    ld a, d
    ld [hli], a
    dec bc
    ld a, b
    or c
    jr nz, .loop
    ret

SECTION "Resident", ROM0[$1000]
Patterns:
    INCBIN "patterns.bin"
Palettes:
    INCBIN "palette.bin"

; `maps.bin` is appended by the packer before rgbfix validates the header.
SECTION "Boundary", ROM0[$3fff]
    db 0
