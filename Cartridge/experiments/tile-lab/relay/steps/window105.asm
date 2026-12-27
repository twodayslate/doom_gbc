; Load the ordinary strided copier plus an upper-bank wrapper in the same
; WRAM7 scratch. This region is already dead when walk actions are rebuilt.
DEF rows EQU $d890
DEF wrapper EQU rows + ($6c26-$6c01)
SECTION "Window kernels", ROMX[$72e9], BANK[1]
Install:
    ld de,rows
    ld hl,$6c01
    ld b,$6c26-$6c01
    call Source.copy
    ld hl,Upper
    ld b,UpperLimit-Upper
    call Source.copy
    ld hl,$d800
    ld b,64
    ld a,$ff
.empty
    ld [hli],a
    dec b
    jr nz,.empty
    jr $730f
InstallEnd:
    ASSERT @ <= $730f

; HL descriptor, BC block offset, destination saved on the stack. The
; upper-bank flag belongs to bit 15. Add before removing it, as in copy_rom.
SECTION "Upper block jump", ROMX[$6bef], BANK[1]
Source:
    add hl,bc
    res 7,h
    pop de
    jp wrapper
.copy
    ld a,[hli]
    ld [de],a
    inc e
    dec b
    jr nz,.copy
    ret
SourceEnd:
    ASSERT @ <= $6c01

; Row numbers are 0..7. The resident address is $d900 + row*16.
; The prediction prefix has already been range checked (0..8).
SECTION "Resident row and bank wrapper", ROMX[$749e], BANK[1]
Resident:
    ld hl,sp+12
    ld a,[hl]
    swap a
    ld c,a
    ld hl,sp+22
    ld [hli],a
    ld [hl],$d9
    ld hl,sp+11
    ld a,[hl]
    ld hl,sp+7
    cp [hl]
    jr nc,$74f8
    set 7,c
    ld b,$d7
    ld de,16
    push de
    ld de,$d880
    call $10c6
    jp $74e8
Upper:
    ; Runs at wrapper with SVBK=7. The data-bank byte is from the
    ; descriptor. As in copy_rom, prevent PCM from changing MBC5 bit 8
    ; between mapping and restoration. One pass, no $d840 staging.
    ld a,[$b1f4]
    ld b,a
    di
    ld a,1
    ld [$3000],a
    ld a,b
    ld [$2000],a
    call rows
    ldh a,[$ff90]
    ld [$2000],a
    xor a
    ld [$3000],a
    ei
    ret
UpperLimit:
    ASSERT wrapper + UpperLimit - Upper <= $d8e0
ResidentEnd:
    ASSERT @ <= $74e8

; Enter after the original signed lower_bound, with SP+3 = end and
; SP+11 = first record. For legal cache origins the first row is at
; least cy+1. Stop as soon as y-cy exceeds 62. X must be in 1..62.
; Count stays 16-bit as in the native loop.
SECTION "Window scan", ROMX[$635d], BANK[1]
Windows:
    ld hl,sp+3
    ld a,[hli]
    ld d,[hl]
    ld e,a
    ld hl,sp+11
    ld a,[hli]
    ld h,[hl]
    ld l,a
.next
    ld a,l
    sub e
    ld a,h
    sbc d
    jp nc,$643e
    push de
    ld a,[$c188]
    ld d,a
    ld a,[hli]
    sub d
    ld c,a
    ld a,[$c189]
    ld d,a
    ld a,[hli]
    sbc d
    jr nz,.stop
    ld a,c
    cp 63
    jr nc,.stop

    ld a,[$c186]
    ld d,a
    ld a,[hli]
    sub d
    ld b,a
    ld a,[$c187]
    ld d,a
    ld a,[hli]
    sbc d
    jr nz,.advance
    ld a,b
    dec a
    cp 62
    jr nc,.advance

    push hl
    ld l,c
    ld h,0
    REPT 6
        add hl,hl
    ENDR
    ld e,b
    ld d,$a0
    add hl,de
    ld a,[hl]
    inc a
    jr nz,.skip
    ld b,h
    ld c,l
    ld hl,sp+17
    ld a,[hli]
    ld e,a
    ld d,[hl]
    dec hl
    inc [hl]
    jr nz,.write
    inc hl
    inc [hl]
.write
    ld hl,$da00
    add hl,de
    ld [hl],c
    inc h
    ld [hl],b
    inc h
    pop de
    ld a,[de]
    ld [hl],a
    ld h,d
    ld l,e
    jr .advance
.skip
    pop hl
.advance
    inc hl
    pop de
    jr .next
.stop
    pop de
    jp $643e
WindowsEnd:
    ASSERT @ <= $643e
