; Appended after ReadCell in grid90.asm. Keep D600's signature, route,
; reader and total upload size. The 20-ray output stays at D700.
MACRO SelectLow
    ; Inline $37ed. Publish the PCM bank before switching ROM.
    ld [$cd0f],a
    ld [$2000],a
ENDM

Fetch:
    SelectLow
    ld a,[hli]
    ld h,[hl]
    ld l,a
    ld de,$d700
    ld b,$b4
.copy
    ld a,[hli]
    ld [de],a
    inc e
    inc e
    inc e
    ld a,[hli]
    cp 126
    jr nc,.last
    ld c,a
    ld a,[bc]
    rra
    jr c,.shutter
    ld a,c
    ld [de],a
    inc e
    jr .copy
.shutter
    ld a,c
    ldh [$ff9d],a
    ld a,253
    jr .store
.last
    or $80
.store
    ld [de],a
    ld a,e
    and $fc
    ldh [$ff9c],a
    pop bc
    ld a,c
    SelectLow
    ld e,0
    ld c,0
Project:
    ld a,[de]
    bit 0,a
    jr nz,YPlane
Origin:
    sub 0
    ; Carry is the sign of the wrapped delta before doubling. The
    ; following subtraction handles a fractional origin on this plane.
    add a
    jr c,Frac.negative
Frac:
    sub 0
    jr nc,.done
    ld a,1
    jr .done
.negative
    ld l,a
    ld a,[Frac+1]
    sub l
.done
    ld l,a
    ld h,b
    xor a
    jr Pair
YPlane:
    DEF OriginGap EQU @-Origin
    sub 0
    add a
    jr c,.negative
    DEF FracGap EQU @-Frac
    sub 0
    jr nc,.done
    ld a,1
    jr .done
.negative
    ld l,a
    ld a,[Frac+FracGap+1]
    sub l
.done
    ld l,a
    ld a,b
    add 2
    ld h,a
    ld a,16
Pair:
    inc e
    ld [de],a
    dec e
    ld a,[hl]
    cp c
    jr nc,.ordered
    ld a,c
.ordered
    ld c,a
    ld [de],a
    inc e
    inc e
    inc h
    ld a,[hl]
    ld [de],a
    inc e
    ld a,[de]
    cp 253
    jr nc,.finished
    inc e
    jr Project
.finished
    cp 254
    jr nz,.back
    dec e
    dec e
    dec e
    ld a,255
    ld [de],a
.back
    ld a,232
    jp $37f4
KernelEnd:
ENDL

; Staged in bank 2 for linking. Installed in bank 118.
DEF Shade EQU $d47c
SECTION "Direct writer", ROMX[$4000], BANK[2]
Writer:
    ld e,0
.next
    ; Pick falls through directly into the unrolled writer.
    ld h,$d4
    ld a,e
    add $e0
    ld l,a
    ld a,[hl]
    and a
    jr nz,.face
    ld h,121
    ld a,$a0
    ld [Shade],a
    jr .row
.face
    ld d,a
    ld a,e
    add $a8
    ld l,a
    ld a,[hl]
    ld l,a
    ld h,$49
    ld a,[hl]
    bit 7,d
    jr z,.side
    inc a
.side
    ld b,a
    ld h,$4a
    ld l,d
    ld a,[hl]
    ld d,a
    and $c0
    rlca
    rlca
    add a
    or $a0
    ld c,a
    ld a,b
    and $fe
    cp $58
    ld a,c
    jr nz,.shade
    add $40
.shade
    ld [Shade],a
    ld a,e
    add $c0
    ld l,a
    ld h,$d4
    ld a,[hl]
    and 60
    rrca
    rrca
    or d
    ld c,a
    ld a,[bc]
    ld l,a
    ld h,66
.row
    ld d,$d0
    ; H is the wall threshold, L indexes pairs on successive pages. On
    ; non-wall paths use the Y coordinate known here to remove runtime
    ; tests, keep HL intact, and merge tile and attribute stores.
    FOR y,14
        IF y==0 || y==3 || y==4 || y==11 || y==12
            REDEF phase EQU $4c
        ELIF y==1 || y==2 || y==5 || y==10 || y==13
            REDEF phase EQU $4d
        ELIF y==6 || y==9
            REDEF phase EQU $4e
        ELSE
            REDEF phase EQU $4f
        ENDC
        ld a,[de]
        cp h
        jr c,.static{d:y}
        cp 121
        jr c,.wall{d:y}
        IF y<4 || y>=10
            ld c,a
            ld b,HIGH(Deck)
            ld a,[bc]
            and a
            jr z,.deck{d:y}
            bit 0,a
            jr z,.normal{d:y}
            ld a,c
            jr .edge{d:y}
.deck{d:y}
            ld a,e
            add ($60+20*(y-6*(y>=10))-32*y) & 255
            ld c,a
            ld b,$de
            ld a,[bc]
            add a
            ld c,a
            ld b,$53
            IF y>=10
                set 1,d
                ld a,[de]
                res 1,d
                bit 2,a
                jr nz,.store{d:y}
                dec b
            ENDC
            jr .store{d:y}
        ELSE
            cp 144
            jr c,.edge{d:y}
            IF y>=8
                call .mirror
                jr .advance{d:y}
            ELSE
                add a
            ENDC
        ENDC
        IF y<8 || y>=10
.normal{d:y}
            ld c,a
            ld b,$50
            jr .store{d:y}
        ENDC
.edge{d:y}
        ld b,phase
        call .edge
        jr .store{d:y}
.static{d:y}
        add a
        ld c,a
        ld b,phase
.store{d:y}
        ld a,[bc]
        ld [de],a
        inc c
        set 1,d
        ld a,[bc]
        ld [de],a
        res 1,d
        jr .advance{d:y}
.wall{d:y}
        ld c,l
        ld b,$64+2*y
        ld a,[bc]
        ld [de],a
        set 1,d
        inc b
        ld a,[bc]
        ld [de],a
        res 1,d
.advance{d:y}
        IF y % 2 == 0
            set 5,e
        ELIF y < 13
            ld a,e
            add 32
            ld e,a
        ENDC
        IF y==7
            inc d
        ENDC
    ENDR
    ld a,e
    sub $a0-1
    ld e,a
    cp 20
    jp nz,.next
.done
    ret
.mirror
    cp 148
    jr c,.normal
    cp 207
    jr nc,.normal
    cp 151
    jr z,.normal
    cp 152
    jr z,.normal
    add a
    ld c,a
    ld b,$51
    set 1,d
    ld a,[de]
    bit 2,a
    jr z,.warm
    dec b
.warm
    and 32
    push hl
    ld l,a
    inc c
    ld a,[bc]
    xor l
    pop hl
    ld [de],a
    res 1,d
    dec c
    ld a,[bc]
    ld [de],a
    ret
.normal
    add a
    ld c,a
    ld b,$50
    ld a,[bc]
    ld [de],a
    inc c
    set 1,d
    ld a,[bc]
    ld [de],a
    res 1,d
    ret
.edge
    cp 137
    jr nc,.always
    bit 5,h
    jr z,.cap
    sub 121
    ld c,a
    push bc
    ld b,$50
    ld a,[bc]
    pop bc
    ld c,a
    ret
.cap
    sub 121
    and 8
    add 40
    jr .profile
.always
    sub 137
    add a
    add a
    add a
.profile
    ld c,a
    cp 16
    ld a,[Shade]
    jr c,.tint
    res 6,a
.tint
    add c
    ld c,a
    ld b,$51
    ret
WriterEnd:
    ASSERT @ <= $4800

; Zero selects an outer deck, one marks a cap or edge, and even nonzero
; values already contain the pair index on the ordinary surface page.
SECTION "Deck classification", ROMX[$4b00], BANK[2]
Deck:
    FOR tag,256
        IF tag<144
            db 1
        ELIF (tag>=148 && tag<=150) || (tag>=153 && tag<=206) || tag>=233
            db 0
        ELSE
            db (tag*2)& 255
        ENDC
    ENDR
DeckEnd:
