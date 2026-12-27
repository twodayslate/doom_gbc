; Bank 241 video_objects, WRAM5 selected. C holds the page (0/1).
; The two VRAM slots have separate OAM templates and pose/drop tags.
DEF Dest EQU $c282
DEF Sway EQU $da87
DEF Poses EQU $da85
DEF Drops EQU $da88
DEF Width EQU $dd5c

SECTION "Check both weapon slots", ROMX[$6300], BANK[1]
Choose:
    ld hl,sp+63
    ld d,[hl]                 ; pose index
    inc hl
    ld e,[hl]                 ; clipped rows
    ld a,[Dest]
    ld b,a
    ld c,0
    and a
    jr nz,.first
    inc c
.first
    call Tagged
    jr z,.current
    ld a,c
    xor 1
    ld c,a
    call SetDest
    call Tagged
    jp nz,LoadWeapon
    jr .restore
.current
    call SetDest
    cp b
    jr nz,.restore
    ld hl,sp+65
    ld a,[Sway]
    cp [hl]
    jr nz,.restore
    ld [hl],0                 ; previous OAM already includes sway
    call Layout
    ld a,[hli]
    ld b,a
    ld a,[hl]
    jp FinishGun
.restore
    call Layout
    ld a,[hli]
    ld b,a
    ld a,[hl]
    ld [Width],a
    dec h
    ld l,0
    ld de,$c000
    call CopyEntries
    jp Record
Tagged:
    ld a,LOW(Poses)
    add c
    ld l,a
    ld h,HIGH(Poses)
    ld a,[hl]
    cp d
    ret nz
    ld a,LOW(Drops)
    add c
    ld l,a
    ld a,[hl]
    cp e
    ret
SetDest:
    ld a,c
    dec a
    and 48
    ld [Dest],a
    ret
Layout:
    ld hl,$da80
    ld a,c
    and a
    ret z
    ld h,$d7
    ret
CopyEntries:
    ld a,b
    and a
    ret z
    ; 4 bytes per visible strip, at most 20. Both bases are aligned.
    ld c,b
.copy
    REPT 4
        ld a,[hli]
        ld [de],a
        inc e
    ENDR
    dec c
    jr nz,.copy
    ret
ChooseEnd:
ASSERT ChooseEnd <= $63d3

; Keep the bank-aware get_gun / put_weapon calls in the original image.
DEF LoadWeapon EQU $63d3
SECTION "Remember weapon layout", ROMX[$63ec], BANK[1]
Remember:
    ld b,a
    ld c,0
    ld a,[Dest]
    and a
    jr nz,.page
    inc c
.page
    ld hl,sp+63
    ld d,[hl]
    inc hl
    ld e,[hl]
    ld a,LOW(Poses)
    add c
    ld l,a
    ld h,HIGH(Poses)
    ld [hl],d
    ld a,LOW(Drops)
    add c
    ld l,a
    ld [hl],e
    call Layout
    ld [hl],b
    inc l
    ld a,b
    and a
    jr z,.empty
    ld a,[$dd58]
.empty
    ld [hl],a
    ld [Width],a
    dec h
    ld d,h
    ld e,0
    ld hl,$c000
    call CopyEntries
Record:
    ld hl,sp+65
    ld a,[hl]
    ld [Sway],a
    ld a,[Width]
FinishGun:
    ld [Width],a
    ld hl,sp+63
    ld a,[hl]
    ld [$c24f],a
    ld hl,sp+42
    ld [hl],b
    ld a,b
    and a
    jp z,$648e
    ld hl,sp+65
    ld a,[hl]
    and a
    jp z,$648e
    ld c,a
    ld hl,$c001
.shift
    ld a,[hl]
    add c
    ld [hl],a
    inc l
    inc l
    inc l
    inc l
    dec b
    jr nz,.shift
    jp $648e
RememberEnd:
ASSERT RememberEnd <= $648e

; The linker verifies these strip counts against all 48 far pointers.
; put_weapon is called directly from video_objects after the 2-byte
; return address and four bytes of local storage below the caller.
SECTION "Weapon strip counts", ROMX[$6390], BANK[1]
Counts:
    ds 48
CountsEnd:
SECTION "Fetch strip count", ROMX[$46c2], BANK[1]
Count:
    ld hl,sp+69
    ld a,[hl]
    add LOW(Counts)
    ld l,a
    ld h,HIGH(Counts)
    ld a,[hl]
    ld hl,sp+0
    ld [hl],a
    jr $46d4
CountEnd:
ASSERT CountEnd <= $46d4

; Zero two bytes per hidden row, backwards from the end of the strip.
SECTION "Clip gun", ROMX[$4694], BANK[1]
Clip:
    jp ClearRows
ClipEnd:
SECTION "Clear rows", ROMX[$6454], BANK[1]
ClearRows:
    dec hl
    srl c
.loop
    ld [hld],a
    ld [hld],a
    dec c
    jr nz,.loop
    pop hl
    jp $469a
ClearRowsEnd:
