; The fourth byte of the column descriptor now selects its yaw offset
; in the current WRAM bank. Keep the established per-column prologue.
SECTION "Column bearing", ROMX[$40be],BANK[1]
Yaw:
    ld l,[hl]
    ld h,$d4
    ld a,[$c197]
    add [hl]
    ldh [$ffae],a
    ld l,a
    ld h,$53
    ld a,[hl]
    ldh [$ffc0],a
EnterRay:
    jp $d600
YawEnd:
    ASSERT @ <= $40d4

; Clear all eleven local profiles in three groups and a two-entry tail.
SECTION "Initialize strip state",ROMX[$5ee6],BANK[1]
Clear:
    ld hl,$d448
    ld de,5
    ld b,3
    ld a,$ff
.groups
    REPT 3
        ld [hl],a
        add hl,de
    ENDR
    dec b
    jr nz,.groups
    ld [hl],a
    add hl,de
    ld [hl],a
    jp $5600
ClearEnd:
    ASSERT @ <= $5f00
