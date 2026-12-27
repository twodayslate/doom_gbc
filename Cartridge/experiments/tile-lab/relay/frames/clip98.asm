; Drop-in SM83 implementation of actor_video.c rapid_clip.
; A = first column, E = last (inclusive), [SP+2] = uint8_t z.
; Called from rapid_objects with SVBK 5. SDCC callee discards one byte.
SECTION "Actor floor clip", ROMX[$53ed], BANK[1]
RapidClip:
    ld b,a
    ld c,e
    ld hl,sp+2
    ld d,[hl]                ; depth
    ld e,112                 ; smallest visible bottom so far
    ld a,7
    ldh [$ff70],a
.column
    ld a,b
    add $c0
    ld l,a
    ld h,$d3
    ld a,[hl]                ; zero to eight edges
    and a
    jr z,.next
    push bc
    ld c,a
    ; Edge pairs start at $d280 + 16 * column. Doubling the
    ; low byte of $d540 + 8 * column gives both the low byte
    ; and the carry into the second page of the edge buffer.
    ld a,b
    add a
    add a
    add a
    add $40
    add a
    ld l,a
    ld a,$d2
    adc 0
    ld h,a
    ld a,[$ce07]
    ld b,a                   ; CLIP_SUPPORT
.edge
    ld a,[hli]               ; edge depth
    cp d
    jr nc,.skip
    ld a,[hl]                ; edge row
    cp e
    jr nc,.skip
    ; Only fetch a support height when this edge could lower E.
    ; HL = $d281 + 16*column + 2*edge. Its low nine bits shifted
    ; right by one equal the floor offset from $d500.
    push hl
    ld a,h
    rra
    ld a,l
    rra
    ld l,a
    ld h,$d5
    ld a,b
    cp [hl]
    pop hl
    jr nc,.skip
    ld e,[hl]
.skip
    inc hl
    dec c
    jr nz,.edge
    pop bc
.next
    inc b
    ld a,c
    cp b
    jr nc,.column
    ld a,5
    ldh [$ff70],a
    ld a,e
    pop hl
    inc sp
    jp hl
RapidClipEnd:
    ASSERT @ <= $54b4
