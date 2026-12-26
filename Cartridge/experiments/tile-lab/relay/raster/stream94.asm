; First-mission grid only. HRAM and the four-byte ray record retain the
; existing layout. All continuation addresses refer to the pinned posts ROM.
DEF topY EQU $ffa0
DEF bottomY EQU $ffa1
DEF eye EQU $ffa2
DEF depth EQU $ffa3
DEF near EQU $ffa4
DEF cursor EQU $ffa5
DEF axis EQU $ffa6
DEF offset EQU $ffa7
DEF column EQU $ffa8
DEF outLo EQU $ffa9
DEF outHi EQU $ffaa
DEF correction EQU $ffab
DEF angle EQU $ffae
DEF far EQU $ffaf
DEF direction EQU $ffc0
DEF hit EQU $ff9c
DEF activeDoor EQU $c1b1

SECTION "Ray setup",ROMX[$40ac],BANK[1]
Setup:
    ; A cache hit can redirect this canvas pointer. The next post
    ; reloads its own destination, so no cursor goes on the stack.
    ldh a,[column]
    add $c0
    ld c,a
    add a
    ld l,a
    ld h,$55
    ld a,[hli]
    ldh [outLo],a
    ld a,[hl]
    ldh [outHi],a
    ; The first page is the leftmost column. The ten pages are
    ; reflected in the second half of the screen.
    ld l,c
    ld a,[hl]
    ldh [correction],a
    set 5,l
    ld a,[$c197]
    add [hl]
    ldh [angle],a
    ld l,a
    ld a,2
    ld [$4000],a
    ld h,$a3
    ld a,[hl]
    ldh [direction],a
    ld a,[$d554]
    and a
    jr z,Fetch
    ds $40da-@,0
SetupEnd:
    ASSERT @ <= $40da

; The entry guard in bank 20 already installed the grid kernel at D600.
; Keep the stationary heading cache and its epoch/invalidation rules.
SECTION "Direct fetch",ROMX[$4117],BANK[1]
Fetch:
    call $d600
    jp $414e
FetchEnd:
    ASSERT @ <= $414e

SECTION "Projected distance",ROMX[$419f],BANK[1]
Distance:
    ; Intermediate crossings only use distance and sector. Do not
    ; copy two extra bytes into HRAM on every open portal.
    ld h,$d7
    ldh a,[cursor]
    ld l,a
    ld a,[hli]
    ld e,a
    inc l
    inc l
    ld a,[hli]
    ldh [far],a
    ld c,a
    ld a,l
    ldh [cursor],a
    ldh a,[correction]
    ld h,a
    ld l,e
    ld a,[hl]
    ldh [depth],a
    ld a,c
    cp $fd
    jr nc,.terminal
    ; HL points at the near ceiling and C names the next sector.
    ldh a,[near]
    ld e,a
    ld l,a
    ld h,$d9
    ld b,[hl]
    ld l,c
    ld a,[hl]
    cp b
    jr nz,.changed
    dec h
    ld a,[hl]
    ld l,e
    ld b,[hl]
    sub b
    ld l,c
    jp nz,$4214
    ld a,c
    ldh [near],a
    jr $419f
.changed
    ld l,e
    jr $41ec
.terminal
    ldh a,[cursor]
    sub 3
    ld l,a
    ld h,$d7
    ld a,[hli]
    ldh [axis],a
    ld a,[hl]
    ldh [offset],a
    ld a,c
    jp $426f
DistanceEnd:
    ASSERT @ <= $41ec

SECTION "Wall metadata",ROMX[$447c],BANK[1]
Metadata:
    ; Each axis has a page, each orientation has half a page. Values
    ; already include the five-page stride used by the tile packer.
    ldh a,[axis]
    and a
    ld h,$7e
    ldh a,[direction]
    jr z,.x
    inc h
    rrca
.x
    rrca
    ldh a,[near]
    jr nc,.front
    set 7,a
.front
    ld l,a
    ld e,[hl]
    ldh a,[column]
    add $a8
    ld l,a
    ld h,$d4
    ld [hl],e
    add 24
    ld l,a
    ldh a,[far]
    inc a
    jr nz,.partial
    ldh a,[hit]
    ld [hl],a
    set 5,l
    ldh a,[axis]
    swap a
    rrca
    ld b,a
    ldh a,[depth]
    or b
    ld [hl],a
    jr .distance
.partial
    call $4508
    ld [hl],a
    set 5,l
    ld [hl],0
.distance
    ; Duplicate the same 16-bit world depth into both sprite samples.
    ldh a,[depth]
    add a
    ld l,a
    ld h,$69
    ld a,[hli]
    ld e,a
    ld d,[hl]
    ldh a,[column]
    add a
    add a
    add $b8
    ld l,a
    ld a,$c1
    adc 0
    ld h,a
    ld a,e
    ld [hli],a
    ld a,d
    ld [hli],a
    ld a,e
    ld [hli],a
    ld [hl],d
    jp $44f9
MetadataEnd:
    ASSERT @ <= $44ee

; A rise can close the opening before the stream terminator. Preserve
; this portal's direction and texture phase for the material writer.
SECTION "Exhausted portal",ROMX[$411d],BANK[1]
Closed:
    ldh a,[cursor]
    sub 3
    ld l,a
    ld h,$d7
    ld a,[hli]
    ldh [axis],a
    ld a,[hl]
    ldh [offset],a
    jp $446e
ClosedEnd:
    ASSERT @ <= $414e
