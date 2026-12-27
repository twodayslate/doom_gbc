; Replace only the solid dry and wet strips in bank 236. Keep the
; original row scanner, mixed-neighbor key and attribute flip boundary.
DEF nextRow EQU $60fe
DEF cell EQU $60c7
DEF mixed EQU $60e0
DEF wet EQU $614f

SECTION "Dry strips", ROMX[$6115],BANK[1]
Dry:
    inc l
    ld a,[hld]
    sub 144
    jr z,DryHit
    cp 4
    jr nc,.clipped
    ld a,c
    cp 19
    jr z,DryHit
    ld bc,0
    jr mixed
.clipped
    ; Missing east tile clamps to dry, but cannot continue the run.
    jp LastDry
DryHit:
    ld a,l
    add 32
    ld [bc],a
    ld a,[de]
    ld [hl],a
    ld a,c
    cp 10
    jr c,:+
    inc h
    inc h
    set 5,[hl]
    dec h
    dec h
:
    inc e
    inc l
    inc c
    ld a,c
    cp 20
    jr c,Dry
    jr nextRow
DryEnd:
    ASSERT @ <= wet

SECTION "Wet strips",ROMX[$6155],BANK[1]
Wet:
    ; At the bottom the south bit is always wet. Elsewhere read it
    ; before east. South 0 or 1 always needs the full lookup.
    ld a,l
    cp 160
    jr nc,.east
    ld b,l
    add 32
    ld l,a
    ld a,[hl]
    ld l,b
    ld b,$d4
    sub 144
    cp 2
    jr c,.mixed
.east
    inc l
    ld a,[hld]
    cp 147
    jr z,WetHit
    sub 144
    cp 4
    jr nc,.clip
    ld a,c
    cp 19
    jr z,WetHit
.mixed
    ld bc,$0303
    jp mixed
.clip
    ld a,l
    add 33
    ld [bc],a
    ld b,3
    jp EndRun

WetHit:
    ld a,l
    add 33
    ld [bc],a
    inc e
    inc l
    inc c
    ld a,c
    cp 20
    jr c,Wet
    jp nextRow
WetEnd:
    ASSERT @ <= $619b

SECTION "Clipped dry tile", ROMX[$61c3],BANK[1]
LastDry:
    ld a,l
    add 32
    ld [bc],a
    ld a,[de]
    ld [hl],a
    ld a,c
    cp 10
    jr c,:+
    inc h
    inc h
    set 5,[hl]
    dec h
    dec h
:
    ld b,0
EndRun:
    inc e
    inc l
    inc c
    ld a,c
    cp 20
    jp z,nextRow
    jp cell
LastDryEnd:
    ASSERT @ <= $61ee
