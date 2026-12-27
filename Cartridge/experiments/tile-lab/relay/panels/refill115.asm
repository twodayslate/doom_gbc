; Bank 1, replacing the row loop in fill_cache. Stack locals keep their
; original offsets. BX and BY are signed block coordinates. Level dimensions
; are bytes. Only the intersection with the map can reach the ROM reader.
DEF poll EQU $15f6
DEF scatter EQU $6a50
DEF copyROM EQU $155e
DEF multiply EQU $0f35
DEF ids EQU $d880

SECTION "Map rows",ROMX[$73d8],BANK[1]
Rows:
    ld hl,sp+24
    ld a,[hl]
    cp 8
    jp nc,$758f
    ld c,a
    ld hl,sp+4
    ld a,[hld]
    and a
    jr z,.ordered
    bit 7,[hl]
    jr z,.ordered
    ld a,c
    xor 7
    ld c,a
.ordered
    ld hl,sp+11
    ld [hl],c
    call poll
    ld hl,sp+11
    ld a,[hl]
    ld hl,sp+7
    cp [hl]
    jr nc,.directory
    ; A complete forecast row uses the same physical index as its
    ; destination, even during a bottom-up slide.
    swap a
    or $80
    ld l,a
    ld h,$d7
    ld de,ids
    REPT 15
        ld a,[hli]
        ld [de],a
        inc e
    ENDR
    ld a,[hl]
    ld [de],a
    jp .send

.directory
    ld hl,ids
    ld a,255
    REPT 16
        ld [hli],a
    ENDR
    ld hl,sp+11
    ld e,[hl]
    ld d,0
    ld hl,sp+5
    ld a,[hli]
    ld h,[hl]
    ld l,a
    add hl,de
    ld a,h
    and a
    jr nz,.send
    ld a,[$c101]
    cp l
    jr c,.send
    jr z,.send
    ld e,l                      ; Y for the row offset, D is still zero
    ld hl,sp+0
    ld a,[hli]
    ld b,[hl]
    ld c,a
    ld a,b
    and a
    jr z,.in
    inc a
    jr nz,.send
    ; Only origins -7..-1 have an in-bounds suffix.
    xor a
    sub c
    jr z,.send
    cp 8
    jr nc,.send
    ld c,0
    jr .slice
.in
    ; Left padding = 0, first block = C.
    ld a,[$c100]
    cp c
    jr c,.send
    jr z,.send
    xor a
.slice
    ld hl,sp+12
    ld [hli],a                 ; left padding
    ld [hl],c                  ; first block
    ld b,a
    ld a,8
    sub b
    ld b,a
    ld a,[$c100]
    sub c
    jr z,.send
    cp b
    jr c,:+
    ld a,b
:
    add a
    ld hl,sp+14
    ld [hl],a                  ; bytes to read
    ld a,[$c100]
    ld c,a
    ld b,0
    call multiply
    ld hl,sp+12
    ld a,[hli]
    add a
    add LOW(ids)
    ld e,a
    ld d,HIGH(ids)
    ld a,[hli]
    add c
    ld c,a
    jr nc,:+
    inc b
:
    sla c
    rl b
    ld l,[hl]
    ld h,0
    push hl
    push de
    ld de,$c110
    call copyROM
.send
    ld hl,sp+11
    ld a,[hl]
    add a
    add $a0
    ld d,a
    ld e,0
    ld a,[hl]
    swap a
    ld c,a
    ld b,$d9
    call scatter
    jp $7589
RowsEnd:
    ASSERT @ <= $7589

; A 64-byte staging buffer at D840 is now idle. Reuse it for the
; upper-bank wrapper, keeping D880..D88F for incoming IDs and leaving
; D8E0..D8E2 intact. Both the blank tile and low ROM use the same loop.
DEF upper EQU $d840
DEF copier EQU $d890
SECTION "Block source",ROMX[$6bef],BANK[1]
Source:
    add hl,bc
    res 7,h
    pop de
    jp upper
.load
    ld a,[hli]
    ld [de],a
    inc e
    dec b
    jr nz,.load
    ret
SourceEnd:
    ASSERT @ <= $6c01

SECTION "Install map copier",ROMX[$72e9],BANK[1]
Install:
    ld de,copier
    ld hl,Copy
    ld b,MapUpper-Copy
    call Source.load
    ld e,LOW(upper)
    ld b,KernelEnd-MapUpper
    call Source.load
    ld hl,$d800
    ld b,64
    ld a,255
.clear
    ld [hli],a
    dec b
    jr nz,.clear
    jr $730f
InstallEnd:
    ASSERT @ <= $730f

SECTION "Direct map copy",ROMX[$7500],BANK[1]
Copy:
    ld b,4
.loop
    ; Destination starts at x=0,8,...,56. The first row of each
    ; pair always stays in this page, even in the last block.
    REPT 2
        REPT 7
            ld a,[hli]
            ld [de],a
            inc e
        ENDR
        ld a,[hli]
        ld [de],a
        ld a,e
        add 57
        ld e,a
    ENDR
    jr nc,:+
    inc d
:
    dec b
    jr nz,.loop
    ret
MapUpper:
    ; Same ninth-bit protocol as copy_rom. Never expose a high bank to
    ; the PCM interrupt. Current bank is still the caller in FF90.
    ld a,[$b1f4]
    ld b,a
    di
    ld a,1
    ld [$3000],a
    ld a,b
    ld [$2000],a
    call copier
    ldh a,[$ff90]
    ld [$2000],a
    xor a
    ld [$3000],a
    ei
    ret
KernelEnd:
    ASSERT @ <= $7589
    ASSERT RowsEnd <= Copy
    ASSERT copier + MapUpper - Copy <= $d8e0
    ASSERT upper + KernelEnd - MapUpper <= ids
