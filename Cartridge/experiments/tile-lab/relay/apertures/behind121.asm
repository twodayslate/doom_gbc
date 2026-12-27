; Keep the original rectangle clipping, early return and row masks.
; A lane contains two packed nine-byte layers. Inspect both, even when
; the first is empty. The direct depth test wraps z+2 like the C code.
MACRO TestLayer
    ld a,[hli]
    ld c,a
    or [hl]
    jr z,.next\@
    ld a,c
    add 2
    ld c,a
    ld a,[hl]
    adc 0
    cp d
    jr c,.closer\@
    jr nz,.next\@
    ld a,c
    cp e
    jr nc,.next\@
.closer\@
    call TestRows
    jr nz,.found
.next\@
    ld a,l
    add 8
    ld l,a
    jr nc,:+
    inc h
:
ENDM

SECTION "Actor behind a grille", ROMX[$614e], BANK[1]
Test:
    ldh a,[$ff70]
    ld hl,sp+4
    ld [hl],a
    ld hl,sp+8
    ld [hl],c
    ld a,6
    ldh [$ff70],a
    ; HL = DD00 + 18*x0. B = x1 - x0. DE = actor depth.
    ld hl,sp+12
    ld e,[hl]
    ld d,0
    ld hl,sp+0
    ld a,[hl]
    sub e
    ld b,a
    ld h,d
    ld l,e
    add hl,hl
    add hl,hl
    add hl,hl
    add hl,de
    add hl,hl
    ld de,$dd00
    add hl,de
    push hl
    ld hl,sp+31
    ld a,[hli]
    ld d,[hl]
    ld e,a
    pop hl
.loop
    TestLayer
    TestLayer
    dec b
    jr nz,.loop
    ld c,0
    jr .done
.found
    ld c,1
.done
    ld hl,sp+4
    ld a,[hl]
    ldh [$ff70],a
    ld a,c
    jp $626e

; Test the exact lower/upper partial byte masks and all full rows.
; On same-byte spans, the caller already combined both masks in lower.
; Preserve all iterators and return NZ if the intersection is nonempty.
TestRows:
    push bc
    push de
    push hl
    ld hl,sp+9
    ld a,[hli]
    ld e,a
    ld a,[hl]
    sub e
    ld b,a
    ld hl,sp+15
    ld a,[hli]
    ld d,a
    ld c,[hl]
    pop hl
    push hl
    ld a,e
    inc a
    add l
    ld l,a
    jr nc,:+
    inc h
:
    ld a,[hli]
    and d
    jr nz,.done
    ld a,b
    and a
    jr z,.done
.body
    dec b
    jr z,.last
    ld a,[hli]
    and a
    jr z,.body
    jr .done
.last
    ld a,[hl]
    and c
.done
    pop hl
    pop de
    pop bc
    ret
End:
    ASSERT @ <= $626e
