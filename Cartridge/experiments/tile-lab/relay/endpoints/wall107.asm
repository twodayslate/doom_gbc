; A terminal wall keeps the open top in E. Clamping the projected floor
; to E is rare. Keep the direct fallthrough for an exposed wall and let
; closed apertures rejoin before computing the bottom span.
SECTION "Terminal floor",ROMX[$4dc5],BANK[1]
TerminalFloor:
    ld b,[hl]
    ld a,e
    cp b
    jr nc,.clamp
.clip
    ldh a,[$ffa1]
    sub b
    jr c,.short
    jr z,.short
    push bc
    push de
    ld c,d
    inc c
    inc c
    call $480f
    pop de
    pop bc
    ld a,b
    sub e
    jp $4d00
.short
    add b
    sub e
    jp $4d00
TerminalFloorEnd:
    ASSERT @ <= $4de6
; Leave $4de6 through $4dec for the original height saturation branches.
SECTION "Closed aperture",ROMX[$4ded],BANK[1]
TerminalFloor.clamp:
    ld b,a
    jr TerminalFloor.clip
ClampEnd:
    ASSERT @ <= $4e00
