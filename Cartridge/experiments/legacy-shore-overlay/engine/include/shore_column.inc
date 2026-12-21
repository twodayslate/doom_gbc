/* DE packs edge count / LCD x; BC packs right / left clipping rows.
   Two samples represent the matching four-pixel depth lanes. */
static void fill_shore_column(uint16_t parameters,uint16_t clipping) NAKED {
    parameters;clipping;
    __asm
        ld a,e
        ld (#0xaf50),a
        ld a,d
        ld (#0xaf51),a
        ld a,c
        ld (#0xaf52),a
        ld a,b
        ld (#0xaf53),a
        ld a,(#0xaf50)
        add a,#2
        ld e,a
        ld d,#0xa8
        ld a,(#0xaf51)
        call _sort_shore_pixel
        ld d,a
        ld e,#0
        ld a,(#0xaf52)
        call _fill_shore_half
        ld a,(#0xaf50)
        add a,#6
        ld e,a
        ld d,#0xa8
        ld a,(#0xaf51)
        call _sort_shore_pixel
        ld d,a
        ld e,#8
        ld a,(#0xaf53)
        jp _fill_shore_half
    __endasm;
}
