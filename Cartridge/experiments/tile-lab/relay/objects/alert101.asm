; Bank 247, alert_monsters. Keep the existing hit test, return and
; invalidation behavior. Entry C = source. WRAM 5 is already mapped.
DEF Tail EQU 0
DEF Head EQU 1
DEF Pass EQU 2
DEF Normal EQU 3
DEF Boundary EQU 4
DEF Cut EQU 5
DEF SourceFloor EQU 6
DEF SourceCeil EQU 7
DEF Reader EQU 8
DEF Extra EQU 48
SECTION "Hearing flood", ROMX[$44fc], BANK[1]
Flood:
    ld hl,$ce8e              ; discard the overlapping aim scratch
    xor a
    ld [hli],a
    ld [hl],a
    ld a,c
    ld [$cd39],a
    ld a,3
    ld [$4000],a
    ld a,[$c106]
    ld b,a
    ld hl,$a500
    ld a,$ff
.init
    ld [hli],a
    dec b
    jr nz,.init
    ld l,c
    xor a
    ld [hl],a
    ld a,c
    ld [$a400],a
    add sp,-Extra
    ld hl,sp+Tail
    ld a,1
    ld [hli],a
    xor a
    ld [hli],a
    ld [hli],a
    ld [hli],a
    ld [hl],a
    ; The graph is in a high ROM bank. A position-independent reader
    ; runs in the local frame only while the code bank is switched.
    ld hl,sp+Reader
    ld de,Read
    ld b,ReadEnd-Read
.install
    ld a,[de]
    inc de
    ld [hli],a
    dec b
    jr nz,.install

.next
    ld hl,sp+Head
    ld a,[hld]
    cp [hl]
    jp z,.endPass
    ld c,a
    ld hl,sp+Normal
    cp [hl]                  ; pass 1 revisits normal sectors first
    ld a,0
    adc 0
    ld hl,sp+Cut
    ld [hl],a
    ld hl,sp+Head
    inc [hl]
    ld b,$a4
    ld a,[bc]
    ld c,a
    call Sector
    ld hl,sp+SourceFloor
    ld [hl],d
    inc hl
    ld [hl],e
    ld a,d
    cp e
    jr nc,.next              ; a closed sector has no open exits
    ; BC = graph directory address, E = low bank byte.
    ld b,0
    ld hl,$4080
    add hl,bc
    add hl,bc
    ld b,h
    ld c,l
    ld a,[$c196]
    add 184
    ld e,a
    ld hl,.read
    push hl
    ld hl,sp+Reader+2
    jp hl
.read
    ld a,b
    and a
    jr z,.next
    ld de,$a600
.edge
    ld a,[de]
    inc e
    ld l,a
    ld h,$a5
    ld a,[hl]
    inc a
    jr nz,.skip
    ld c,l
    ld hl,sp+Cut
    ld a,[de]
    cp [hl]
    jr nz,.blocked
    push de
    call Sector
    ; An opening exists iff both floors are below both ceilings.
    ld a,d
    cp e
    jr nc,.closed
    ld hl,sp+SourceFloor+2
    ld a,[hli]
    cp e
    jr nc,.closed
    ld a,d
    cp [hl]
    jr nc,.closed
    ld hl,sp+Pass+2
    ld a,[hl]
    ld h,$a5
    ld l,c
    ld [hl],a
    ld hl,sp+Tail+2
    ld a,[hl]
    inc [hl]
    ld h,$a4
    ld l,a
    ld [hl],c
.closed
    pop de
    jr .skip
.blocked
    ld hl,sp+Boundary
    ld [hl],1
.skip
    inc e
    dec b
    jr nz,.edge
    jp .next

.endPass
    ld hl,sp+Pass
    ld a,[hl]
    and a
    jr nz,.publish
    inc [hl]
    ld hl,sp+Head
    ld a,[hl]
    ld [hl],0
    ld hl,sp+Normal
    ld [hli],a
    ld a,[hl]
    and a
    jp nz,.next
.publish
    ld hl,$dddc
    ld b,32
    xor a
.zero
    ld [hli],a
    dec b
    jr nz,.zero
    ld hl,sp+Tail
    ld d,[hl]
    ld e,0
.mark
    ld h,$a4
    ld l,e
    ld c,[hl]
    ld a,c
    and 7
    add LOW(Masks)
    ld l,a
    ld h,HIGH(Masks)
    ld b,[hl]
    ld a,c
    rrca
    rrca
    rrca
    and 31
    ld c,a
    add $90
    ld l,a
    ld h,$bf
    ld a,[hl]
    or b
    ld [hl],a               ; cumulative heard bits
    ld hl,sp+Normal
    ld a,e
    cp [hl]
    jr nc,.beyond
    ld a,c
    add $dc
    ld l,a
    ld h,$dd
    ld a,[hl]
    or b
    ld [hl],a               ; only barrier-free sectors share cache
.beyond
    inc e
    ld a,e
    cp d
    jr nz,.mark
    add sp,Extra
    jp $47f3

; Sector C. Convert signed heights to ordered unsigned coordinates.
Sector:
    ld h,0
    ld l,c
    add hl,hl
    add hl,hl
    add hl,hl
    ld a,$c5
    add h
    ld h,a
    ld a,[hli]
    xor $80
    ld d,a
    ld a,[hl]
    xor $80
    ld e,a
    ret

; One short critical section per sector. Directory offsets and degrees
; are validated by the linker, including the largest 16-edge list.
Read:
    di
    ld a,1
    ld [$3000],a
    ld a,e
    ld [$2000],a
    ld a,[bc]
    ld l,a
    inc bc
    ld a,[bc]
    or $40
    ld h,a
    ld a,[hli]
    ld b,a
    add a
    jr z,.back
    ld c,a
    ld de,$a600
.copy
    ld a,[hli]
    ld [de],a
    inc e
    dec c
    jr nz,.copy
.back
    ldh a,[$ff90]
    ld [$2000],a
    xor a
    ld [$3000],a
    ei
    ret
ReadEnd:
ASSERT Reader+ReadEnd-Read <= 26+Extra
    ds ALIGN[3]
Masks:
    db 1,2,4,8,16,32,64,128
FloodEnd:
ASSERT FloodEnd <= $47f3
