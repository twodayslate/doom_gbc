    ; Preserve the ninth bit before halving the four-unit position.
    ; Shift its low bit into A once and patch both signed paths.
    FOR axis,2
        ld hl,$c182+axis*2
        ld a,[hli]
        ld h,[hl]
        ld l,a
        inc hl
        inc hl
        ld a,l
        and $fc
        ldh [$ffac+axis],a
        REPT 3
            srl h
            rr l
        ENDR
        ld a,0
        rla
        ld [Frac{d:axis}+1],a
        ld [Neg{d:axis}+1],a
        ld a,l
        IF axis
            inc a
        ENDC
        ld [Origin{d:axis}+1],a
    ENDR
    ld a,255
    ldh [$ffb6],a
    ds $419b-@,0
    ld e,115
    ld hl,$4098
    call $3ea7
    ld a,1
    ret
