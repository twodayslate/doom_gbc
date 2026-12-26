; Body of the v90 direct writer. H still carries the wall threshold,
; and L still selects a strip. Tag 142 now goes straight from the join
; index to two parallel ROM pages, without a call or a 16-bit offset.
    ld d,$d0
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
        IF y==11
            ; Reserve the original return address for the two-build
            ; differential probe, including calls from outside the grid.
            jp .resume
            ASSERT @ <= $4430
            ds $4430-@,$ff
.done
            ret
.resume
        ENDC
        ld a,[de]
        cp h
        jr c,.static{d:y}
        cp 121
        jr c,.wall{d:y}
        cp 144
        jr c,.edge{d:y}
        IF y<4 || y>=10
            ; All inputs below 144 have already been dispatched.
            ; A nonzero classification is an ordinary pair offset.
            ld c,a
            ld b,$4b
            ld a,[bc]
            and a
            jr nz,.normal{d:y}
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
        ELIF y>=8
            call .mirror
            jr .advance{d:y}
        ELSE
            add a
        ENDC
        IF y<8 || y>=10
.normal{d:y}
            ld c,a
            ld b,$50
            jr .store{d:y}
        ENDC
.edge{d:y}
        cp 142
        jr z,.join{d:y}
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
.join{d:y}
        set 1,d
        ld a,[de]
        ld c,a
        ld b,$47
        ld a,[bc]
        ld [de],a
        dec b
        res 1,d
        ld a,[bc]
        ld [de],a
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
    jp .done
