; Link into the v99 secondary grid bank (115). Addresses shared with
; gameplay and the column probes stay fixed.
DEF topY EQU $ffa0
DEF bottomY EQU $ffa1
DEF eye EQU $ffa2
DEF depth EQU $ffa3
DEF near EQU $ffa4
DEF axis EQU $ffa6
DEF offset EQU $ffa7
DEF outLo EQU $ffa9
DEF outHi EQU $ffaa
DEF direction EQU $ffc0
DEF edgeY EQU $ff9c

DEF publish EQU $446e
DEF project EQU $43e7

; A is the terminal sector. Save the unmasked phase for the material
; writer, even for a distant wall that gets a constant ink.
SECTION "Wall reuse",ROMX[$42fc],BANK[1]
Phase:
    cp $fe
    jr z,.void
    ldh a,[axis]
    and a
    ldh a,[direction]
    jr nz,.vertical
    rrca
    rrca
    ldh a,[offset]
    jr nc,.plainX
    cpl
.plainX
    ld b,a
    ldh a,[$ffad]
    add b
    ldh [edgeY],a
    ld b,a
    ldh a,[depth]
    cp 55
    jr nc,.farX
    ld a,b
    and 63
    jr .lookup
.farX
    ld c,4
    cp 68
    jr c,.probe
.void
    ld c,$34
    jr .probe
.vertical
    rrca
    ldh a,[offset]
    jr nc,.plainY
    cpl
.plainY
    ld b,a
    ldh a,[$ffac]
    add b
    ldh [edgeY],a
    ld b,a
    ldh a,[depth]
    cp 55
    jr c,.local
    ld c,5
    cp 68
    jr c,.probe
    ld c,$35
    jr .probe
.local
    ld a,b
    and 63
    or 64
.lookup
    ld l,a
    ld h,$54
    ld c,[hl]
.probe
    ; The only legal 28-band opening is [0, 28).
    ld hl,bottomY
    ld a,[hld]
    sub [hl]
    cp 28
    jp nz,project
    ldh a,[near]
    ld l,a
    ld h,$49
    ld a,[hl]
    inc a
    jp z,project

    ; Each slot is 32-byte aligned. Its first four bytes hold the key.
    ; The tag at A300 + slot is zero for an empty slot. B keeps the
    ; old tag live through a mismatch, no saved pointer on the stack.
Lookup:
    ld a,1
    ld [$4000],a
    ; H is still the material page. Mix depth with a per-ink
    ; displacement to spread neighboring walls over the 64 slots.
    ld a,c
    swap a
    add $15
    ld l,a
    ldh a,[depth]
    add [hl]
    and 63
    ld e,a
    ld d,$a3
    swap a
    rlca
    ld h,a
    and $e0
    ld l,a
    ld a,h
    and 7
    add $b4
    ld h,a
    ld a,[de]
    and a
    jr z,.install
    ld b,a
    ld a,[hli]
    cp c
    jr nz,.miss
    ldh a,[depth]
    cp [hl]
    jr nz,.miss
    inc l
    ldh a,[near]
    cp [hl]
    jr nz,.miss
    inc l
    ldh a,[eye]
    cp [hl]
    jr nz,.miss
    inc l
.hit
    ld a,[$a340]
    ld [de],a
    ld a,l
    ldh [outLo],a
    ld a,h
    ldh [outHi],a
    jp publish
.miss
    ld a,[$a340]
    cp b
    jr z,.private
    ld a,l
    and $e0
    ld l,a
.install
    ld a,c
    ld [hli],a
    ldh a,[depth]
    ld [hli],a
    ldh a,[near]
    ld [hli],a
    ldh a,[eye]
    ld [hli],a
    ld a,[$a340]
    ld [de],a
    ld a,l
    ldh [outLo],a
    ld a,h
    ldh [outHi],a
    jr project
.private
    ld a,3
    ld [$4000],a
    jr project
PhaseEnd:
    ASSERT @ <= project

; The 85 sector flags end at $4955. Swapping the nibbles puts all
; eight ink keys within a 21 byte window after the flags. Each
; displacement is 27 * swapped ink, modulo 64.
SECTION "Slot displacement",ROMX[$4955],BANK[1]
Seeds:
    db 0,27,0,17,0,7       ; 04,14,24,34,44,54
    ds 10,0
    db 48,11,0,1,28        ; 05,15,25,35,45
SeedsEnd:
    ASSERT @ <= $49a0
