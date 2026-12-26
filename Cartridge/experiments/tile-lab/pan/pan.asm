; Move a 160-pixel window by two pixels per refresh over a circular strip.
; A world column lives in VRAM column x mod 32. The strip repeats every 80
; tiles, so the physical SCX offset advances 128 pixels on every revolution.
DEF FRAME_ID EQU $c000
DEF SPEED EQU $c002
DEF OVERRUN EQU $c003
DEF POST_LY EQU $c004
DEF VIEW_SCX EQU $c005

MACRO TRANSFER
    ld a, h
    ldh [$ff51], a
    ld a, l
    ldh [$ff52], a
    ld a, \1
    ldh [$ff53], a
    xor a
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

    ; Preload just the initial viewport while LCD is off.
    ld hl, Strip
    ld b, 0
.prime:
    call StreamColumn
    ld a, b
    cp 20
    jr nz, .prime
    ld de, 1
    ld a, $fe
    ldh [$ff43], a
    ld a, $81
    ldh [$ff40], a
Next:
    ldh a, [$ff44]
    cp 144
    jr nz, Next
    ldh a, [$ff43]
    add 2
    ldh [$ff43], a
    and 7
    call z, StreamColumn
    ld a, $91
    ldh [$ff40], a
    ldh a, [$ff44]
    ld [POST_LY], a
    cp 144
    jr nc, .visible
    ld a, 1
    ld [OVERRUN], a
.visible:
    ldh a, [$ff44]
    cp 2
    jr nz, .visible
    ld a, e
    ld [FRAME_ID], a
    ld a, d
    ld [FRAME_ID+1], a
    ldh a, [$ff43]
    ld [VIEW_SCX], a
    ld a, [POST_LY]
    ld [$c006], a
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
    inc de
    ld a, d
    cp HIGH(321)
    jr nz, Next
    ld a, e
    cp LOW(321)
    jr nz, Next
    ld de, 1
    jr Next

; B is the next destination column. HL is the strip pointer in ROM.
StreamColumn:
    push de
    ld c, 0
.plane:
    ld a, c
    ldh [$ff4f], a
    ld d, $98
    ld e, b
    REPT 14
        ld a, [hli]
        ld [de], a
        ld a, e
        add 32
        ld e, a
        jr nc, :+
        inc d
:
    ENDR
    inc c
    ld a, c
    cp 2
    jp nz, .plane
    ld a, b
    inc a
    and 31
    ld b, a
    ld a, h
    cp HIGH(StripEnd)
    jr nz, .done
    ld a, l
    cp LOW(StripEnd)
    jr nz, .done
    ld hl, Strip
.done:
    pop de
    ret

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

SECTION "Panorama", ROMX[$4000], BANK[1]
Strip:
    INCBIN "strip.bin"
StripEnd:
    ASSERT StripEnd - Strip == 80 * 14 * 2
