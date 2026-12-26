; Measurement ROM only, pinned to the local v90 build. The shared map
; lookup never selects bank-zero palette 4 (reserved for HUD/controls).
; Its two otherwise dead pages store this routine and its directory.
SECTION "Jump", ROMX[$4000], BANK[1]
    jp Cache
SECTION "Trial", ROMX[$443b], BANK[1]
Cache:
    ld a,[$c196]
    and a
    jr nz,.miss
    ld hl,$503b
    ld b,21
.scan
    push hl
    ld de,$c182
    ld c,4
.xy
    ld a,[de]
    cp [hl]
    jr nz,.reject
    inc hl
    inc de
    dec c
    jr nz,.xy
    FOR reg, 0, 4
        IF reg==0
            ld a,[$c197]
        ELIF reg==1
            ld a,[$c1af]
        ELIF reg==2
            ld a,[$c2d9]
        ELSE
            ld a,[$c521]
        ENDC
        cp [hl]
        jr nz,.reject
        inc hl
    ENDR
    pop de
    ld a,[hli]
    ld c,a
    ld b,[hl]
    inc hl
    push hl
    ; Two 85-byte passes fit in the dead deck scratch DE60:DEFF.
    ld de,$c500
    call Heights
    jr nz,.discard
    ld de,$c501
    call Heights
    jr nz,.discard
    pop hl
    ld a,[hli]
    ld b,[hl]
    ld c,a
    ld de,$d000
    call Plane
    ld de,$d200
    call Plane
    ; Lighting was baked into this projection. Neutralize just palette 5.
    ; Reset the sector light tag so a later miss can relight as usual.
    ld a,[$c2fb]
    or a
    ret z
    xor a
    ld [$c2fb],a
    ld a,$a8
    ldh [$ff68],a
    ld hl,BaseLight
    ld b,8
.light
    ldh a,[$ff41]
    bit 1,a
    jr nz,.light
    ld a,[hli]
    ldh [$ff69],a
    dec b
    jr nz,.light
    ret
.reject
    pop hl
    ld de,12
    add hl,de
    dec b
    jr nz,.scan
.miss
    ld hl,$d000
    jp $4003
.discard
    pop hl
    jr .miss
Heights:
    push de
    push bc
    ld hl,85
    push hl
    ld hl,$de60
    push hl
    ld de,Upper
    call $1516
    pop hl
    ld bc,85
    add hl,bc
    ld b,h
    ld c,l
    pop hl
    push bc
    ld de,$de60
    ld bc,8
.compare
    ld a,[de]
    cp [hl]
    jr nz,.end
    add hl,bc
    inc de
    ld a,e
    cp $b5
    jr nz,.compare
.end
    pop bc
    ret
Plane:
    ld a,14
.row
    push af
    push bc
    push de
    ld hl,20
    push hl
    push de
    ld de,Upper
    call $1516
    pop hl
    ld de,32
    add hl,de
    ld d,h
    ld e,l
    pop hl
    ld bc,20
    add hl,bc
    ld b,h
    ld c,l
    pop af
    dec a
    jr nz,.row
    ret
Upper:
    db 242,0,$c0
BaseLight:
    dw 2*1057,4*1057,6*1057,9*1057
CacheEnd:
    ASSERT CacheEnd <= $453b
