; Only opaque terminal walls enter here. Moving shutters and intermediate
; height changes keep their existing projection paths and entry points.
DEF topY EQU $ffa0
DEF bottomY EQU $ffa1
DEF eye EQU $ffa2
DEF depth EQU $ffa3
DEF near EQU $ffa4

SECTION "Terminal projection",ROMX[$43e7],BANK[1]
Terminal:
    ; Adjacent WRAM pages share an index. Save the raw floor in B and
    ; retain C (wall material) until a plane actually needs painting.
    ldh a,[near]
    ld l,a
    ld h,$d8
    ld b,[hl]
    inc h
    ldh a,[eye]
    ld d,a
    ld a,[hl]
    sub d
    jr c,.below
    cp 40
    jr c,.project
    ld a,39
.project
    add $d4
    rra
    ld h,a
    jp Aperture
.below
    xor a
    jr .project
TerminalEnd:
    ASSERT @ <= $4405

SECTION "Terminal clip",ROMX[$4d9c],BANK[1]
Aperture:
    ; Carry from RRA selects the odd height in the projection table.
    ldh a,[depth]
    rla
    ld l,a
    ld e,[hl]
    ldh a,[topY]
    cp e
    jr nc,.floor
    push bc
    ld b,e
    ld c,0
    call $487b  ; upper clip after testing top, includes closed aperture
    pop bc
    ldh a,[eye]
    ld d,a
    ldh a,[topY]
.floor
    ; A already holds topY when there was no ceiling. Preserve it
    ; in E until the lower limit has been selected.
    ld e,a
    ld a,b
    sub d
    ld d,a
    jr c,.below
    cp 40
    jr nc,.above
.project
    add $d4
    rra
    ld h,a
    ldh a,[depth]
    rla
    ld l,a
    ld b,[hl]
    ld a,e
    cp b
    jr c,.clip
    ld b,a
.clip
    ldh a,[bottomY]
    sub b
    jr c,.short
    jr z,.short
    push bc
    ld c,d
    inc c
    inc c
    call $480f  ; floor paint after clipping, C is the unclamped biased row
    pop bc
    ldh a,[topY]
    ld e,a
    ld a,b
    sub e
    ld b,e
    jp $4d00
.short
    ; Bottom was no lower than the projected start. Recover it
    ; from the subtraction above without touching the aperture.
    add b
    sub e
    ld b,e
    jp $4d00
.below
    xor a
    jr .project
.above
    ld a,39
    jr .project
ApertureEnd:
    ASSERT @ <= $4e00

; The only branch to the deck copier is the material test in Retire.
SECTION "Ramp branch",ROMX[$4828],BANK[1]
RampBranch:
    jp z,Ramp
RampBranchEnd:

SECTION "Floor ramp address",ROMX[$4d45],BANK[1]
Ramp:
    ; The two sets of 22 rows start at $49a0 and $4b00 and never
    ; cross a page within a row. Keep that source in DE for INC E.
    add c
    add 10
    swap a
    ld c,a
    and $f0
    ld l,a
    ld a,c
    and 3
    add $49
    ld d,a
    ld a,e
    sub 12
    or l
    ld l,a
    ld h,b
    ldh a,[$ffa9]
    add e
    ld c,a
    ldh a,[$ffaa]
    adc 0
    ld b,a
    ld e,l
    ; H = 1..16 visible samples, use the last H writes.
    ld a,h
    add a
    add a
    cpl
    add LOW(LastBand + 5)
    ld l,a
    ld h,HIGH(LastBand)
    jp hl
RampEnd:
    ASSERT @ <= $4d80

SECTION "Floor ramp writes",ROMX[$5525],BANK[1]
Bands:
    REPT 15
        ld a,[de]
        ld [bc],a
        inc e
        inc bc
    ENDR
LastBand:
    ld a,[de]
    ld [bc],a
    ret
BandsEnd:
    ASSERT HIGH(Bands) == HIGH(LastBand)
    ASSERT @ <= $5580
