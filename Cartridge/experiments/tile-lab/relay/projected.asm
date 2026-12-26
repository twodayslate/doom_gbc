; RGBDS banks in this object are staging sections. The postlinker checks
; and relocates each section into the existing cartridge's free areas.
SECTION "Install for each world page", ROMX[$41db], BANK[1]
Install:
    ld a,[$c2ff]
    cp 9
    jr nz,.normal
    ld hl,DispatchEnd-Dispatch
    push hl
    ld hl,$df00
    push hl
    ld de,.src
    ld bc,0
    call $155e
    ret
.src
    db 0
    dw $f200
.normal
    ld e,233
    ld hl,$6e18
    jp $3ea7
InstallEnd:
    ASSERT @ <= $4200

SECTION "Call the appropriate wall pass", ROMX[$73fc], BANK[2]
Choose:
    ld a,[$c2ff]
    cp 9
    ld e,253
    ld hl,$7b6f
    jr nz,.go
    ld e,249
    ld hl,$4000
.go
    call $3ea7
    ds $7413-@,0
ChooseEnd:

SECTION "Return from the native tile writer", ROMX[$42c0], BANK[3]
Finish:
    jp nz,$4280 ; continue the native writer without reporting a completed pass
    call Dispatch
    xor a
    ld [$4000],a
    ds $42d0-@,0
After:
    ret z
    cp $b0
    jp nz,$4172
    ret
Banks:
    INCBIN "banks.bin"
FinishEnd:
    ASSERT @ <= $4300

SECTION "Install source", ROMX[$7200], BANK[4]
LOAD "Dormant span kernel", WRAMX[$df00], BANK[2]
Dispatch:
    ld e,0
.loop
    ; Choose an orientation bank with a material offset (stride 5).
    ld h,$d4
    ld a,e
    add $e0
    ld l,a
    ld a,[hl]
    ld d,a
    and a
    ld a,EMPTY
    jr z,.ready
    ld a,e
    add $a8
    ld l,a
    ld a,[hl]
    bit 7,d
    jr z,.found
    inc a
.found
    add LOW(Banks)
    ld l,a
    ld h,HIGH(Banks)
    ld a,[hl]
.ready
    push de
    di
    ld [$2000],a
    ld a,1
    ld [$3000],a
    call Paint
    xor a
    ld [$3000],a
    ld a,249
    ld [$2000],a
    ei
    pop de
    inc e
    ld a,e
    cp 20
    jr nz,.loop
    ret
DispatchEnd:
ENDL
    ASSERT DispatchEnd <= $e000

; Each material bank carries this code at the same address. BC walks
; projected tile/attribute pairs, HL walks the active geometry samples.
SECTION "Projected post", ROMX[$5b80], BANK[5]
Paint:
    ld a,d
    and 127
    ld l,a
    ld h,$5e
    ld b,[hl]
    ld a,e
    add $c0
    ld l,a
    ld h,$d4
    ld a,[hl]
    ; Six bits of wall tangent, four world units per phase.
    and 60
    add a
    add a
    add a
    ld c,a
    jr nc,.address
    inc b
.address
    ld a,e
    add a
    add $80
    ld l,a
    ld a,[hli]
    ld h,[hl]
    ld l,a
    ld a,3
    bit 4,h
    jr z,.source
    ld a,1
.source
    ld [$4000],a
    ld d,$d0
    ; Two 4-pixel bands describe each 8-pixel cell. The packed pair
    ; selects a full strip, an edge profile, or the existing native tile.
    ; Unrolled so only row 7 carries into the next page. Every row
    ; advances C twice, including untouched cells and mixed boundaries.
    FOR y,14
        ld a,[hli]
        swap a
        or [hl]
        inc hl
        push hl
        ld l,a
        ld h,$5f
        ld a,[hl]
        and a
        jr z,.skip{d:y}
        dec a
        jr nz,.profile{d:y}
        ld a,[bc]
        ld [de],a
        inc c
        set 1,d
        ld a,[bc]
        ld [de],a
        res 1,d
        jr .advance{d:y}
.profile{d:y}
        call .edge
.skip{d:y}
        inc c
.advance{d:y}
        inc c
        pop hl
        IF y % 2 == 0
            set 5,e
        ELIF y < 13
            ld a,e
            add 32
            ld e,a
        ENDC
        IF y == 7
            inc d
        ENDC
    ENDR
    ret
.edge
    inc a
    ; Choose a contact or step overlay by depth quartile. Preserve BC.
    ld l,a
    ld h,$5e
    ld a,b
    and 24
    rrca
    rrca
    or l
    ld l,a
    ld a,[hli]
    ld [de],a
    set 1,d
    ld a,[hl]
    ld [de],a
    res 1,d
    ret
PaintEnd:
    ASSERT @ <= $5e00
