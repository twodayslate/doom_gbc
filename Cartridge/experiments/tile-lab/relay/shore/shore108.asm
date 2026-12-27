; The assembler places these regions independently so each can be timed
; against the original row scan, phase tables and mixed-edge lookup.
DEF ResetRow EQU $6076
DEF Resolve EQU $61fc

SECTION "Sky",ROMX[$602f],BANK[1]
Sky:
    push de
    ld hl,$d000
    ld de,$598b
    ld b,148
.loop
    REPT 4
        ld a,[hl]
        cp b
        jr nz,:+
        ld a,[de]
        ld [hl],a
:
        inc l
        inc e
    ENDR
    ld a,l
    cp 52
    jr z,.zero
    cp 20
    jr nz,.loop
    jp Restore
.zero
    ld hl,$d400
    ld a,255
    ld b,5
.clear
    REPT 4
        ld [hli],a
    ENDR
    dec b
    jr nz,.clear
    ASSERT @ == $6072
SkyEnd:

SECTION "Second sky row",ROMX[$61ee],BANK[1]
Restore:
    ld l,32
    ld e,$ab
    jp Sky.loop
RestoreEnd:
    ASSERT @ <= Resolve

SECTION "Shoreline runs",ROMX[$60bf],BANK[1]
Found:
    ; HL addresses the tile, DE the floor sample. A mixed edge expects
    ; B = west, C = center, each biased by 144. Inside a solid run BC
    ; instead points at the history byte for this column ($d400 + x).
    ; Its value encodes the next row and the low bit of the center tile.
    ; The scan leaves HL one byte beyond the first live cell. A skipped
    ; prefix consists entirely of non-markers, so west starts invalid.
    dec l
    ld a,l
    and 31
    add e
    ld e,a
    ld b,$ff
.cell
    ld a,[hl]
    sub 144
    ld c,a
    cp 4
    jp nc,.plainCell
    ; West is the original tile index, even if already replaced in WRAM.
    cp b
    jr z,.class
    ld a,b
    cp 4
    jr c,.mixed
    ld a,c
.class
    and a
    jr z,.dry
    cp 3
    jr z,.wet
.mixed
    call Resolve
    jr nz,.next
    ld a,[de]
    ld [hl],a
    ld a,l
    and 31
    cp 10
    jr c,.next
    inc h
    inc h
    set 5,[hl]
    dec h
    dec h
.next
    ld b,c
    inc e
    inc l
    ld a,l
    and 31
    cp 20
    jr c,.cell
.end
    ; DE starts at $59CB + 192*phase + 32*row. The latest possible
    ; low byte is $EB, so only the padding can cross a page.
    ld a,e
    add 12
    ld e,a
    jr nc,:+
    inc d
:
    ld a,l
    add 12
    ld l,a
    cp 192
    jp c,ResetRow
    ret

.dry
    ld a,l
    and 31
    ld c,a
    ld b,$d4
.dryRun
    inc l
    ld a,[hl]
    dec l
    cp 144
    jr z,.dryHit
    ; A missing neighbor, including the one beyond x=19, clamps
    ; to the current cell. A genuine transition needs the full key.
    sub 144
    cp 4
    jr nc,.dryHit
    ld a,c
    cp 19
    jr z,.dryHit
    ld bc,0
    jr .mixed
.dryHit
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
    jr z,.end
    ; A clipped edge can be drawn dry but cannot extend the run.
    ld a,[hl]
    cp 144
    jr z,.dryRun
    ld b,0
    jp .cell

.wet
    ld a,l
    and 31
    ld c,a
    ld b,$d4
.wetRun
    inc l
    ld a,[hl]
    dec l
    cp 147
    jr z,.south
    sub 144
    cp 4
    jr nc,.south
    ld a,c
    cp 19
    jr nz,.wetBreak
.south
    ld a,l
    cp 160
    jr nc,.wetHit
    add 32
    ld l,a
    ld a,[hl]
    ld b,a
    ld a,l
    sub 32
    ld l,a
    ld a,b
    ld b,$d4
    ; Only a south tile of 0 or 1 can change a wet interior.
    sub 144
    cp 2
    jr c,.wetBreak
.wetHit
    ld a,l
    add 33
    ld [bc],a
    inc e
    inc l
    inc c
    ld a,c
    cp 20
    jp z,.end
    ld a,[hl]
    cp 147
    jr z,.wetRun
    ld b,3
    jp .cell
.wetBreak
    ld bc,$0303
    jp .mixed
.plainCell
    ; Process runs of plain floor without returning to the wet/dry
    ; dispatcher for each tile. Preserve the invalid west sentinel.
    ld b,$ff
    ld a,l
    and 31
    ld c,a
.plainTest
    ld a,[hl]
    sub 144
    cp 4
    jp c,.cell
    jr nz,.advance
    ld a,[de]
    ld [hl],a
    ld a,c
    cp 10
    jr c,.advance
    inc h
    inc h
    set 5,[hl]
    dec h
    dec h
.advance
    inc e
    inc l
    inc c
    ld a,c
    cp 20
    jr nz,.plainTest
    jp .end
FoundEnd:
    ASSERT @ <= Restore
