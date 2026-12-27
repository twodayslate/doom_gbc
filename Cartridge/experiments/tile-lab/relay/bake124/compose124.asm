; Row-specialized tag dispatch. The map and depth outputs stay unchanged.
        ld a,[de]
        ; High-frequency deck tags can bypass the table entirely.
        IF y==0 || y==2 || y==3
            cp 148
            jr z,.deck{d:y}
        ENDC
        IF y==0 || y==1
            cp 233
            jr nc,.deck{d:y}
        ENDC
        IF y>=10
            cp 156
            jr z,.deck{d:y}
            ; Treat tag 142 as a join. A larger tag needs only one
            ; encoded lookup to separate edge, deck and material.
            cp 142
            jr z,.join{d:y}
            jr nc,.high{d:y}
        ENDC
        cp h
        jr c,.static{d:y}
        cp 121
        IF n==0
            jp c,Fast
        ELSE
            jr c,.wall{d:y}
        ENDC
        IF y>=10
            jr .edge{d:y}
.high{d:y}
        ELSE
            cp 142
            jr z,.join{d:y}
            cp 144
            jr c,.edge{d:y}
        ENDC
        IF y<4 || y>=10
            ld c,a
            ld b,$4b
            ld a,[bc]
            ; Doubled word indices restore the offset. Zero means deck.
            ; Only tag 143 carries (encoded as $ff). The upper rows
            ; handle it in the preceding CP 144 / JR C path.
            add a
            jr z,.deck{d:y}
            IF y>=10
                jr nc,.normal{d:y}
                ld a,143
                jr .edge{d:y}
            ENDC
        ELIF y>=8
            call Mirror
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
        ld b,phase
        call Edge
        jr .store{d:y}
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
        IF n>0
            WALL_CELL
            jr .advance{d:y}
        ENDC
        STATIC_CELL
        IF y<4 || y>=10
            jr .advance{d:y}
.deck{d:y}
            ld a,e
            add ($60+20*(y-6*(y>=10))-32*y) & 255
            ld c,a
            ld b,$de
            ld a,[bc]
            ld c,a
            IF y>=10
                ld b,$52
                set 1,d
                ld a,[de]
                and 4
                jr nz,.ramp{d:y}
                set 7,c
.ramp{d:y}
                ld a,[bc]
                ld [de],a
                res 1,d
                inc b
                ld a,[bc]
                ld [de],a
            ELSE
                ld b,$53
                ld a,[bc]
                ld [de],a
                set 1,d
                dec b
                ld a,[bc]
                ld [de],a
                res 1,d
            ENDC
        ENDC
