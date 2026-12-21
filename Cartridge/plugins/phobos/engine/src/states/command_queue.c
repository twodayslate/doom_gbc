#pragma bank 255
#include "doom.h"

/* WRAM5 DE00..DFFF is dedicated to commands for the whole native session.
   The exact actor-scale tables now live in ROM. The IRQ saves/restores SVBK;
   the queue never borrows SRAM, sprite pixels, actors or render scratch. */
uint16_t pending_commands(void) BANKED {
    uint16_t count;
    __critical { count=COMMAND_WRITE-COMMAND_READ; }
    return count;
}
uint8_t pop_command(void) BANKED {
    uint16_t sequence=COMMAND_READ;
    uint8_t bank=SVBK_REG;
    SVBK_REG=5;
    uint8_t command=((uint8_t *)0xde00u)[sequence&511u];
    SVBK_REG=bank;
    __critical { COMMAND_READ=sequence+1; }
    COMMAND_LEVEL=command;
    ++SIM_TIC;
    return command;
}
void reset_command_queue(void) BANKED {
    uint8_t level=joypad();
    __critical {
        COMMAND_ENABLED=0;
        COMMAND_WRITE=COMMAND_READ=0;
        COMMAND_OVERFLOW=COMMAND_EDGES=0;
        SIM_TIC=WEAPON.timer_now;
        COMMAND_PREVIOUS=COMMAND_LEVEL=level;
        COMMAND_VIEW_DIRTY=0;
        COMMAND_ENABLED=G.mode==PLAY;
    }
}
