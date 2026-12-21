#ifndef SIGHT_STEP_H
#define SIGHT_STEP_H
/* The sample count is one plus the longest delta divided by sixteen.
   Four quotient bits suffice. Return the remainder in B and step in C. */
static uint16_t sight_step(uint16_t magnitude,uint8_t samples) NAKED {
    magnitude; samples;
    __asm
        ld h,#0
        ld l,a
        add hl,hl
        add hl,hl
        add hl,hl
        ld c,#0
        .rept 4
            ld a,e
            sub l
            ld b,a
            ld a,d
            sbc h
            jr c,.+4
            ld d,a
            ld e,b
            ccf
            rl c
            srl h
            rr l
        .endm
        ld b,e
        ret
    __endasm;
}
/* The renderer's C0C0..C0CC ray scratch is idle during simulation.
   A trace never calls another trace. Advance identical samples until
   the sector changes, and keep the exact index for live opening tests. */
typedef struct {
    int16_t pos;
    int8_t step;
    uint8_t error, remainder;
} SightAxis;
typedef struct {
    SightAxis x, y;
    uint8_t index, count, previous;
} SightTrace;
#define TRACE (*(SightTrace *)0xc0c0u)
typedef char TraceSize[(sizeof(SightAxis)==5 && sizeof(SightTrace)==13)?1:-1];
static void sight_axis(SightAxis *a, int16_t origin, int16_t delta, uint8_t n) {
    uint16_t q=sight_step(delta<0 ? -delta : delta,n);
    a->pos=origin;
    /* For negative deltas the extra unit still increments the step.
       floor((n-1+i*(n-r))/n) = i-floor(i*r/n). */
    if (delta<0) {
        a->step=-(int8_t)q-1;
        a->error=n-1;
        a->remainder=n-(q>>8);
    } else {
        a->step=(uint8_t)q;
        a->error=0;
        a->remainder=q>>8;
    }
}
static uint8_t next_sector(uint8_t previous) NAKED {
    previous;
    __asm
        ld (#0xc0cc),a
49900$:
        ld hl,#0xc0ca
        ld a,(#0xc0cb)
        cp (hl)
        jr z,49909$
        inc (hl)
        ld b,a
        ld hl,#0xc0c8
        ld a,(#0xc0c9)
        add (hl)
        jr c,49910$
        cp b
        jr c,49911$
49910$:
        sub b
        ld (hl-),a
        ld c,(hl)
        inc c
        jr 49912$
49911$:
        ld (hl-),a
        ld c,(hl)
49912$:
        ; Add signed C to the full map coordinate and keep it in DE.
        ld a,c
        add a
        sbc a,a
        ld d,a
        dec hl
        dec hl
        ld a,(hl)
        add c
        ld (hl+),a
        ld e,a
        ld a,(hl)
        adc d
        ld (hl),a
        ld d,a
        push de
        ld hl,#0xc0c3
        ld a,(#0xc0c4)
        add (hl)
        jr c,49920$
        cp b
        jr c,49921$
49920$:
        sub b
        ld (hl-),a
        ld c,(hl)
        inc c
        jr 49922$
49921$:
        ld (hl-),a
        ld c,(hl)
49922$:
        ; Add signed C to the full map coordinate and keep it in DE.
        ld a,c
        add a
        sbc a,a
        ld d,a
        dec hl
        dec hl
        ld a,(hl)
        add c
        ld (hl+),a
        ld e,a
        ld a,(hl)
        adc d
        ld (hl),a
        ld d,a
        pop bc
        call _sector_at
        ld hl,#0xc0cc
        cp (hl)
        jr z,49900$
        ret
49909$:
        ; 254 is reserved. sector_at maps the sealed border to 255.
        ld a,#254
        ret
    __endasm;
}
#endif
