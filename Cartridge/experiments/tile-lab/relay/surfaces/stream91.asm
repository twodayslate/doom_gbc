; Optional wall detail. Keys have bit 7 set and are never written to VRAM.
; The 20-column grid's WRAM kernel ends before the per-page scratch below.
DEF Count EQU $d6b1
DEF Pending EQU $d6b2
DEF PageOffset EQU $d6ba
DEF SlotMap EQU $d6c0
DEF LimitCheck EQU $d602
DEF PoolSize EQU $d5ef
DEF DoFarCall EQU $3ea7

SECTION "Resolve detail", ROMX[$4500], BANK[2]
Reset:
    ld a,[LimitCheck]
    cp 20
    ret nz
    ldh a,[$ff70]
    and 1
    rlca
    rlca
    rlca
    ld [PageOffset],a
    xor a
    ld [Count],a
    ld hl,SlotMap
    REPT 64
        ld [hli],a
    ENDR
    ret

; A = $c0 + key. The initial tile ID is already stored.
; Return a real attribute even on other levels and on overflow.
Resolve:
    push hl
    ld c,a
    ld b,$46
    ld a,[LimitCheck]
    cp 20
    jr nz,.fallback
    ld h,HIGH(SlotMap)
    ld l,c
    ld a,[hl]
    and a
    jr nz,.have
    ld a,[Count]
    cp LIMIT
    jr nc,.fallback
    push bc
    ld b,a
    add LOW(Pending)
    ld l,a
    ld [hl],c
    ld a,[PageOffset]
    add b
    ld l,a
    ld h,$47
    ld a,[hl]
    ld hl,Count
    inc [hl]
    pop bc
    ld l,c
    ld [hl],a
.have
    res 1,d
    ld [de],a
    set 1,d
    inc b
.fallback
    ld a,[bc]
    pop hl
    ret
ResolverEnd:
    ASSERT @ <= $46c0

SECTION "Submit", ROMX[$41c7], BANK[3]
Submit:
    ld e,236
    ld hl,$73e6
    call DoFarCall
    ld a,[$c2ff]
    cp 9
    jp nz,$7b7f
    ld a,[LimitCheck]
    cp 20
    jp nz,$7b7f
    ld a,[Count]
    ld [PoolSize],a
    and a
    jr z,.empty
    ld e,116
    ld hl,Stage
    call DoFarCall
.empty
    ld a,$ff
    ld [$d217],a
    jp $7b90
SubmitEnd:
    ASSERT @ <= $4200

SECTION "Stage masks", ROMX[$5200], BANK[4]
Stage:
    ld hl,Pending
    ld de,$d400
    ld a,[Count]
    ld b,a
.next
    ld a,[hli]
    push hl
    swap a
    ld h,a
    and $f0
    ld l,a
    ld a,h
    and 15
    add $48
    ld h,a
    REPT 16
        ld a,[hli]
        ld [de],a
        inc e
    ENDR
    pop hl
    dec b
    jr nz,.next
    ret
StageEnd:
    ASSERT @ <= $5400
