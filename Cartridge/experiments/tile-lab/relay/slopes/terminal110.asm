DEF publish EQU $446e
; Carry is clear for terminal tags FE and FF. Enter after the duplicate
; compare at $42fc so the phase routine can branch on Z immediately.
SECTION "Terminal split",ROMX[$426f],BANK[1]
Dispatch:
    cp $fe
    jp nc,$42fe
DispatchEnd:
    ASSERT @ == $4274

; The six wall stripe inks all have a low nibble of 4 or 5.
; After swapping, clearing bits 6 and 4 isolates the high nibble.
SECTION "Alternating terminal",ROMX[$496a],BANK[1]
Tail:
    and $0f
    bit 0,e
    jr z,.even
    ld [hli],a
    dec b
    jp z,publish
.even
    swap c
    res 6,c
    res 4,c
    srl b
    jr z,.last
    bit 0,b
    jr nz,.odd
.loop
    ld [hl],c
    inc l
    ld [hli],a
    dec b
.odd
    ld [hl],c
    inc l
    ld [hli],a
    dec b
    jr nz,.loop
    jp nc,publish
.last
    ld [hl],a
    jp publish
TailEnd:
    ASSERT @ <= $49a0
; Store the repeated distance with E already in A. Each group begins at
; C1B8 + 4*column, so +1 to +2 never crosses a page.
SECTION "Column distance",ROMX[$44bd],BANK[1]
Publish:
    ld a,e
    ld [hli],a
    ld [hl],d
    inc l
    ld [hli],a
    ld [hl],d
    inc c
    ld a,c
    ldh [$ffa8],a
    cp 20
    jp c,$40ac
    jp $4503
PublishEnd:
    ASSERT @ <= $44d0
