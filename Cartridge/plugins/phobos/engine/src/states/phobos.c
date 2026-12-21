#pragma bank 255
#include "doom.h"
#include "states/phobos.h"

/* The first-person scene owns the LCD, banked work RAM and its polling loop. */
void phobos_init(void) BANKED {
    disable_interrupts();
    // clang-format off
    __asm
       ld sp,#0xcff0
    __endasm;
    // clang-format on
    doom_main();
}
void phobos_update(void) BANKED {}
