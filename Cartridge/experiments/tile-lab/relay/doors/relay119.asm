; Hangar live projection. The ray loop in v118 bypasses the two old
; stationary-ray routines at $40d4 and $414e on both subpixel passes.
; Keep its real projected intersections, including the fractional lift.
DEF origin EQU $ffb4
DEF remaining EQU $ffb3
DEF topY EQU $ffa0
DEF bottomY EQU $ffa1
DEF eye EQU $ffa2
DEF depth EQU $ffa3
DEF outLo EQU $ffa9
DEF outHi EQU $ffaa
DEF direction EQU $ffc0
DEF Profile EQU $4590
DEF Cols EQU $4578

; Closed doors have a sector in FF9D. Open crossings supply only an id
; in FFAF, and the tangent and axis still live in the preceding record.
SECTION "Leaf origin",ROMX[$40d4],BANK[1]
Select:
    ldh a,[$ffaf]
    cp $fd
    ldh a,[$ff9d]
    jr z,.sector
    ldh a,[$ffa5]
    sub 3
    ld l,a
    ld h,$d7
    ld a,[hli]
    ldh [$ffa6],a
    ld a,[hl]
    ldh [$ffa7],a
    ldh a,[$ffaf]
.sector
    ; The four panel sectors of this grid have fixed map extents.
    ; $4508 returns the low byte of the signed world-space tangent.
    ; Use the start of each physical face, reversing U on its back.
    ; Sector 68 is the unmarked brown sliding wall.
    ld c,a
    call $4508
    ld b,a
    ld a,c
    cp 68
    ld a,LOW(Profile)+100
    jp z,Picked
    ld a,c
    cp 4
    jr nz,.horizontal
    ld a,b
    sub LOW(432)     ; sector 4: Y = [432,560)
    ld b,a
    ldh a,[direction]
    rrca
    ld a,b
    jr nc,.wide
    cpl
    jr .wide
.horizontal
    cp 81
    jp z,Narrow
    ld a,b
    sub LOW(3744)    ; sector 76: X = [3744,3872)
    call Across
.wide
    and $78
    jp Lookup
SelectEnd:
    ASSERT @ <= $411d

; Keep the original sill test but remove the second pass that painted
; metal runners at a repeating 64-unit world phase.
SECTION "Horizontal door",ROMX[$42bc],BANK[1]
Across:
    ld b,a
    ldh a,[direction]
    bit 1,a
    ld a,b
    ret nz
    cpl
    ret
; A four-pixel fragment at an aperture edge never consumes its neighbor.
Half:
    bit 7,h
    jr nz,Done
    add hl,bc
Tail:
    ld a,3
    ld [de],a
    inc de
    ldh a,[remaining]
    dec a
    ldh [remaining],a
    jp nz,Loop
Done:
    ldh a,[remaining]
    ld b,a
    ldh a,[bottomY]
    sub b
    ldh [topY],a
    ret
Narrow:
    ; Sector 81 spans X = [3776,3840), aligned to a 64-unit cell.
    ld a,b
    call Across
    and $38
    or $80
Lookup:
    rrca
    rrca
    rrca
    add LOW(Cols)
    ld l,a
    ld h,$45
    ld a,[hl]
    jp Picked
AcrossEnd:
    ASSERT @ <= $42f4

; DE = destination, HL = world height above the leaf's lower edge
; at the first band center. BC = negative step in quarter world units.
SECTION "Draw pairs",ROMX[$414e],BANK[1]
Loop:
    bit 7,h
    jp nz,Done
    ldh a,[remaining]
    dec a
    jp z,Half
    add hl,bc
    bit 7,h
    jp nz,Tail
    ld a,15
    ld [de],a
    inc e
    ; Select from the lower half of each pair. Eight world units
    ; correspond to 32 quarter units. Rows 9 and up share one finish.
    push hl
    ld a,l
    and $e0
    or h
    rlca
    rlca
    rlca
    cp 10
    jr c,:+
    ld a,9
:
    ld l,a
    ldh a,[origin]
    add l
    ld l,a
    ld h,$45
    ld a,[hl]
    pop hl
    cp 4
    jp c,Thin
Emit:
    ld [de],a
    inc de
    add hl,bc
    ldh a,[remaining]
    sub 2
    jp Advance
LoopEnd:
    ASSERT @ <= $418d

SECTION "Shared entry",ROMX[$4573],BANK[1]
Entry:
    push af
    push bc
    jp Select
EntryEnd:
    ASSERT @ == Cols

; Same camera height, first sample and aperture bounds as v118. The
; horizontal origin is specific to every ray, even for a front-on view.
SECTION "Door projection",ROMX[$45fe],BANK[1]
Picked:
    ldh [origin],a
    pop bc
    pop af
Project:
    ld c,a
    ldh a,[eye]
    add 14
    sub c
    add a
    add a
    add a
    add 41
    sub b
    ld e,a
    add a
    sbc a,a
    ld d,a
    sla e
    rl d
    sla e
    rl d
    ldh a,[depth]
    or $80
    ld l,a
    ld h,$54
    ld c,[hl]
    ld l,c
    ld h,0
    ld b,h
    add hl,hl
    add hl,bc
    add hl,hl
    add hl,hl
    add hl,bc
    ld a,c
    srl a
    add l
    ld l,a
    jr nc,:+
    inc h
:
    add hl,de
    ldh a,[topY]
    ld e,a
    xor a
    sub c
    ld c,a
    ld b,$ff
    ld a,e
    and a
    jr z,.start
.skip
    add hl,bc
    dec a
    jr nz,.skip
.start
    ldh a,[bottomY]
    sub e
    ret z
    ldh [remaining],a
    ldh a,[outLo]
    add e
    ld e,a
    ldh a,[outHi]
    adc 0
    ld d,a
    bit 0,e
    jp nz,Half
    jp Loop
Advance:
    ldh [remaining],a
    jp nz,Loop
    jp Done
ProjectEnd:
    ASSERT @ <= $4665

; A two-band tile spans 2*step quarter units. For a thin seam, only
; emit the row that crosses the feature's lower boundary. If the next
; complete tile still lies in the same 8-unit cell, use its backing.
; The v110 publisher jumps to $4503, bypassing this v90 epilogue.
SECTION "Thin trim",ROMX[$44dc],BANK[1]
Thin:
    ld b,a
    ld a,l
    and 31
    srl a
    add c
    ld a,b
    ld b,$ff
    jp nc,Emit
    cp 3
    ld a,4
    jp nz,Emit
    inc a
    jp Emit
ThinEnd:
    ASSERT @ <= $4503
